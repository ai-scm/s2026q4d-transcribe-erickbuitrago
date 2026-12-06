# Justificación del Modelo y Optimización de Recursos

## Modelo seleccionado

Para el servicio de transcripción se utilizó `faster-whisper` con la siguiente configuración:

```python
self._model = WhisperModel("medium", device="cpu", compute_type="int8")
```

**¿Por qué esta elección?**
* **Equilibrio entre calidad y rendimiento (`medium`):** Ofrece muy buena precisión en la transcripción sin llegar a ser tan pesado ni lento como el modelo `large`, manteniendo tiempos y recursos razonables frente a modelos más pequeños (`tiny` o `base`) que suelen cometer más errores.
* **Optimización para CPU (`compute_type="int8"`):** Permite correr el modelo directamente en CPU reduciendo el peso en memoria y acelerando el procesamiento, sin necesidad de contar con una tarjeta gráfica (GPU) dedicada.

---

## Control de consumo de memoria

Para evitar que los videos largos disparen el uso de memoria RAM o llenen el disco del contenedor, el flujo se diseñó para procesar el audio por partes y liberar recursos de inmediato:

1. **Extracción y preparación previa con FFmpeg:** Antes de pasar el material al modelo, FFmpeg extrae únicamente la pista de audio en el formato nativo que espera `faster-whisper` y la divide en fragmentos (*chunks*) de **5 minutos** en disco. De esta forma, el modelo no tiene que decodificar ni convertir el video internamente y se dedica directo a transcribir.
2. **Carga mínima en RAM:** En lugar de subir una hora y media de audio completo a memoria, en cada paso solo conviven en RAM el modelo, los *buffers* de trabajo y **un único fragmento de 5 minutos**.
3. **Escritura y limpieza inmediata:** A medida que el modelo devuelve los segmentos transcritos, estos se escriben al instante en el archivo `.sub` final (sin acumular toda la transcripción en memoria). Apenas termina de procesarse cada fragmento de 5 minutos, el archivo temporal de audio se elimina del disco para liberar espacio antes de pasar al siguiente.

### Consumo medido en ejecución

Durante la transcripción completa de un video de **1 hora y 10 minutos**, el contenedor mantiene un uso bajo y estable de recursos aproximados:

```text
CONTAINER ID   NAME          CPU %     MEM USAGE / LIMIT     MEM %     NET I/O           BLOCK I/O        PIDS
706fdbc62479   transcriber   380.91%     1.750GiB / 13.89GiB   12.57%     52.1kB / 3.15kB   2.96GB / 281MB   3
```