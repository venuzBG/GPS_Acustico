# GPS acústico · Un parlante

![GPS acústico: estimación de distancia con un parlante](docs/portada.svg)

**Escuela Politécnica Nacional · Métodos Numéricos**  

Prototipo que estima cómo cambia la distancia entre **un parlante Bluetooth** y **un micrófono MAX9814**. El parlante emite pulsos de frecuencia variable (*chirps*), el ESP32-S3 digitaliza la señal y la envía por USB al computador. Python detecta cada pulso por correlación y afina su instante de llegada mediante **interpolación cuadrática de Lagrange**.

**Alcance observado en el primer avance: aproximadamente 4,5 m en las condiciones del grupo.** Es una observación del funcionamiento del prototipo, no una garantía de alcance ni una medida del error. El sistema estima la separación respecto del parlante a partir de una distancia inicial conocida; no obtiene una posición en el plano.

## Tabla de contenido

- [GPS acústico · Un parlante](#gps-acústico--un-parlante)
  - [Tabla de contenido](#tabla-de-contenido)
  - [Componentes](#componentes)
  - [Montaje](#montaje)
  - [Firmware de Arduino](#firmware-de-arduino)
  - [Instalación en Windows](#instalación-en-windows)
  - [Uso de la interfaz](#uso-de-la-interfaz)
    - [Cómo leer los resultados](#cómo-leer-los-resultados)
  - [Fundamento matemático](#fundamento-matemático)
  - [Grabaciones y pruebas](#grabaciones-y-pruebas)
  - [Librerías](#librerías)
  - [Estructura del proyecto](#estructura-del-proyecto)

## Componentes

| Componente | Función |
| --- | --- |
| [ESP32-S3](https://www.espressif.com/en/products/socs/esp32-s3) | Muestrea la salida analógica del micrófono y transmite las cuentas ADC al computador. |
| [Módulo de micrófono MAX9814](https://www.analog.com/en/products/max9814.html) | Entrega la señal analógica amplificada con control automático de ganancia (AGC). |

También se usa una protoboard, cables de conexión, un cable USB de datos, un parlante Bluetooth y un flexómetro. La captura se guarda en el computador; esta versión no usa microSD.

## Montaje

<img src="docs/prototipo.jpg" alt="ESP32-S3 y MAX9814 en la protoboard del grupo" width="380">

*Montaje del primer avance. El módulo microSD visible en la foto no interviene en la captura.*

![Esquema de conexión del MAX9814 al ESP32-S3](docs/montaje.svg)

| Pin del MAX9814 | Conexión |
| --- | --- |
| `VDD` | `3V3` del ESP32-S3 |
| `GND` | `GND` del ESP32-S3 |
| `OUT` | `GPIO4` del ESP32-S3 (ADC1, canal 3) |
| `GAIN` y `AR` | Sin conectar en este montaje |

Cablear con el USB desconectado y comprobar que no haya un corto entre `3V3` y `GND` antes de alimentar. El receptor se conecta por **USB** al computador. El parlante se empareja por **Bluetooth con Windows**, no con el ESP32-S3.

## Firmware de Arduino

**[Abrir o descargar el sketch del receptor](Arduino/Receptor_ESP32S3_USB/Receptor_ESP32S3_USB.ino)**

1. Instalar [Arduino IDE](https://docs.arduino.cc/software/ide/) y el paquete [esp32 by Espressif Systems](https://docs.espressif.com/projects/arduino-esp32/en/latest/installing.html) 3.x.
2. Abrir el archivo `.ino`. En **Tools → Board**, seleccionar **ESP32S3 Dev Module** si corresponde a la placa. Conectar el cable USB de datos, seleccionar el puerto en **Tools → Port** y pulsar **Upload**.
3. Cerrar **Serial Monitor** y **Serial Plotter** antes de grabar. Python necesita el puerto libre.

El firmware configura el ADC continuo a **32 000 muestras/s nominales**, con 12 bits útiles. Transmite tramas binarias `GPA1` por el enlace serie a **921 600 baudios**. No hay que recargar el firmware si la placa ya tiene este mismo sketch.

## Instalación en Windows

Descomprimir el ZIP y abrir en VS Code la carpeta **GPS_Acustico**, donde están `requirements.txt` e `interfaz_gps.py`. Desde PowerShell:

```powershell
py -m pip install -r requirements.txt
py interfaz_gps.py
```

Después de instalar las dependencias también se puede usar [`INICIAR_EN_WINDOWS.bat`](INICIAR_EN_WINDOWS.bat). Si no abre la interfaz, `py -m tkinter` permite comprobar que Python incluye Tkinter.

## Uso de la interfaz

1. En **Configuración → Sistema → Sonido → Salida** de Windows, seleccionar el parlante Bluetooth. Python reproduce por la salida predeterminada.
2. Colocar el parlante fijo y medir la separación inicial hasta el micrófono. Introducirla en **Distancia inicial (m)** y seleccionar el **Puerto COM** del ESP32-S3.
3. Pulsar **Grabar**. El programa captura por USB, reproduce los chirps y analiza la toma al terminar. Mantener **parlante y micrófono quietos durante unos 6 s** desde que comienza la grabación, y luego hacer el recorrido.
4. Para volver a procesar una captura, usar **Abrir grabación** con el `.raw` y dejar su `.json` correspondiente en la misma carpeta. Pulsar **Analizar y ubicar** para aplicar la distancia inicial, la temperatura y el umbral seleccionados.

### Cómo leer los resultados

![Señal capturada y distancia estimada en el tiempo, con puntos Pt1, Pt2 y siguientes](docs/graficas-simuladas.png)

*Vista generada con datos simulados. No corresponde a las pruebas físicas del grupo.*

| Vista | Qué muestra |
| --- | --- |
| **Señal completa** | Cuentas ADC crudas frente al tiempo nominal. En rojo se destacan los tramos donde el programa detecta el chirp; el ruido de fondo permanece en la grabación. |
| **Distancia frente al tiempo** | Una sola curva de distancia estimada, con `Pt1`, `Pt2`… sobre ella. **Verde claro:** alejamiento; **celeste:** acercamiento; **gris:** inicio o diferencia de hasta 0,02 m respecto al punto válido anterior. En tomas largas se espacian los rótulos para que se puedan leer. |
| **Tabla de puntos** | Tiempo, distancia estimada con seis decimales, movimiento y correlación. Conserva todos los puntos válidos; al elegir una fila se resalta el punto en la gráfica. Los seis decimales son formato de visualización, no precisión comprobada. |

**Reproducir recorrido** desplaza el resaltado por la grabación ya analizada. Esta versión no muestra una tercera gráfica 1D ni calcula otra distancia con spline o Brent.

## Fundamento matemático

1. **Detección.** La correlación normalizada compara la grabación con un chirp conocido de **2 a 5 kHz**, de **0,12 s** de duración, programado cada **0,60 s**.
2. **Refinamiento.** [Lagrange](https://dlmf.nist.gov/3.3.i) ajusta una parábola a tres valores alrededor del máximo de correlación. Su vértice estima la llegada con una fracción de muestra.
3. **Calibración.** Con al menos cuatro llegadas distintas durante los primeros **3,1 s desde la primera detección**, un ajuste lineal estima la frecuencia efectiva respecto al ritmo programado. Es una ayuda para corregir el tiempo, no un segundo refinamiento ni una medición independiente del reloj.

Si $d_0$ es la distancia inicial medida, $n_0$ y $n_k$ son los índices de llegada refinados, $f_s^{\mathrm{ef}}$ es la frecuencia efectiva y $P=0{,}60\,\mathrm{s}$ es el período programado:

$$
d_k=d_0+c\left(\frac{n_k-n_0}{f_s^{\mathrm{ef}}}-kP\right),\qquad c\approx331{,}3+0{,}606T\ \mathrm{m/s}.
$$

$T$ es la temperatura del aire en °C. Al tomar diferencias, un retraso **constante** de reproducción se cancela. La latencia variable del Bluetooth, el movimiento durante la calibración y los ecos pueden alterar las estimaciones. [Ver la deducción y un ejemplo](docs/fundamento.md).

## Grabaciones y pruebas

- La aplicación guarda en `grabaciones/` las muestras ADC como **RAW** (`uint16` little-endian), el **JSON** de captura, el **WAV** emitido y su ficha **JSON**. Mantener juntos los archivos de cada toma. La conversión del índice a segundos usa el muestreo nominal para la gráfica de la señal; el RAW no guarda una marca de tiempo individual por muestra.
- El ZIP incluye grabaciones del grupo. Para reabrir una toma, usar un par **RAW + JSON** del mismo nombre; los JSON de emisión terminados en `_emision.json` no reemplazan el JSON de captura. Si el JSON indica tramas perdidas, desbordamientos o un error de captura, la aplicación no presenta distancias válidas.
- `grabaciones/` se excluye por defecto de Git. Si se publican evidencias en GitHub, seleccionar solo las tomas destinadas a compartirse y conservar el RAW, su JSON y el WAV correspondiente.

| Prueba | Qué registrar |
| --- | --- |
| **Control sin emisión** | Número de falsos positivos con el parlante en silencio. |
| **Toma estacionaria** | Distancia inicial medida, chirps programados/detectados y dispersión de las estimaciones. |
| **Acercamiento y alejamiento** | Marcas posteriores medidas con flexómetro, puntos `Pt` de cada tramo y error absoluto: `abs(distancia estimada − distancia medida)`. La referencia inicial se usa para calibrar, no para validar la exactitud. |
| **Alcance** | Repetir en marcas fijas, por ejemplo **2, 3 y 4,5 m**. Comparar detecciones frente a emisiones y documentar el error por separado. |

Las pruebas incluidas en [`tests/`](tests/) usan datos simulados y se ejecutan con `py -m unittest discover -v`. No sustituyen las mediciones físicas.

## Librerías

| Documentación oficial | Uso |
| --- | --- |
| [Arduino-ESP32](https://docs.espressif.com/projects/arduino-esp32/en/latest/) y [ADC continuo](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/adc/adc_continuous.html) | Firmware y adquisición de muestras mediante DMA. |
| [NumPy](https://numpy.org/doc/stable/) | Lectura binaria, arreglos y ajuste lineal. |
| [SciPy](https://docs.scipy.org/doc/scipy/) | Correlación y detección de picos. |
| [pySerial](https://pyserial.readthedocs.io/en/latest/) | Comunicación serie con el receptor. |
| [python-sounddevice](https://python-sounddevice.readthedocs.io/en/latest/) | Reproducción por la salida de audio del computador. |
| [Matplotlib](https://matplotlib.org/stable/) y [Tkinter](https://docs.python.org/3/library/tkinter.html) | Gráficas, ventana y tabla. |

## Estructura del proyecto

```text
GPS_Acustico/
├── README.md
├── interfaz_gps.py        # Punto de entrada
├── INICIAR_EN_WINDOWS.bat
├── requirements.txt
├── Arduino/               # Sketch del ESP32-S3
├── gps_acustico/
│   ├── config.py          # Parámetros de captura y emisión
│   ├── captura.py         # Lectura serie, audio y archivos de captura
│   ├── emision.py         # Chirp de referencia y WAV
│   ├── analisis.py        # Correlación, calibración y distancia
│   ├── metodos.py         # Interpolación cuadrática de Lagrange
│   ├── graficas.py        # Señal, distancia-tiempo y rótulos Pt
│   └── ui.py              # Controles, reproducción y tabla
├── docs/                  # Foto, esquema, vista simulada y teoría
├── grabaciones/           # Capturas locales; incluidas en el ZIP del grupo
└── tests/                 # Pruebas y datos sintéticos
```
