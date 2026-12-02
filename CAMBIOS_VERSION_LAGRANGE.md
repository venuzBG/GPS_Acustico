# Cambios: versión Lagrange únicamente

- **Cálculo de llegada:** solo interpolación cuadrática de Lagrange en tres muestras del máximo de correlación.
- **Eliminados:** interpolación spline cúbica, búsqueda de raíces mediante Brent, `indice_spline`, `distancia_spline` y sus comparaciones.
- **Procesos auxiliares conservados:** correlación para localizar el chirp, búsqueda de máximos y calibración lineal de la frecuencia efectiva. No constituyen un segundo método de refinamiento submuestra.
- **Interfaz:** solo dos gráficas (grabación completa y distancia-tiempo). No existe la antigua recta de trayectoria 1D.
- **Puntos Pt1, Pt2, ...:** aparecen directamente en la gráfica distancia-tiempo y en la tabla. Si la grabación contiene más de 45 puntos, se muestran menos rótulos simultáneos para no ocultar la gráfica; la tabla incluye todos.
- **Selección de puntos:** al elegir una fila o pulsar un punto, se resalta sobre distancia-tiempo. Se mantiene la reproducción del recorrido sobre la gráfica temporal.
- **Arduino y captura USB:** sin modificaciones. No requiere volver a cargar el firmware al ESP32-S3 si ya se instaló el de la versión anterior.

## Ejecutar en VS Code (Windows)

1. Descomprime el ZIP y abre la carpeta `GPS_Acustico` en VS Code.
2. En Terminal de VS Code: `py -m pip install -r requirements.txt`
3. Ejecuta `py interfaz_gps.py` o `INICIAR_EN_WINDOWS.bat`.
4. Para grabar, selecciona el COM correcto, mide `Distancia inicial (m)` con flexómetro y no muevas el micrófono en los primeros segundos de calibración.
5. Si ya tienes archivos `.raw` y `.json`, usa **Abrir grabación** y **Analizar y ubicar**; no necesitas volver a grabarlos.

## Validación

`py -m unittest discover -v`  
`py -m tests.prueba_matematica`

Los resultados de prueba en `tests/fixtures` son simulados. No acreditan exactitud experimental real.
