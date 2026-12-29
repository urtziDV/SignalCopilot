<div align="center">

<img src="assets/signalcopilot-256.png" alt="SignalCopilot" width="96"/>

# SignalCopilot

### La «navaja suiza» local para puesta en marcha industrial: PLCs, I/O Check, diagnóstico online, servos/variadores e informe de pruebas de inicio PEM

[![Versión](https://img.shields.io/badge/versión-v0.8.60-0ea5e9?style=for-the-badge)](https://github.com/urtziDV/SignalCopilot/releases)
[![Plataforma](https://img.shields.io/badge/Windows-Setup.exe_%2B_Wi--Fi_LAN-0078D4?style=for-the-badge&logo=windows&logoColor=white)](#-arranque-rápido-en-windows)
[![Tests](https://img.shields.io/badge/pytest-105_passed-10b981?style=for-the-badge&logo=pytest&logoColor=white)](#-tests-y-validación)
[![Licencia](https://img.shields.io/badge/Licencia-PolyForm_Noncommercial_1.0.0-0ea5e9?style=for-the-badge)](LICENSE)
[![Manual](https://img.shields.io/badge/Docs-Manual_en_Español-f59e0b?style=for-the-badge&logo=readthedocs&logoColor=white)](docs/MANUAL_USUARIO.md)
[![Changelog](https://img.shields.io/badge/Changelog-Keep_a_Changelog-0ea5e9?style=for-the-badge&logo=gitbook&logoColor=white)](CHANGELOG.md)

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

**[Características](#-características-principales)** · **[Capturas](#-capturas-de-la-interfaz)** · **[Compatibilidad](#-matriz-de-compatibilidad)** · **[Arquitectura](#-arquitectura)** · **[Arranque Rápido](#-arranque-rápido-en-windows)** · **[Licencia](#-licencia-y-propiedad-intelectual)** · **[Manual](docs/MANUAL_USUARIO.md)**

<br/>

<img src="docs/screenshots/04_io_signal_hunter_sim.png" alt="SignalCopilot — I/O Check y Signal Hunter" width="96%"/>

</div>

---

## 🎯 ¿Qué resuelve SignalCopilot?

**SignalCopilot** se ejecuta **localmente en tu portátil Windows** conectado a la red de máquina (sin nube ni dependencias externas pesadas) y publica una **interfaz web responsive con modo oscuro y modo claro de alto contraste**, accesible también desde **móvil o tablet por Wi-Fi local** escaneando el **código QR** integrado.

Pensada para el día a día real en planta y para las pruebas de inicio PEM:

- **Sin cables cruzados sin detectar:** *Signal Hunter* canta cada flanco con audio sintetizado, ofrece un **selector con buscador y comentario completo de cada señal** (`SETA EMERGENCIA...`) y avisa al instante si probando la señal `X` conmuta la señal `Y`.
- **Seguridad real frente a errores:** distinción automática **Safety (`F-DI` / `F-DO`)** con **bloqueo de forzado en `F-DO`** (HTTP `403`), **badges IEC `-| |- NO` y `-|/|- NC`** de alta visibilidad, pulsos/Deadman vigilados por `SafetyWatchdog` y botón fijo **STOP ALL DO**.
- **Estado de conexión honesto en 1 clic:** la cabecera muestra si estás en **`PLC Online`**, **`Simulador`**, **`Sin PLC`** (con error exacto) o **`Desconectado`**, permitiendo alternar sin perder tu IP ni credenciales OPC UA.
- **Sin buscar en 15 pestañas de Excel ni 500 páginas de PDF:** importador nativo multi-hoja `PSXXXX_RESUMEN.xlsm` (`PS1`/`PS2`/`PS3`, `IP PROFINET`, `Red Campo*`, `IO INTRA`, `DETECTORES`, `MOTORES` y **extracción de variadores/servos desde `Red Ethernet` + `MOT`**) e **indexador/visor de esquemas eléctricos PDF** para saltar a la página del tag, servo o nodo ASi.
- **Sin peleas con servos y variadores:** calculadora de relación de inercias y par, aviso de obtención de datos desde la **chapa de características del motor**, checklists de cableado, guías de autotune y base de fallos buscable.
- **Sin actas hechas a mano e instalador listo:** exportación instantánea de **informe de pruebas de inicio PEM** en **PDF** (con fotos) y **Excel**, **instalador GUI `SignalCopilot-Setup-<versión>.exe`**, icono propio y **auto-actualización en segundo plano** desde GitHub Releases.

---

## ✨ Características principales

| Módulo | Capacidades clave |
| --- | --- |
| **1. Proyectos, Conexión y Esquemas PDF** | Gestión multi-proyecto en SQLite portable (`WAL`), alta por **código de máquina + cliente** con nombre automático (`PS1-2218 JUNO`), prueba TCP/latencia, credenciales **OPC UA** persistidas (ocultas en endpoints de salud), **conmutador `PLC real / Simulador / Desconectar` en 1 clic** e **indexador/visor de esquemas eléctricos PDF** en **Proyecto → Verificación → Proyecto ↔ Esquema** (`pypdf` con salto por tag, hoja IEC y bus; subida, apertura y borrado desde la propia lista; botones ocultos automáticamente si el proyecto no tiene PDF). |
| **2. Importador Inteligente** | Auto-detección de **TIA Portal**, **Sysmac Studio**, **Studio 5000**, **EPLAN**, **SEE Electrical (IGE+XAO)** y libros multi-hoja **`PSXXXX_RESUMEN.xlsm`** (cruza `Red Ethernet` con celdas combinadas para variadores/IPs, `IP PROFINET`, `Red Campo*`, `IN`, `OUT`, `IO ASI-3/5/FIELDBUS`, `IO INTRA`, `DETECTORES`, `MOTORES`, `EV`, `MOT`, `PUERTA` y hojas visibles de drives). |
| **3. I/O Check, Signal Hunter & Safety** | Escucha de flancos DI con **Web Audio API**, **selector de señal esperada con buscador por comentario/tag/hilo**, **badges IEC `-| |- NO` y `-|/|- NC`**, detección automática **Safety (`F-DI` / `F-DO`)** con filtro `Todas / Estándar / Safety` y **bloqueo de forzado en `F-DO`**, cruces con **tag + dirección `%I...`** de la señal cruzada, pestaña **`Salidas (DO)`** con `SafetyWatchdog` (pulso/deadman), analógicas AI/AO (`mA`, crudo, `%`, ingeniería, rotura de hilo, saturación, linealidad 0/50/100%) y filtros por **Cable**, **ASi**, **IO-Link** y **ConveyLinx**. |
| **4. Diagnóstico Online & Actuadores** | Estado de pasarelas **ASi** (con alerta de **Dirección 0**) y puertos **IO-Link**, chequeo de reposo **NC** en un clic, doble clic en tarjetas de **Config. Hardware** para ver detalle, errores y pilotos DIO/canales, detector persistente de rebotes (*chattering*) con confirmación de avisos ya pasados, banco de cilindros (tiempos en `ms` y sensores invertidos) y árbol lógico **«¿Por qué no arranca?»** (`AND`/`OR`). |
| **5. Servos y Variadores** | Activos del proyecto, calculadora de **inercia y par** con relación de reductora recomendada y aviso de freno/regenerativa en ejes verticales, recordatorio de lectura desde **chapa de características del motor**, guías de cableado/autotune y diagnóstico de fallos (**Siemens S200/S210/S120/V90/G120C**, **Omron 1S/G5/MX2**, **Lenze i550/Motec**). |
| **6. Auditoría de archivos externos** | Dentro de **Proyecto → Verificación → Archivos externos**: analizador de **TIA Portal Openness XML**, **PLCopen XML (Sysmac)** y **Studio 5000 `.L5X`** para detectar `DOUBLE_COIL`, `UNUSED_IO`, `UNDECLARED_TAG` y `MISSING_METADATA`, además de cruce contra **EPLAN** y **SEE Electrical** y auditoría de **PDF SEE Electrical**. |
| **7. Informe de pruebas de inicio PEM** | Incluye la guía **Preparación PEM** (no genera el PDF): avance global y por apartados de E/S, analógicas, elementos, motores (datos, giro, checklist de conexionado, autotune, freno/térmico), actuadores, robots, red, topología, esquemas y checklist, con enlaces directos a cada apartado. Exportación a **PDF** (`reportlab` con miniaturas de fotos adjuntas) y **Excel** (`.xlsx` multi-pestaña: Resumen PEM, Listado IO, Analógicas, Incidencias, Checklist Pre-Arranque y Motores y Cintas con conexionado/autotune). Incluye la **checklist de puesta en marcha segura** con estado, notas, técnico y fecha, además de referencias orientativas ISO en PDF y Excel; los cruces incluyen la dirección `%I...` de la señal cruzada. |
| **8. Inventario de elementos y avance PEM** | Importa del RESUMEN las hojas `ZONA`, `ROBOT`, `MOT`, `EV`, `PUERTA`, `PTO*`, `PRODUCTO*` y `PALLET*` con su zona, tag HMI y estado de `TEST I/O`, `TEST PROG.` y `TEST HMI`. Muestra avance por zonas y permite marcar los tests desde la app, conservando el progreso al reimportar. |
| **9. Comprobador del proyecto (Proyecto ↔ Esquema)** | Dentro de **Proyecto → Verificación → Proyecto ↔ Esquema**: cruza las señales y servos/variadores importados del **RESUMEN** con los marcadores del **esquema PDF**; detecta tarjetas/módulos sin referencia, servos/variadores sin hoja y señales con dirección o referencia PLC duplicada. En la misma sub-pestaña se gestionan los **esquemas eléctricos del proyecto** (subir, abrir visor y eliminar). |
| **10. Experiencia, Instalador & Updates** | **Modo oscuro / claro** de alto contraste con botón Sol/Luna persistido, **icono propio** en EXEs/accesos directos/favicon, **instalador GUI `SignalCopilot-Setup-<versión>.exe`**, lanzador **`SignalCopilot.exe`** con apertura automática del navegador, CI de **GitHub Releases** y **auto-actualizador en segundo plano**. |
| **11. Layout 3D interactivo** | Visor 3D del proyecto con señales, elementos, variadores y robots. Detecta posiciones desde las hojas **LAYOUT INSTALACION** del esquema PDF por nomenclatura, permite recolocar y guardar posiciones, filtrar/buscar y pulsar sensores o salidas desde el propio plano. |
| **12. Ayuda 3D para nuevos** | Presentación interactiva con escenas 3D a escala real para criterios de campo: barrera fotoeléctrica emisor–receptor con hueco de 165–200 mm sobre soportes metálicos anclados al suelo, muting secuencial con dos fotocélulas alineadas en un lateral, espejos en el opuesto y haces cruzados (Muting 1 → Muting 2 → barrera), y montaje diagonal de fotocélula con espejo. Pallets EU 1200 × 800 × 150 mm, paletizado de cajas 4 × 3 × 2 y resto de elementos proporcionados. Simulación con máquina de estados de muting, fallos (incluido fallo inyectado M2 primero, pallet vacío, timeout y persona en la zona), OSSD, baliza blanca, avance/retroceso, velocidad, paso a paso, pallet corto y cola de 1-3 pallets; vistas predefinidas, encuadre automático, zoom con pinza y doble toque, capas de visualización, etiquetas inteligentes, enfoque de elementos, rodillos en movimiento y sombras; cajas con film y etiquetas. |
| **13. Analizador de backup ASi** | Sube un `.ASCFZ` de ASimon (y opcionalmente tags de TIA) para revisar maestro, circuitos, esclavos, direccionamiento, corriente, bits estándar en safety, filtros de diagnóstico y opciones que ocultan errores, con causa y recomendación. |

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
      <br/><sub><b>Auditoría de archivos externos</b> — XML TIA / Sysmac / L5X y ECAD</sub>
    </td>
  </tr>
</table>

<details>
<summary><b>Ver más capturas (Proyectos, Conexión OPC UA, Importador, Autotune e Informe PEM)</b></summary>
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
      <img src="docs/screenshots/12_informes_fat.png" alt="Informe PEM PDF y Excel" width="60%"/>
      <br/><sub><b>Informe de pruebas de inicio PEM</b> (PDF con fotos + Excel multi-pestaña)</sub>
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
    API --> REP["Generador PEM\n(PDF reportlab + Excel openpyxl)"]
    API --> DRV["Capa abstracta PLCDriver"]
    DRV --> M["MockPLCDriver\n(Simulador)"]
    DRV --> O["OpcUaDriver\n(asyncua)"]
    DRV --> S["SiemensS7Driver\n(python-snap7)"]
    DRV --> C["OmronCip / RockwellLogix\n(pycomm3)"]
```

### Estructura del proyecto

```text
SignalCopilot/
├── .github/workflows/
│   └── release.yml         # CI en GitHub Actions: compila y publica Releases (v*.*.*)
├── assets/                 # Icono maestro (signalcopilot.ico multiresolución y PNGs 256/512)
├── backend/
│   ├── app/
│   │   ├── api/            # REST (proyectos, señales, E/S, diagnóstico, drives, esquemas PDF, updates, auditoría, informes) + WS
│   │   ├── db/             # Modelos SQLAlchemy async y auto-migración SQLite WAL
│   │   ├── drivers/        # PLCDriver abstracto + Mock, OPC UA, S7, Omron CIP, Rockwell Logix
│   │   ├── schemas/        # Esquemas Pydantic v2 (HARDWIRED | ASI | IOLINK | CONVEYLINX + is_safety)
│   │   └── services/       # Scaling, Watchdog, Polling, Importadores, Esquemas PDF, Updater, Auditor XML/L5X/ECAD, Drives, PDF/Excel
│   ├── samples/            # Plantillas de ejemplo (TIA Portal, Sysmac Studio, Studio 5000, EPLAN, SEE Electrical)
│   ├── tests/              # Suite pytest (105 passed, 1 skipped opcional)
│   └── pyproject.toml
├── frontend/
│   ├── public/             # Favicon y touch-icons para móvil/tablet
│   └── src/
│       ├── api/            # Cliente HTTP tipado y hook WebSocket
│       ├── components/     # TopBar (estado real PLC + modo claro/oscuro + updates), ExpectedSignalPicker, SchematicViewerModal, badges IEC/Safety/Bus
│       ├── pages/          # Projects, Import, IOCheck, Diagnostics, Drives, Audit, Reports
│       ├── store/          # Estado global con Zustand (proyectos, señales, esquemas, tema, conexión)
│       └── utils/          # Web Audio API (tonos de flanco, cruce y OK)
├── scripts/
│   ├── launcher/           # Código fuente C# del lanzador nativo SignalCopilot.exe
│   ├── installer/          # Código fuente C# WinForms del instalador SignalCopilot-Setup-<versión>.exe
│   ├── build-launcher.ps1  # Compila SignalCopilot.exe con icono incrustado
│   ├── build-installer.ps1 # Empaqueta release/SignalCopilot-win64.zip y SignalCopilot-Setup-<versión>.exe
│   └── start-signalcopilot.ps1
├── docs/
│   ├── MANUAL_USUARIO.md   # Manual completo en español
│   └── screenshots/        # 12 capturas reales de la interfaz
├── LICENSE                 # PolyForm Noncommercial License 1.0.0
└── ATTRIBUTION.md          # Required Notice y referencia obligatoria al repositorio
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

**Opción A — Instalador gráfico de Windows `SignalCopilot-Setup-<versión>.exe` (recomendado):**

Descarga `SignalCopilot-Setup-<versión>.exe` desde [GitHub Releases](https://github.com/urtziDV/SignalCopilot/releases) o compílalo localmente con:

```powershell
.\scripts\build-installer.ps1
```

Genera `release\SignalCopilot-Setup-<versión>.exe` y `release\SignalCopilot-win64.zip`. Al instalarlo:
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

## 📜 Licencia

**Copyright © 2026 urtziDV.**

SignalCopilot se distribuye bajo la **PolyForm Noncommercial License 1.0.0**. Puedes usar, estudiar, modificar y redistribuir el software para fines no comerciales según esa licencia. Es una licencia **source-available**, no una licencia open source de la OSI.

**Uso comercial:** la venta, el uso con ánimo de lucro, el SaaS de pago, la integración en productos o servicios comerciales y la prestación de servicios remunerados requieren una **licencia comercial aparte** concedida por el titular de los derechos.

**Atribución obligatoria:** cualquier copia, modificación o distribución permitida debe conservar el **Required Notice** y la referencia al repositorio original: https://github.com/urtziDV/SignalCopilot. El aviso está incluido en `LICENSE` y resumido en [ATTRIBUTION.md](ATTRIBUTION.md).

- Texto completo de la licencia: [LICENSE](LICENSE)
- Atribución requerida: [ATTRIBUTION.md](ATTRIBUTION.md)
- Avisos de componentes de terceros: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)
- Repositorio original: https://github.com/urtziDV/SignalCopilot
- Esta distribución no incluye garantía de ningún tipo; consulta la licencia.

Las versiones hasta **v0.8.54** se publicaron bajo AGPL-3.0; los derechos ya concedidos sobre esas versiones no se revocan. La licencia PolyForm Noncommercial se aplica desde **v0.8.55**. Si necesitas una licencia comercial, contacta con el titular de los derechos.

---

<div align="center">

Hecho para ahorrar horas en planta durante la puesta en marcha y las pruebas de inicio PEM 🛠️

**[⬆️ Volver arriba](#signalcopilot)** · **[📖 Leer Manual de Usuario](docs/MANUAL_USUARIO.md)** · **[🔒 Licencia](LICENSE)**

</div>
