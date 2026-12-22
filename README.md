# SignalCopilot

Aplicación web local tipo «navaja suiza» para la **puesta en marcha (commissioning)**, el **chequeo de señales (I/O Check)**, el **diagnóstico online** y la **auditoría estática offline** de PLCs **Siemens (TIA Portal: S7-1200 / S7-1500)** y **Omron (Sysmac Studio: NJ / NX)**, con soporte nativo para redes **AS-Interface (ASi-3 / ASi-5)** e **IO-Link**.

Diseñada para correr localmente en un portátil Windows conectado a la red de máquina y accesibles desde móvil/tablet por Wi-Fi local (con código QR integrado).

> 📖 **Documentación:** Consulta el [Manual de Usuario en español (con capturas reales)](docs/MANUAL_USUARIO.md).

## Arquitectura

- **Backend:** Python (FastAPI + WebSockets + `asyncio`) + SQLite (`aiosqlite` en modo `WAL`)
- **Frontend:** React + TypeScript + Vite + Tailwind CSS + Zustand + Web Audio API + QR Wi-Fi
- **Drivers desacoplados (`PLCDriver`):**
  - `MockPLCDriver`: simulador interactivo (DI, cables cruzados, rebotes/*chattering*, analógicas `4–20 mA` con rotura de hilo y saturación, cilindro acoplado con sensores invertidos y fallos ASi/IO-Link).
  - `OpcUaDriver` (`asyncua`): OPC UA nativo para Siemens y Omron.
  - `SiemensS7Driver` (`python-snap7`): S7 clásico (`%I/%Q/%M/%IW/%QW/DBx.DBX`).
  - `OmronCipDriver` (`pycomm3`): EtherNet/IP CIP por variables simbólicas.

## Módulos principales

1. **Proyectos e Importador Inteligente**
   - Gestión de proyectos y conexiones PLC con **prueba TCP/latencia** y **reconexión**.
   - Importador CSV/Excel con auto-mapeo para **TIA Portal**, **Sysmac Studio**, **Studio 5000**, **Eplan** y **SEE Electrical (IGE+XAO)**.
   - **Importador nativo multi-hoja `PSXXXX_RESUMEN.xlsm`** (`Red Ethernet`, `IN`, `OUT`, `IO ASI-3`, `IO ASI-5`, `EV`, `MOT`, `PUERTA`).
   - Selector de hoja para libros Excel genéricos.

2. **I/O Check guiado a pie de máquina**
   - **Signal Hunter (DI):** detección de flancos en tiempo real con avisos sonoros (Web Audio API), tarjeta grande de señal/borna/hilo y **alerta automática de cruce de cables**.
   - **Salidas Seguras (DO):** pulso temporizado y botón *Mantener pulsado (Deadman)* gestionados por `SafetyWatchdog` en backend (auto-apagado si se pierde el WebSocket) + botón fijo **STOP ALL DO**.
   - **Analógicas (AI/AO):** valor crudo (`0–27648` Siemens / `0–8000` Omron), `mA`, `%` e ingeniería simultáneos, gráfica en vivo, alarmas de rotura de hilo / saturación y linealidad en 3 puntos (`0% / 50% / 100%`).
   - Filtros y badges dedicados para **Cableado**, **ASi** e **IO-Link**.

3. **Diagnóstico online y banco de actuadores**
   - **Redes ASi / IO-Link:** estado de esclavos ASi, alerta de **Dirección 0**, y puertos IO-Link con modelo, modo, eventos y lecturas.
   - **Chequeo de reposo (lógica NC):** verificación en un clic de setas, relés de seguridad, térmicos y presostatos.
   - **Detector de rebotes (*chattering*)** en ventana móvil.
   - **Banco de cilindros:** ciclos automáticos seguros, tiempos de avance/retroceso (`ms`) y detección de sensores invertidos.
   - **Monitor «¿Por qué no arranca?»:** árbol lógico `AND`/`OR` en vivo resaltando los bits que bloquean la marcha.

4. **Auditoría estática offline**
   - Analizador XML (TIA Portal Openness / PLCopen XML de Sysmac) para detectar `DOUBLE_COIL`, `UNUSED_IO`, `UNDECLARED_TAG` y `MISSING_METADATA`.
   - Comparador cruzado contra listados eléctricos (**Eplan** y **SEE Electrical**).

5. **Informes automáticos FAT / SAT**
   - Exportación directa a **PDF** (`reportlab` con miniaturas de fotos adjuntas) y **Excel** (`.xlsx` multi-pestaña) con KPIs y *Punch List* de incidencias.

## Arranque rápido en Windows

```powershell
# 1. Crear entorno virtual e instalar backend
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m pip install asyncua python-snap7 pycomm3

# 2. Instalar y compilar frontend
cd frontend
npm install
npm run build
cd ..

# 3. Arrancar SignalCopilot (local + Wi-Fi LAN en puerto 8000)
# Opción A: doble clic en SignalCopilot.exe (arranca el servidor y abre el navegador automáticamente)
.\scripts\build-launcher.ps1   # Genera SignalCopilot.exe en la raíz del proyecto
.\SignalCopilot.exe

# Opción B: script PowerShell
.\scripts\start-signalcopilot.ps1
```

Abrir `http://127.0.0.1:8000` (o la URL Wi-Fi impresa en consola / botón **QR Móvil**).

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
