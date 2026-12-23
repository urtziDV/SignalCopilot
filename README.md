<div align="center">

<img src="assets/signalcopilot-256.png" alt="SignalCopilot" width="96"/>

# SignalCopilot

### La «navaja suiza» local para puesta en marcha de PLCs, I/O Check, diagnóstico online, servos/variadores y auditoría FAT/SAT

[![Versión](https://img.shields.io/badge/versión-v0.1.0-0ea5e9?style=for-the-badge)](https://github.com/urtziDV/SignalCopilot)
[![Plataforma](https://img.shields.io/badge/Windows-Local_%2B_Wi--Fi_LAN-0078D4?style=for-the-badge&logo=windows&logoColor=white)](#-arranque-rápido-en-windows)
[![Tests](https://img.shields.io/badge/pytest-26_passed-10b981?style=for-the-badge&logo=pytest&logoColor=white)](#-tests-y-validación)
[![Manual](https://img.shields.io/badge/Docs-Manual_en_Español-f59e0b?style=for-the-badge&logo=readthedocs&logoColor=white)](docs/MANUAL_USUARIO.md)

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](backend/pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)](backend/pyproject.toml)
[![SQLite](https://img.shields.io/badge/SQLite-WAL_Portable-003B57?style=flat-square&logo=sqlite&logoColor=white)](backend/app/db)
[![React](https://img.shields.io/badge/React-18.3-61DAFB?style=flat-square&logo=react&logoColor=black)](frontend/package.json)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?style=flat-square&logo=typescript&logoColor=white)](frontend/package.json)
[![Vite](https://img.shields.io/badge/Vite-6.4-646CFF?style=flat-square&logo=vite&logoColor=white)](frontend/package.json)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4.0-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)](frontend/package.json)

[![Siemens](https://img.shields.io/badge/Siemens-S7--1200_%2F_S7--1500-009999?style=flat-square)](#matriz-de-compatibilidad)
[![Omron](https://img.shields.io/badge/Omron-NJ_%2F_NX-005BAC?style=flat-square)](#matriz-de-compatibilidad)
[![Rockwell](https://img.shields.io/badge/Rockwell-ControlLogix_%2F_CompactLogix-CD163F?style=flat-square)](#matriz-de-compatibilidad)
[![ASi](https://img.shields.io/badge/AS--Interface-ASi--3_%2F_ASi--5-eab308?style=flat-square)](#matriz-de-compatibilidad)
[![IO-Link](https://img.shields.io/badge/IO--Link-Masters_%26_Ports-06b6d4?style=flat-square)](#matriz-de-compatibilidad)
[![ConveyLinx](https://img.shields.io/badge/ConveyLinx-CMT_%2F_CYX-d946ef?style=flat-square)](#matriz-de-compatibilidad)

<br/>

**[Características](#-características-principales)** · **[Capturas](#-capturas-de-la-interfaz)** · **[Compatibilidad](#-matriz-de-compatibilidad)** · **[Arquitectura](#-arquitectura)** · **[Arranque Rápido](#-arranque-rápido-en-windows)** · **[Manual de Usuario](docs/MANUAL_USUARIO.md)**

<br/>

<img src="docs/screenshots/04_io_signal_hunter_sim.png" alt="SignalCopilot — I/O Check y Signal Hunter" width="96%"/>

</div>

---

## 🎯 ¿Qué resuelve SignalCopilot?

**SignalCopilot** se ejecuta **localmente en tu portátil Windows** conectado a la red de máquina (sin nube ni dependencias externas pesadas) y publica una **interfaz web responsive oscura** accesible también desde **móvil o tablet por Wi-Fi local** escaneando el **código QR** integrado.

Pensada para el día a día real en planta y FAT/SAT:

- **Sin cables cruzados sin detectar:** *Signal Hunter* canta cada flanco con audio sintetizado y avisa al instante si probando la señal `X` conmuta la señal `Y`.
- **Sin salidas forzadas por olvido:** pulsos temporizados, modo *Deadman* vigilado por `SafetyWatchdog` en backend (auto-apagado si cae el WebSocket) y botón fijo **STOP ALL DO**.
- **Sin buscar en 15 pestañas de Excel:** importador nativo multi-hoja para libros `PSXXXX_RESUMEN.xlsm` (incluyendo intralogística `PS3`, `IP PROFINET`, `Red Campo*`, `IO INTRA`, `DETECTORES` y `MOTORES`).
- **Sin peleas con servos y variadores:** calculadora de relación de inercias y par, aviso de obtención de datos desde la **chapa de características del motor**, checklists de cableado, guías de autotune y base de fallos buscable.
- **Sin actas hechas a mano:** exportación instantánea de **informe FAT/SAT profesional** en **PDF** (con miniaturas de fotos) y **Excel** multi-hoja con *Punch List*.

---

## ✨ Características principales

| Módulo | Capacidades clave |
| --- | --- |
| **1. Proyectos y Conexión PLC** | Gestión multi-proyecto en SQLite portable (`WAL`), prueba TCP/latencia, reconexión y credenciales **OPC UA** (usuario y contraseña persistidas en BD, ocultas en endpoints de salud). |
| **2. Importador Inteligente** | Auto-detección de **TIA Portal**, **Sysmac Studio**, **Studio 5000**, **EPLAN**, **SEE Electrical (IGE+XAO)** y libros multi-hoja **`PSXXXX_RESUMEN.xlsm`** (cruza `Red Ethernet`, `IP PROFINET`, `Red Campo*`, `IN`, `OUT`, `IO ASI-3/5/FIELDBUS`, `IO INTRA`, `DETECTORES`, `MOTORES`, `EV`, `MOT`, `PUERTA` y hojas visibles de drives). |
| **3. I/O Check & Signal Hunter** | Escucha de flancos DI en tiempo real con **Web Audio API**, detección de cruces, registro `OK / NOK / Cruce / Nota + Foto`, salidas DO seguras con `SafetyWatchdog`, verificador de analógicas AI/AO (`mA`, crudo, `%`, ingeniería, rotura de hilo, saturación, linealidad 0/50/100%) y filtros por **Cable**, **ASi**, **IO-Link** y **ConveyLinx**. |
| **4. Diagnóstico Online & Actuadores** | Estado de pasarelas **ASi** (con alerta de **Dirección 0**) y puertos **IO-Link**, chequeo de reposo **NC** en un clic, detector de rebotes (*chattering*), banco de cilindros (tiempos en `ms` y sensores invertidos) y árbol lógico **«¿Por qué no arranca?»** (`AND`/`OR`). |
| **5. Servos y Variadores** | Activos del proyecto, calculadora de **inercia y par** con relación de reductora recomendada y aviso de freno/regenerativa en ejes verticales, recordatorio de lectura desde **chapa de características del motor**, guías de cableado/autotune y diagnóstico de fallos (**Siemens S200/S210/S120/V90/G120C**, **Omron 1S/G5/MX2**, **Lenze i550/Motec**). |
| **6. Auditoría Estática Offline** | Analizador de **TIA Portal Openness XML**, **PLCopen XML (Sysmac)** y **Studio 5000 `.L5X`** para detectar `DOUBLE_COIL`, `UNUSED_IO`, `UNDECLARED_TAG` y `MISSING_METADATA`, además de cruce contra **EPLAN** y **SEE Electrical**. |
| **7. Informes FAT / SAT** | Exportación directa a **PDF** (`reportlab` con miniaturas de fotos adjuntas) y **Excel** (`.xlsx` multi-pestaña: Resumen FAT, Listado IO, Analógicas y *Punch List* de incidencias). |

---

## 🧩 Matriz de compatibilidad

| Categoría | Soportado |
| --- | --- |
| **PLCs & Drivers** | `MockPLCDriver` (simulador interactivo integrado) · **Siemens S7-1200 / S7-1500** (`python-snap7` y OPC UA) · **Omron NJ / NX** (EtherNet/IP CIP con `pycomm3` y OPC UA) · **Rockwell ControlLogix / CompactLogix** (EtherNet/IP CIP con `pycomm3` y OPC UA) |
| **Buses de campo** | **Cableado (`HARDWIRED`)** · **AS-Interface (`ASi-3` / `ASi-5` / `Fieldbus`)** · **IO-Link** · **ConveyLinx (`CMT` / `CYX` Pulseroller)** |
| **ECAD & Listados** | **EPLAN** · **SEE Electrical (IGE+XAO)** · **TIA Portal CSV/XLSX** · **Sysmac Studio CSV/XLSX** · **Studio 5000 CSV/XLSX** · **`PSXXXX_RESUMEN.xlsm` (`PS1` / `PS2` / `PS3`)** |
| **Auditoría de programa** | **TIA Portal Openness XML** · **Sysmac PLCopen XML** · **Rockwell `.L5X`** |
| **Servos & Variadores** | **Siemens:** `S200`, `S210`, `S120`, `V90`, `G120C` · **Omron:** `1S`, `G5`, `MX2` · **Lenze:** `i550`, `Motec` |
| **Escalado analógico** | Siemens `0–27648` · Omron `0–8000` · Rockwell `0–16383` (corriente `4–20 mA`, tensión, rotura de hilo y saturación) |

---

## 📸 Capturas de la interfaz

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/05_io_salidas_do.png" alt="Salidas DO Seguras" width="100%"/>
      <br/><sub><b>Salidas DO seguras</b> — Pulso, Deadman y STOP ALL DO</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/06_io_analogicas.png" alt="Verificador de Analógicas" width="100%"/>
      <br/><sub><b>Verificador de analógicas</b> — Crudo, mA, ingeniería y linealidad</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/07_servos_dimensionado.png" alt="Servos y Variadores — Dimensionado" width="100%"/>
      <br/><sub><b>Servos y variadores</b> — Inercia, par y aviso de chapa del motor</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/09_diagnostico_asi_iolink.png" alt="Diagnóstico ASi / IO-Link" width="100%"/>
      <br/><sub><b>Diagnóstico ASi / IO-Link</b> — Dirección 0 y eventos de puerto</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/10_diagnostico_enclavamientos.png" alt="Monitor ¿Por qué no arranca?" width="100%"/>
      <br/><sub><b>«¿Por qué no arranca?»</b> — Árbol de enclavamientos AND/OR en vivo</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/11_auditoria_xml.png" alt="Auditoría estática XML" width="100%"/>
      <br/><sub><b>Auditoría estática offline</b> — XML TIA / Sysmac / L5X y ECAD</sub>
    </td>
  </tr>
</table>

<details>
<summary><b>Ver más capturas (Proyectos, Conexión OPC UA, Importador, Autotune e Informes FAT/SAT)</b></summary>
<br/>
<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/01_proyectos_demo.png" alt="Proyectos y demo" width="100%"/>
      <br/><sub><b>Gestor de proyectos</b> y carga rápida del proyecto demo</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/02_conexion_plc_opcua.png" alt="Conexión PLC OPC UA" width="100%"/>
      <br/><sub><b>Configuración PLC</b> con usuario/contraseña OPC UA</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/03_importador.png" alt="Importador inteligente" width="100%"/>
      <br/><sub><b>Importador inteligente</b> CSV/XLSX/XLSM multi-hoja</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/08_servos_autotune_fallos.png" alt="Playbooks autotune y fallos" width="100%"/>
      <br/><sub><b>Checklists, autotune y diagnóstico de fallos</b></sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/screenshots/12_informes_fat.png" alt="Informes FAT/SAT PDF y Excel" width="60%"/>
      <br/><sub><b>Informes automáticos FAT/SAT</b> (PDF con fotos + Excel multi-pestaña)</sub>
    </td>
  </tr>
</table>
</details>

> 📖 Para una explicación paso a paso de cada pantalla y flujo de trabajo en planta, consulta el **[Manual de Usuario completo en español](docs/MANUAL_USUARIO.md)**.

---

## 🏗️ Arquitectura

```mermaid
flowchart LR
    UI["Frontend React + TypeScript\n(PC / Tablet / Móvil vía QR Wi-Fi)"] <-->|"REST + WebSocket\n(/ws/live)"| API["Backend FastAPI\n(uvicorn · asyncio)"]
    API --> DB[("SQLite WAL\n(signalcopilot.db)")]
    API --> WD["SafetyWatchdog\n(Pulse / Deadman / STOP ALL)"]
    API --> IMP["Importadores & Auditoría\n(RESUMEN.xlsm / XML / L5X / ECAD)"]
    API --> REP["Generador FAT/SAT\n(PDF reportlab + Excel openpyxl)"]
    API --> DRV["Capa abstracta PLCDriver"]
    DRV --> M["MockPLCDriver\n(Simulador)"]
    DRV --> O["OpcUaDriver\n(asyncua)"]
    DRV --> S["SiemensS7Driver\n(python-snap7)"]
    DRV --> C["OmronCip / RockwellLogix\n(pycomm3)"]
```

### Estructura del proyecto

```text
SignalCopilot/
├── backend/
│   ├── app/
│   │   ├── api/            # Endpoints REST (proyectos, señales, E/S, diagnóstico, drives, auditoría, informes) + WebSocket
│   │   ├── db/             # Modelos SQLAlchemy async y conexión SQLite WAL
│   │   ├── drivers/        # PLCDriver abstracto + Mock, OPC UA, S7, Omron CIP, Rockwell Logix
│   │   ├── schemas/        # Esquemas Pydantic v2 (incluye HARDWIRED | ASI | IOLINK | CONVEYLINX)
│   │   └── services/       # Scaling, Watchdog, Polling, Importadores, Auditor XML/L5X/ECAD, Drives, PDF/Excel
│   ├── samples/            # Plantillas de ejemplo (TIA Portal, Sysmac Studio, Studio 5000, EPLAN, SEE Electrical)
│   ├── tests/              # Suite pytest (unitarios + integración)
│   └── pyproject.toml
├── frontend/
│   └── src/
│       ├── api/            # Cliente HTTP tipado
│       ├── components/     # TopBar, QR Wi-Fi, badges (ASi / IO-Link / ConveyLinx), simulador lateral
│       ├── pages/          # Projects, Import, IOCheck, Diagnostics, Drives, Audit, Reports
│       ├── store/          # Estado global con Zustand
│       └── utils/          # Web Audio API (tonos de flanco, cruce y OK)
├── scripts/
│   ├── launcher/           # Código fuente C# del lanzador nativo SignalCopilot.exe
│   ├── build-launcher.ps1  # Compila SignalCopilot.exe con el csc.exe integrado de Windows
│   └── start-signalcopilot.ps1
└── docs/
    ├── MANUAL_USUARIO.md   # Manual completo en español
    └── screenshots/        # 12 capturas reales de la interfaz
```

---

## 🚀 Arranque rápido en Windows

### 1. Instalación inicial

```powershell
# Backend (entorno virtual + dependencias + drivers industriales)
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m pip install asyncua python-snap7 pycomm3

# Frontend (instalar dependencias y compilar)
cd frontend
npm install
npm run build
cd ..
```

### 2. Iniciar la aplicación

**Opción A — Instalador gráfico de Windows `SignalCopilot-Setup.exe` (recomendado):**

Descarga `SignalCopilot-Setup.exe` desde [GitHub Releases](https://github.com/urtziDV/SignalCopilot/releases) o compílalo localmente con:

```powershell
.\scripts\build-installer.ps1
```

Genera `release\SignalCopilot-Setup.exe` y `release\SignalCopilot-win64.zip`. Al instalarlo:
- Instala en `%LocalAppData%\SignalCopilot` (sin necesitar permisos de administrador).
- Crea el entorno Python, instala dependencias + drivers PLC y añade accesos directos en Escritorio y Menú Inicio.
- Conserva intacta la carpeta `backend\data\` en actualizaciones.
- **Auto-actualización integrada:** al iniciar, SignalCopilot comprueba en segundo plano si existe una nueva release en GitHub; si la hay, muestra un aviso en la cabecera para **descargar en segundo plano** con barra de progreso e **instalar y reiniciar** con un clic.

**Opción B — Ejecutable nativo `SignalCopilot.exe` (sin instalador):**

```powershell
# Compila SignalCopilot.exe en la raíz del proyecto (no requiere SDKs externos)
.\scripts\build-launcher.ps1
```

Haz doble clic en **`SignalCopilot.exe`** (o crea un acceso directo en el Escritorio):
- Si la app ya está corriendo, lo detecta en `/api/health` y abre el navegador directamente.
- Si no está corriendo, levanta `uvicorn`, muestra la URL local + IPs Wi-Fi LAN y **abre el navegador automáticamente**.
- Soporta `--port <N>` y `--no-browser`.

**Opción C — Script PowerShell:**

```powershell
.\scripts\start-signalcopilot.ps1
```

Abre `http://127.0.0.1:8000` en tu portátil o escanea el botón **QR Móvil** en la cabecera para conectarte desde un móvil/tablet en la misma red Wi-Fi.

---

## ⚙️ Variables de entorno opcionales

| Variable | Descripción | Por defecto |
| --- | --- | --- |
| `SIGNALCOPILOT_PORT` | Puerto HTTP utilizado por `SignalCopilot.exe` | `8000` |
| `SIGNALCOPILOT_DATA_DIR` | Carpeta donde se almacenan `signalcopilot.db` y las fotos adjuntas | `backend/data` |
| `SIGNALCOPILOT_TEST_RESUMEN_PATH` | Ruta opcional a un `.xlsm` real para ejecutar el test de integración de solo lectura | *(desactivado)* |

---

## 🧪 Tests y validación

```powershell
# Backend (pytest)
backend\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend (type-check + build de producción)
cd frontend
npx tsc --noEmit
npm run build
```

---

<div align="center">

Hecho para ahorrar horas en planta durante la puesta en marcha y las pruebas FAT/SAT 🛠️

**[⬆️ Volver arriba](#-signalcopilot)** · **[📖 Leer Manual de Usuario](docs/MANUAL_USUARIO.md)**

</div>
