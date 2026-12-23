# Manual de Usuario — SignalCopilot

**SignalCopilot** es una aplicación web local pensada para agilizar la **puesta en marcha (commissioning)**, el **chequeo de señales (I/O Check)**, el **diagnóstico online**, la **puesta en marcha de servos/variadores** y la **auditoría estática offline** de instalaciones industriales con:

- **PLCs:** Siemens (TIA Portal: S7-1200 / S7-1500), Omron (Sysmac Studio: NJ / NX) y Rockwell (Studio 5000: ControlLogix / CompactLogix).
- **Redes de campo:** Cableado directo, **AS-Interface (ASi-3 / ASi-5 / ASi Safety Fieldbus)** e **IO-Link**.
- **Servos y variadores:** Siemens (`S200/S210/S120`, `G120C/G120`), Omron (`1S/G5`, `MX2/RX2`) y Lenze (`i550 Cabinet/Motec`).

---

## Índice

1. [Requisitos y arranque rápido](#1-requisitos-y-arranque-rápido)
2. [Barra superior, audio, QR Wi-Fi y parada de salidas](#2-barra-superior-audio-qr-wi-fi-y-parada-de-salidas)
3. [Proyectos y configuración de conexión PLC (incluido OPC UA)](#3-proyectos-y-configuración-de-conexión-plc)
4. [Importador inteligente de señales (CSV, Excel y `PSXXXX_RESUMEN.xlsm`)](#4-importador-inteligente-de-señales)
5. [I/O Check a pie de máquina](#5-io-check-a-pie-de-máquina)
6. [Servos y Variadores (Dimensionado, Autotune y Fallos)](#6-servos-y-variadores)
7. [Diagnóstico online y redes ASi / IO-Link](#7-diagnóstico-online-y-redes-asi--io-link)
8. [Auditoría estática offline (XML / `.L5X` / Eplan)](#8-auditoría-estática-offline)
9. [Informe de pruebas de inicio PEM e incidencias](#9-informe-de-pruebas-de-inicio-pem-e-incidencias)
10. [Consejos prácticos en planta](#10-consejos-prácticos-en-planta)

---

## 1. Requisitos y arranque rápido

SignalCopilot se ejecuta localmente en tu portátil Windows y almacena cada proyecto en una base **SQLite portable** (`backend/data/signalcopilot.db`).

Para arrancarlo:
- **Forma más rápida (recomendada):** haz doble clic en **`SignalCopilot.exe`** (en la raíz del proyecto; puedes crear un acceso directo en el Escritorio). Arranca el servidor y abre automáticamente el navegador en `http://127.0.0.1:8000`. Si necesitas regenerarlo tras clonar el repo, ejecuta `.\scripts\build-launcher.ps1`.
- **Desde PowerShell:**

```powershell
.\scripts\start-signalcopilot.ps1
```

La consola mostrará:
- **URL local en el portátil:** `http://127.0.0.1:8000`
- **URL(s) Wi-Fi local:** `http://192.168.x.x:8000` para abrir la misma interfaz desde un móvil o tablet conectado a la misma red que el portátil.

> **Sugerencia:** El backend sirve directamente la interfaz compilada en un único puerto (`8000`), sin necesitar servicios externos ni internet en planta.

---

## 2. Barra superior, audio, QR Wi-Fi y parada de salidas

La cabecera superior permanece siempre visible en todas las pantallas:

- **Selector de proyecto:** permite cambiar al instante entre distintas máquinas o líneas.
- **Indicador de conexión en tiempo real:** muestra si el WebSocket está `Online` y el driver activo (`Mock`, `OPC UA`, `S7`, `Omron CIP` o `Logix`).
- **Botón de sonido (altavoz):** activa o silencia los tonos sintetizados (Web Audio API): flanco `0→1`, flanco `1→0`, alerta doble de **cruce de cables** y confirmación `OK`. En móvil/tablet se desbloquea con el primer toque.
- **QR Móvil:** abre un código QR con la IP Wi-Fi local del portátil para escanearlo desde la tablet o teléfono en campo.
- **Simulador:** abre el panel lateral interactivo del `MockPLCDriver` (visible cuando el proyecto usa el simulador).
- **Botón rojo `STOP ALL DO`:** disponible en todo momento. Fuerza **todas** las salidas digitales del proyecto a `0` y libera cualquier *lease* activo en el backend. Cuando hay una salida energizada, parpadea mostrando el contador de salidas activas.

---

## 3. Proyectos y configuración de conexión PLC

En la pestaña **Proyectos** puedes crear nuevas máquinas, consultar el progreso de verificación I/O o pulsar **Cargar Proyecto Demo** para probar la aplicación completa sin PLC físico (24 señales con cableado, ASi e IO-Link, cilindro acoplado, árbol de enclavamientos y 4 servos/variadores de ejemplo).

![Pantalla de Proyectos con el proyecto Demo activo](screenshots/01_proyectos_demo.png)

### Configurar la conexión PLC

Pulsa el botón **PLC** de cualquier proyecto para abrir el editor de conexión. Puedes elegir entre:

- **`MockPLCDriver` (Simulador):** pruebas offline sin hardware.
- **`OPC UA` (`asyncua`):** recomendado para Siemens S7-1200/1500 y Omron NJ/NX. Permite definir **Endpoint URL** (`opc.tcp://IP:4840`), **Usuario OPC UA** y **Contraseña OPC UA** (con botón de mostrar/ocultar). Si dejas el usuario vacío, conecta en modo anónimo. Las credenciales quedan guardadas en SQLite y nunca se muestran en los logs ni en el endpoint de salud.
- **`Siemens S7` (`python-snap7`):** acceso clásico por IP, Rack, Slot y puerto `102` (`%I`, `%Q`, `%M`, `%IW`, `%QW`, `DBx.DBX`).
- **`Omron EtherNet/IP CIP` (`pycomm3`):** lectura/escritura simbólica por nombre de variable global (puerto `44818`).
- **`Rockwell Logix CIP` (`pycomm3`):** ControlLogix / CompactLogix (puerto `44818`, `Slot = 0` para CompactLogix o slot del procesador en ControlLogix).

![Modal de configuración de conexión PLC en modo OPC UA con usuario y contraseña](screenshots/02_conexion_plc_opcua.png)

Antes de salir a máquina, usa:
- **Probar TCP / Driver:** comprueba que la librería esté disponible, verifica conectividad TCP al puerto del PLC y muestra la latencia en `ms`.
- **Reconectar:** reinicia la sesión del driver tras cambiar parámetros o cableado.

---

## 4. Importador inteligente de señales

En la pestaña **Importar** puedes arrastrar o seleccionar cualquier archivo `.csv`, `.xlsx` o `.xlsm`. La app detecta automáticamente delimitador (`;`, `,`, `TAB`), codificación (`UTF-8` / `CP1252`), fabricante y perfil:

- **TIA Portal (Siemens):** `Name`, `Logical Address`, `Data Type`, `Comment`.
- **Sysmac Studio (Omron):** `Name`, `Data Type`, `AT`, `Comment`.
- **Studio 5000 (Rockwell):** `NAME`, `DATATYPE`, `SPECIFIER`, `DESCRIPTION`.
- **Listados eléctricos tipo Eplan y SEE Electrical (IGE+XAO):** `Armario`/`Localización`, `Módulo`/`Tarjeta PLC`, `Canal`/`Borna PLC`, `Hilo`/`Equipotencial`, `Mnemónico`, `NO/NC`, rangos analógicos y metadatos de bus (`ASi` / `IO-Link`).
- **Selector de hoja:** si subes un Excel multi-hoja genérico, aparece un desplegable para elegir la hoja exacta.

![Importador inteligente con plantilla TIA Portal y mapeo automático de columnas](screenshots/03_importador.png)

### Modo Libro Resumen (`PSXXXX_RESUMEN.xlsm`)

Si subes un libro multi-hoja tipo `PSXXXX_RESUMEN.xlsm` (con pestañas `IN`, `OUT` y al menos una de `Red Ethernet`, `IO PLC`, `IO ASI-3`, `IO ASI-5`, `EV`, `MOT`), SignalCopilot activa automáticamente el **Modo Libro Resumen**:

- Lee **`Red Ethernet`** para detectar el PLC (Siemens, Omron o Rockwell), su IP y las pasarelas ASi (deduplicando filas sin IP).
- Procesa **`IN` y `OUT`**, filtra reservas (`LIBRE` / `RESERVA`) opcionalmente, genera tags únicos y extrae variables simbólicas Omron (`IN_NODO0_0`, `OUT_NODO0_0`...) desde las columnas `MAPEO IN/OUT OMRON`.
- Cruza direcciones con **`IO ASI-5`**, **`IO ASI-3`** e **`IO ASI FIELDBUS`** para etiquetar automáticamente esclavo, bit y modelo.
- Detecta e importa los equipos listados en `Servos SIEMENS`, `Servos OMRON`, `Variadores SIEMENS`, `Variadores OMRON` y `Variadores LENZE`.
- Opciones configurables antes de confirmar: *Incluir reservas (`LIBRE`)*, *Actualizar IP/fabricante PLC*, *Importar marcas `TEST I/O = TRUE` como OK* y *Reemplazar / Combinar*.

---

## 5. I/O Check a pie de máquina

La pestaña **I/O Check** concentra las tres herramientas diarias de verificación en planta, junto con un buscador y filtros rápidos por red (`Todos | Cable | ASi | IO-Link`).

### 5.1. Signal Hunter (Entradas Digitales — DI)

Activa el modo escucha en tiempo real:

1. **(Opcional) Selecciona una "Señal esperada"** para activar el **detector automático de cruces**.
2. Cuando alguien acciona un sensor en campo (o pulsas **Pulso** en el **Simulador** lateral), suena un aviso y aparece una **tarjeta gigante** con:
   - Flanco detectado (`0 → 1` o `1 → 0`), lógica `NO/NC` y **badge `ASi` / `IO-Link`** con nodo o puerto.
   - Tag, dirección PLC, armario, módulo, canal, hilo y descripción.
   - Aviso de **REBOTE** si la señal conmuta demasiadas veces en 3 segundos.
3. Si esperabas la señal X y se activa la señal Y, aparece un banner amarillo de **posible cruce de cables** con un botón de un toque para **Registrar Cruce (X ↔ Y)** en ambas señales.
4. Valida con botones grandes táctiles: **OK**, **NOK**, **CRUCE**, nota rápida o **Foto** (en móvil abre directamente la cámara trasera).

![I/O Check en modo Signal Hunter con tarjeta gigante ASi y panel lateral Simulador](screenshots/04_io_signal_hunter_sim.png)

### 5.2. Salidas Seguras (DO)

Para evitar dejar bobinas, motores o electroválvulas forzadas por olvido (por ejemplo, si la tablet pierde cobertura Wi-Fi), todas las salidas se gestionan mediante un **watchdog en backend**:

- **Pulso momentáneo:** activa la salida durante el tiempo elegido (`0.5 s` a `5.0 s`) con barra de cuenta atrás y apagado automático.
- **Mantener pulsado (*Deadman / Jog*):** mantiene la salida activa solo mientras tienes el dedo/ratón pulsado (renueva *heartbeat* cada `200 ms`; si se suelta o se corta el WebSocket, se apaga sola).
- **Pedir confirmación:** casilla opcional para solicitar confirmación antes de energizar.

![Pruebas seguras de Salidas Digitales (DO) con modo pulso y deadman](screenshots/05_io_salidas_do.png)

### 5.3. Verificador de Analógicas (AI / AO)

Muestra simultáneamente:
- Valor en **unidades de ingeniería** (`bar`, `°C`, `L/min`, `kg`, `%`...), **corriente (`mA`)**, **valor crudo PLC** (`0–27648` Siemens, `0–8000` Omron, `0–16383` Rockwell) y **porcentaje**.
- **Gráfica SVG en vivo** con líneas de referencia de `4 mA` y `20 mA`.
- Alertas inmediatas de **Rotura de hilo (`< 3.6 mA`)** y **Saturación (`> 20.5 mA`)**.
- **Prueba de linealidad en 3 puntos (`0% / 50% / 100%`):** captura el valor leído en cada punto y calcula automáticamente el error máximo `%FS`.
- En salidas analógicas (`AO`), incluye deslizador y botones rápidos (`0% / 25% / 50% / 75% / 100%`) para mandar consignas.

![Verificador de señales analógicas 4-20 mA con tendencia en vivo y prueba de linealidad](screenshots/06_io_analogicas.png)

---

## 6. Servos y Variadores

La pestaña **Servos / Variadores** ayuda a resolver los cuellos de botella más frecuentes en puesta en marcha de ejes y cintas (**Siemens S200/S210/G120C**, **Omron 1S/G5/MX2** y **Lenze i550/Motec**):

### 6.1. Equipos del proyecto y estado

Lista todos los servos y variadores (creados manualmente, cargados desde Demo o importados desde un `PSXXXX_RESUMEN.xlsm`) con su estado (`PENDING`, `WIRING_OK`, `TUNED`, `FAULT`) y badges de **relación de inercias** y **% par pico**.

### 6.2. Dimensionado rápido (Inercia y Par)

Calculadora en tiempo real para detectar antes de perder horas en autotune si el motor está mal dimensionado o si falta reductora:

- Calcula la **inercia reflejada** y la **relación de inercias** (`JL / (i² · Jm)`):
  - `≤ 5:1` → **OK**
  - `5:1 – 10:1` → **WARNING**
  - `> 10:1` → **CRITICAL** (muestra la **reductora mínima recomendada** para bajar a `5:1`).
- Calcula el **par de aceleración**, **par pico requerido** y **% sobre el par del motor**.
- Con la casilla **Eje vertical**, añade margen de gravedad y advierte sobre freno de retención 24 VDC y resistencia de frenado regenerativo.
- Permite guardar los valores directamente en el equipo seleccionado.

![Calculadora de dimensionado de inercia y par para servo eje vertical](screenshots/07_servos_dimensionado.png)

### 6.3. Conexionado, Autotune y Parámetros clave

Incluye checklists de cableado guardables en SQLite por equipo (alimentación/PE apantallado, conector encoder/OCC, freno 24 VDC, doble canal **STO**, red PROFINET/EtherCAT, resistencia de frenado, finales de carrera), guía paso a paso de **autotune** y tabla de parámetros clave para cada familia.

![Checklist de conexionado, guía de autotune y parámetros clave para servo/variador](screenshots/08_servos_autotune_fallos.png)

### 6.4. Buscador de fallos y síntomas

Permite filtrar por fabricante (`Siemens`, `Omron`, `Lenze`), categoría (`Servo` / `Variador`) o texto libre (códigos como `F07900`, `F07452`, `F30002`, `Err 16.0`, `Err 85.0`, `E37`, `0x2310`, `0x3210`, `0xFF06`, o síntomas como `vibra`, `STO`, `eje cae`, `giro invertido`), devolviendo causa probable y acción correctiva.

---

## 7. Diagnóstico online y redes ASi / IO-Link

La pestaña **Diagnóstico** ofrece cinco herramientas en vivo:

1. **ASi / IO-Link:** agrupa las señales por esclavo **ASi** (`3A`, `4A`, `4B`, `1-001`...) y por puerto **IO-Link** (`P1..P8`). Muestra alerta si hay un **esclavo ASi sin direccionar en Dirección 0**, fallos `MISSING` / `PERIPHERAL_FAULT` / `CONFIG_ERROR`, y eventos IO-Link (`NO_DEVICE`, `WRONG_DEVICE`, `EVENT_WARNING`) con código y lectura en vivo.

![Vista de diagnóstico de redes AS-Interface (ASi) y puertos IO-Link](screenshots/09_diagnostico_asi_iolink.png)

2. **Chequeo NC:** verifica en un clic que todas las setas de emergencia, relés de seguridad, térmicos y presostatos normalmente cerrados estén en estado sano (`1`).
3. **Rebotes (*Chattering*):** lista entradas digitales que conmutan con frecuencia anormal en la ventana móvil de 5 segundos (indicando número de flancos, Hz aproximados y severidad `WARNING` / `CRITICAL`).
4. **Cilindros (Banco de actuadores):** agrupa bobina(s) + finales de carrera, ejecuta un **ciclo seguro** avance/retroceso vigilado por watchdog, mide los **tiempos en `ms`** y alerta automáticamente de **`SENSORS_INVERTED`**, **`BOTH_SENSORS_ON`** o **`TIMEOUT`**.
5. **¿Por qué no arranca? (Enclavamientos):** evalúa en vivo un árbol lógico `AND` / `OR` de condiciones de marcha, resaltando en rojo exactamente qué bit bloquea el arranque de la línea.

![Monitor de enclavamientos ¿Por qué no arranca? resaltando en rojo el bit bloqueante](screenshots/10_diagnostico_enclavamientos.png)

---

## 8. Auditoría estática offline

La pestaña **Auditoría** permite revisar el programa antes de llegar a planta sin estar conectado al PLC:

- **Auditoría XML / `.L5X`:** analiza exportaciones de **TIA Portal Openness (XML)**, **Sysmac Studio (PLCopen XML)** y **Rockwell Studio 5000 (`.L5X`)** detectando:
  - **`DOUBLE_COIL` (`CRITICAL`):** posibles dobles escrituras sobre la misma salida física.
  - **`UNUSED_IO` (`WARNING`):** señales declaradas en la tabla que no se usan en la lógica.
  - **`UNDECLARED_TAG` (`WARNING`):** variables tipo E/S usadas en la lógica que faltan en la tabla del proyecto.
  - **`MISSING_METADATA` (`INFO`):** señales usadas sin descripción o dirección.
- **Cruce PLC vs. Eplan / SEE Electrical:** compara la tabla del proyecto contra el listado eléctrico Excel/CSV exportado desde Eplan o SEE Electrical para detectar `MISSING_IN_PLC`, `MISSING_IN_EPLAN`, `ADDRESS_MISMATCH`, `IOTYPE_MISMATCH` y `LOGIC_MISMATCH`.
- Incluye **archivos de ejemplo** listos para auditar en un clic y guarda el **historial de auditorías** en SQLite.

![Auditoría estática XML de TIA Portal detectando doble bobina, tag no declarado y E/S sin usar](screenshots/11_auditoria_xml.png)

---

## 9. Informe de pruebas de inicio PEM e incidencias

En la pestaña **Informe PEM** ves el resumen ejecutivo de avance (Total, OK, NOK, Cruces, Pendientes y % progreso), las **incidencias** (con ubicación, hilo, cruce detectado y miniaturas de fotos adjuntas) y la tabla de **linealidad analógica**.

![Pantalla del informe de pruebas de inicio PEM con KPIs e incidencias](screenshots/12_informes_fat.png)

Desde los botones superiores puedes descargar en vivo:
- **Exportar Excel (`.xlsx`):** libro estilizado con 4 pestañas (`Resumen PEM`, `Listado IO` incluyendo columna `Red / Nodo`, `Analógicas` e `Incidencias`).
- **Informe PEM (`.pdf`):** informe profesional apaisado listo para imprimir o firmar (con bloques de firma de puesta en marcha, eléctrico y cliente) e incrustación automática de las fotos subidas.

---

## 10. Consejos prácticos en planta

- **Trabajo con dos personas:** lleva el portátil junto al armario PLC (conectado por cable Ethernet a la red de máquina) y abre SignalCopilot desde el móvil/tablet por Wi-Fi usando el botón **QR Móvil** para pulsar `OK / NOK / Foto` caminando por la línea.
- **Primera prueba segura:** antes de conectar salidas reales a un PLC, valida tu lista importada con `MockPLCDriver` y utiliza el **Auditor XML** para cazar dobles bobinas.
- **Copia de seguridad:** todo el proyecto (señales, fotos, auditorías y equipos) vive dentro de `backend/data/`; copiar esa carpeta te sirve como backup portable de la puesta en marcha.
- **Servos con vibración en autotune:** revisa primero la **Relación de inercias** en **Servos / Variadores → Dimensionado**. Si supera `10:1`, no pierdas tiempo forzando ganancias: ajusta reductora o mecánica antes del autotune.
