import argparse
import wave
from pathlib import Path

from s2026q4d_transcribe_erickbuitrago.services.audio_extractor import (
    AudioExtractor,
)
from s2026q4d_transcribe_erickbuitrago.services.discovery import Discovery
from s2026q4d_transcribe_erickbuitrago.services.subtitle_writer import SubtitleWriter
from s2026q4d_transcribe_erickbuitrago.services.transcriber import (
    Transcriber,
    TranscriptionSegment,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("media_path", type=Path, help="Path to the media file")
    args = parser.parse_args()

    #directorio
    media_directory = args.media_path.parent

    #archivo
    file_name = args.media_path.name

    ## obtiene la media y verifica
    discovery: Discovery = Discovery(str(media_directory / file_name))

    try:
        discovery.verify_media()
    except FileExistsError as e:
        print(e)
        if input("This file has already been processed; do you want to overwrite the transcription? (y/n): ").strip().lower() != "y":
            print("Operation cancelled.")
            return

    # reconstruye el path del archivo y se lo pasa a AudioExtractor
    media: Path = media_directory / file_name
    extractor = AudioExtractor(media)

    # verifica si es video para cextraer audio o si ya es audio solo particiona
    if media.suffix.lower() == ".mp4":
        audio_chunks: list[Path] = extractor.extract_audio()
    elif media.suffix.lower() in AudioExtractor.AUDIO_EXTENSIONS:
        audio_chunks: list[Path] = extractor.split_audio(media)
    else:
        parser.error(
            "Unsupported media type. Provide an .mp4 video or a supported audio file."
        )

    # Inicializa Whisper y el escritor que irá agregando cada segmento al archivo .sub.
    whisper = Transcriber()
    subtitle_writer = SubtitleWriter()

    # Crea la ruta del subtítulo en la misma carpeta y con el nombre del medio original.
    transcriptionFile: Path = media_directory / Path(file_name).with_suffix(".sub")

    # Procesa un chunk a la vez para no acumular todos los segmentos ni los WAV en memoria.
    ultimo_tiempo_final = 0.0
    cantidad_chunks = len(audio_chunks)
    desplazamiento = 0.0
    for indice_chunk, audio_chunk in enumerate(audio_chunks):
        # Lee la duración real del WAV; FFmpeg puede crear chunks algo mayores a 5 minutos.
        with wave.open(str(audio_chunk), "rb") as archivo_wav:
            frecuencia_muestreo = archivo_wav.getframerate()
            if frecuencia_muestreo <= 0:
                raise ValueError(f"El WAV tiene una frecuencia inválida: {audio_chunk}")
            duracion_chunk = archivo_wav.getnframes() / frecuencia_muestreo

        # El offset acumulado evita traslapes si los chunks no duran exactamente 300 segundos.
        print(
            f"Procesando chunk {indice_chunk + 1}/{cantidad_chunks}: {audio_chunk} "
            f"(desplazamiento: {desplazamiento:.3f} s, "
            f"duración: {duracion_chunk:.3f} s)",
            flush=True,
        )

        # Whisper transcribe este chunk en español y entrega sus segmentos uno por uno.
        cantidad_segmentos = 0
        for segment in whisper.transcribe(audio_chunk):
            cantidad_segmentos += 1
            # Ajusta los tiempos al audio completo y guarda el segmento inmediatamente.
            segmento_ajustado = TranscriptionSegment(
                start=segment.start + desplazamiento,
                end=segment.end + desplazamiento,
                text=segment.text,
            )
            try:
                subtitle_writer.write_segment(segmento_ajustado, transcriptionFile)
            except ValueError:
                print(
                    "Error al validar un segmento de transcripción:\n"
                    f"  Chunk: {indice_chunk + 1}/{cantidad_chunks} ({audio_chunk})\n"
                    f"  Segmento dentro del chunk: {cantidad_segmentos}\n"
                    f"  Desplazamiento aplicado: {desplazamiento:.3f} s\n"
                    f"  Tiempos originales: {segment.start:.3f} - {segment.end:.3f} s\n"
                    f"  Tiempos ajustados: "
                    f"{segmento_ajustado.start:.3f} - "
                    f"{segmento_ajustado.end:.3f} s\n"
                    f"  Fin del segmento anterior: {ultimo_tiempo_final:.3f} s",
                    flush=True,
                )
                raise
            ultimo_tiempo_final = segmento_ajustado.end

        # Borra el WAV solo después de transcribir y guardar correctamente todo el chunk.
        audio_chunk.unlink()
        desplazamiento += duracion_chunk
        print(
            f"Chunk {indice_chunk + 1}/{cantidad_chunks} completado: "
            f"{cantidad_segmentos} segmentos; archivo temporal eliminado. "
            f"Próximo desplazamiento: {desplazamiento:.3f} s.",
            flush=True,
        )

    print(f"Transcription completed. Subtitles saved to {transcriptionFile}")
