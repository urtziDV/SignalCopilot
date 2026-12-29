# Manual de Usuario — SignalCopilot

**SignalCopilot** es una aplicación local para ordenar y acelerar la **puesta en marcha (PEM)** de una instalación industrial: importar el listado de señales, comprobar la coherencia con el esquema eléctrico, probar E/S desde el móvil, revisar redes y hardware, seguir el avance de elementos y generar el informe de pruebas.

No necesita internet en planta. El backend (Python/FastAPI) y la interfaz (React) se ejecutan en tu portátil y pueden abrirse desde cualquier móvil o tablet conectado a la misma red Wi-Fi.

> **Versión de referencia:** 0.8.60 · **BETA**
>
> Esta edición se distribuye como beta: las funciones están en validación con equipos de campo.

> **Regla de oro:** primero importa y cruza datos; después prueba en campo; al final exporta el informe y guarda el backup.

---

## Índice

1. [Arranque rápido e interfaz](#s1)
2. [Cargar el proyecto Demo](#s2)
3. [Proyectos, PLC, esquemas y backups](#s3)
4. [Importar el RESUMEN y otros listados](#s4)
5. [I/O Check a pie de máquina](#s5)
6. [Redes & Hardware](#s6)
7. [Actuadores & Motion](#s7)
8. [Diagnóstico Online](#s8)
9. [Inventario de elementos y avance PEM](#s9)
10. [Comprobador del proyecto: Proyecto ↔ Esquema](#s10)
11. [Informe PEM, checklist y exportaciones](#s11)
12. [Auditoría de archivos externos](#s12)
13. [Instalador, actualización y copia de seguridad](#s13)
14. [Puesta en marcha paso a paso](#s14)
15. [Layout 3D](#s15)
16. [Ayuda 3D para nuevos](#s16)
17. [Problemas frecuentes](#s17)

---

<a id="s1"></a>
## 1. Arranque rápido e interfaz

### 1.1. Abrir la aplicación

- **Instalador:** ejecuta `SignalCopilot-Setup-<versión>.exe`. Se instala por usuario, sin permisos de administrador, en `%LOCALAPPDATA%\SignalCopilot`. Crea accesos directos y la entrada de desinstalación de Windows.
- **Instalación ya hecha:** abre **SignalCopilot** desde el acceso directo del Escritorio o del Menú Inicio. El lanzador arranca el backend, comprueba `/api/health` y abre el navegador.
- **Desde el repositorio:** ejecuta `.\scripts\start-signalcopilot.ps1` y abre `http://127.0.0.1:8000`.

El lanzador intenta primero `127.0.0.1`; si ya hay una instancia de SignalCopilot en marcha, no arranca otra y simplemente abre la interfaz.

### 1.2. Mapa de la barra superior

- **Selector de proyecto:** cambia entre máquinas o líneas. El proyecto activo se usa en todas las pantallas.
- **Estado de conexión:** indica si el WebSocket está online y qué driver está activo (`Mock`, `OPC UA`, `S7`, `Omron CIP`, `Logix`).
- **Altavoz:** activa/desactiva los pitidos de flancos, cruces y OK.
- **Tarjeta de red global:** selector único en la barra superior con **nombre del adaptador + IP**. La misma tarjeta se usa en Dispositivos IP, escáneres, topología, autodetección PLC y QR Móvil. Elige la interfaz correcta si tienes Wi-Fi, VPN, VMware o Ethernet a la vez.
- **QR Móvil:** muestra el código QR usando la tarjeta de red global seleccionada y la URL resultante.
- **Simulador:** abre el panel para inyectar señales, fallos y cambios en el PLC simulado.
- **STOP ALL DO:** para todas las salidas digitales del proyecto y libera los pulsos/deadman activos. Úsalo siempre que pierdas el control de una salida.
- **Tema e idioma:** alterna modo oscuro/claro y español/inglés (la traducción está orientada a navegación, acciones y avisos principales).

### 1.3. Modo móvil (pruebas remotas)

En pantallas pequeñas (menos de 768 px) la app se comporta como **herramienta remota de pruebas**:

- Entra directamente en **I/O Check** y muestra una barra superior reducida: proyecto, conexión, tarjeta de red global y **STOP ALL DO**.
- Las pestañas de navegación quedan como iconos: **Proyecto, Redes & Hardware, I/O Check, Actuadores & Motion, Diagnóstico Online, Layout 3D, Informe PEM y Ayuda 3D**.
- Se ocultan **Proyecto** e **Informe PEM**, y todos los controles de **importar, exportar, subir PDF, importar backups y exportar CSV**.
- Las **fotos de evidencia** del I/O Check siguen disponibles desde el móvil.
- En las filas de I/O Check se mantienen visibles `PLC.IN/OUT[X]`, `NC/NO`, `F-DI/F-DO`, el bus (`ASi`, IO-Link...) y el estado, además de tag, dirección, descripción y las acciones OK/NOK/esquema/foto. Tocar la fila fija la señal esperada.
- Los controles de simulación (**Abrir Simulador**, **Simular fallo hardware**, **Simular red**, **Simular ON/OFF**, etc.) se ocultan en móvil. Solo se muestran si el proyecto activo es el **Proyecto Demo**, para poder practicar.
- Para importar el RESUMEN, subir esquemas, gestionar backups o exportar informes, usa el escritorio.

![Pantalla principal con proyecto Demo activo](screenshots/01_proyectos_demo.png)

---

<a id="s2"></a>
## 2. Cargar el proyecto Demo

En **Proyecto → Proyectos & PLC**, pulsa **Cargar Proyecto Demo**. El proyecto Demo está pensado para recorrer la aplicación sin PLC físico y contiene ejemplos de todos los apartados:

| Apartado | Qué incluye |
|---|---|
| Señales | 30 señales: DI, DO, AI y AO; cableado directo, ASi, IO-Link y señales de handshake robot |
| I/O Check | Estados OK, NOK y pendientes; cruce y foto de ejemplo; analógicas con rangos Siemens/Omron |
| Redes | 7 dispositivos IP, topología simulada con baseline y último escaneo, ASi e IO-Link |
| Hardware | 4 bastidores y módulos con designaciones como `550A1`, `551A1` |
| Motion | 1 cilindro, 4 servos/variadores, 2 robots (ABB mock y Kawasaki EtherNet/IP) y handshake PLC↔robot |
| Diagnóstico | 2 árboles de enclavamientos, 10 variables en Watchtable, esquema de ejemplo |
| Elementos | 12 elementos de ejemplo con avance PEM parcial |
| Checklist | 15 puntos con estados OK, NOK, NA y pendientes |
| Auditoría | Archivos de ejemplo para analizar XML, `.L5X` y EPLAN |

**Cómo aprovecharlo:** pulsa el botón **Simulador** y ve accionando DI, DO y analógicas; después recorre I/O Check, Watchtable, Auto-cableado y Handshake. El esquema Demo está indexado para que puedas abrir sus hojas desde los botones de salto.

> Si ya tenías el proyecto Demo de una versión anterior, al recargarlo se completa con los ejemplos nuevos (watch, checklist, elementos, esquema).

---

<a id="s3"></a>
## 3. Proyectos, PLC, esquemas y backups

### 3.1. Crear, editar y eliminar un proyecto

En **Proyectos & PLC**:

- **Nuevo proyecto:** código de máquina y cliente. El nombre se genera automáticamente como `CÓDIGO CLIENTE` (por ejemplo, `PS1-2218 JUNO`). El código de máquina es obligatorio; el cliente es opcional.
- **Botón lápiz:** edita los metadatos del proyecto.
- **Botón papelera:** pide confirmación y elimina toda la información del proyecto.
- La tarjeta muestra el **progreso de I/O Check** (`OK` sobre el total de señales).

### 3.2. Configurar la conexión del PLC

Pulsa **PLC** en la tarjeta del proyecto. Puedes usar:

| Driver | Cuándo usarlo | Datos principales |
|---|---|---|
| **Mock** | Probar la app sin hardware | Simulador interno |
| **OPC UA** | Siemens S7-1200/1500 y Omron NJ/NX; también DB.PLC/SISTEMA/PROYECTO | Endpoint `opc.tcp://IP:4840`, usuario y contraseña opcionales |
| **Siemens S7** | Acceso clásico por IP | IP, rack, slot y puerto 102 |
| **Omron EtherNet/IP CIP** | Omron por variables globales | IP, puerto 44818 |
| **Rockwell Logix CIP** | ControlLogix/CompactLogix | IP, puerto 44818 y slot |

Prueba siempre con **Probar TCP / Driver** antes de salir a máquina. El resultado muestra si la librería está instalada, si el puerto responde y la latencia. Si cambias de IP o de configuración, usa **Reconectar**.

> Las credenciales OPC UA se guardan en SQLite, no se muestran en los logs ni en el endpoint de salud y **no se exportan** en el backup `.zip`.

### 3.3. Adjuntar el esquema eléctrico PDF

En **Proyecto → Verificación → Proyecto ↔ Esquema**, sección **Esquemas eléctricos (PDF) del proyecto**:

1. Pulsa **Subir esquema PDF**.
2. La app indexa las páginas y los marcadores (hojas IEC, secciones, tags).
3. Puedes abrir el visor o eliminar un esquema desde la misma lista.
4. Desde I/O Check, motores, variadores, robots o averías puedes pulsar el botón de esquema y abrir la página exacta.

Si el PDF no tiene marcadores, el visor sigue sirviendo para abrirlo, pero las búsquedas automáticas serán menos precisas. Para un resultado óptimo, exporta el PDF con sus marcadores de hoja.

![Configuración de conexión PLC con OPC UA](screenshots/02_conexion_plc_opcua.png)

### 3.4. Exportar e importar el proyecto

- **Exportar .zip:** genera un backup completo para llevar a otro PC o compartir con un compañero.
- **Importar proyecto (.zip):** crea un proyecto nuevo con ese backup.

Incluye señales, conexiones (sin credenciales), robots y sus variables, topología, fotos, PDFs, checklist, designaciones de hardware, elementos y reglas. Los archivos se guardan dentro de `backend/data/`; para una copia manual basta copiar esa carpeta.

---

<a id="s4"></a>
## 4. Importar el RESUMEN y otros listados

Ve a **Proyecto → Importar (RESUMEN / CAD)**.

### 4.1. Formatos aceptados

- **TIA Portal (Siemens):** `Name`, `Logical Address`, `Data Type`, `Comment`.
- **Sysmac Studio (Omron):** `Name`, `Data Type`, `AT`, `Comment`.
- **Studio 5000 (Rockwell):** `NAME`, `DATATYPE`, `SPECIFIER`, `DESCRIPTION`.
- **Eplan / SEE Electrical:** `Mnemónico`, dirección, `Tarjeta PLC`, `Canal`, `Hilo`, `NO/NC`, armario, bus y datos analógicos.
- **Libros `PSXXXX_RESUMEN.xlsm`:** el modo más completo.

Si subes un Excel con varias hojas, la app pide elegir la hoja. Los archivos de ejemplo están en la propia pantalla.

### 4.2. Qué importa el libro RESUMEN

- **IN / OUT / IN2 / OUT2:** señales, direcciones, descripciones, NO/NC, bus ASi/IO-Link y metadatos.
- **Red Ethernet / IP PROFINET:** PLC, pasarelas ASi, masters IO-Link y dispositivos IP.
- **Servos y variadores:** equipos de las hojas visibles de servos/variadores y de la red. Se importan modelo, referencia e IP.
- **Elementos:** hojas `ZONA`, `ROBOT`, `MOT`, `EV`, `PUERTA`, `PTO*`, `PRODUCTO*` y `PALLET*`, con sus bloques, zona, tag HMI y columnas `TEST I/O`, `TEST PROG.` y `TEST HMI`.
- **Actuadores:** a partir de las electroválvulas y señales del RESUMEN se crean/sincronizan cilindros para el banco de accionamientos.

Antes de confirmar, revisa la vista previa y elige:

- **Incluir reservas (`LIBRE` / `RESERVA`)**: normalmente desactivado.
- **Importar marcas `TEST I/O = TRUE` como OK**: para partir del estado que ya tengas en el Excel.
- **Reemplazar / Combinar**: si combinas, se actualizan las señales existentes por tag; si reemplazas, se ajusta la lista a la del archivo.

Al reimportar, las marcas de test de los elementos que hayas hecho **en la app** se conservan mientras el Excel siga en blanco; si el Excel trae un `TRUE`, se actualiza a hecho.

> Las hojas ocultas no se importan (se consideran plantillas o datos no usados). Si necesitas una hoja oculta, hazla visible y reimporta.

![Importador inteligente de señales](screenshots/03_importador.png)

### 4.3. Secuencia recomendada de importación

1. Crea el proyecto.
2. Configura la conexión PLC (o Mock).
3. Sube el **RESUMEN** y confirma.
4. Importa los backups de robots (si los tienes).
5. Entra en **Proyecto → Verificación → Proyecto ↔ Esquema**, sube el **esquema PDF** en la sección de esquemas y revisa las discrepancias.
7. Genera la checklist y empieza las pruebas.

---

<a id="s5"></a>
## 5. I/O Check a pie de máquina

**I/O Check** es la pantalla de campo. Tiene cuatro vistas: **Signal Hunter (DI)**, **Salidas (DO)**, **Analógicas (AI/AO)** y **NC & Rebotes**.

### 5.1. Elementos comunes

- **Buscador:** busca por tag, `PLC.IN[X]`, `%I`, dirección, descripción, ASi, IO-Link, hilo...
- **Filtros:** bus (`Todos`, `Cable`, `ASi`, `IO-Link`, `ConveyLinx`), seguridad (`Todas`, `Estándar`, `Safety`) y estado (`Todos`, `Pend.`, `OK`, `NOK`, `Cruces`).
- **Ordenación:** por referencia PLC, dirección, tag o estado.
- **Descripción:** aparece bajo el tag en DI, DO y en la lista de AI/AO para distinguir variables parecidas.
- **Etiquetas visibles también en móvil:** se mantienen la referencia `PLC.IN[X]`/`PLC.OUT[X]`, el estado normal `NC`/`NO`, `F-DI`/`F-DO`, el bus (`ASI 1-001`, IO-Link, etc.) y el estado de comprobación; el armario/módulo/canal y el hilo siguen en la línea de descripción.
- **Modo operador:** la cabecera de pestañas, búsqueda y filtros queda fija en escritorio al hacer scroll. Los filtros, la búsqueda, el orden, el modo compacto y las preferencias de DI/DO se guardan por proyecto.
- **Atajos de teclado:** `J`/`↓` y `K`/`↑` recorren las señales visibles, `O` marca OK, `N` marca NOK, `Enter` fija la señal DI activa como esperada y `Esc` quita la selección activa. Los atajos no actúan mientras se escribe en un campo.
- **Siguiente pendiente:** salta a la siguiente señal pendiente de la vista actual; en DI también la deja como señal esperada.
- **Selección múltiple:** marca casillas de varias filas y usa la barra azul para marcar OK/NOK, volver a pendiente o limpiar la selección. **Seleccionar visibles** selecciona todas las filas del filtro actual.
- **Compacto:** reduce la altura de fila para ver más señales en campo.

### 5.2. Signal Hunter (DI)

1. Opcionalmente elige una **señal esperada** en el desplegable (buscador con descripción).
2. Activa la escucha; el botón cambia a **Esperando flanco...**.
3. Cuando alguien acciona el sensor en campo (o el Simulador):
   - suena el aviso, aparece una tarjeta grande con flanco `0→1`/`1→0`, tag, dirección, descripción, armario, módulo, canal, hilo y bus;
   - si esperabas una señal y cambió otra, aparece el aviso de **posible cruce** y puedes registrar el cruce en ambas señales;
   - cuando una señal está marcada como **Cruce**, se muestra el tag de la señal cruzada **junto con su dirección `%I...`**, tanto en la fila de I/O Check como en los informes;
   - se detectan **rebotes** si hay demasiados flancos en pocos segundos.
4. Marca **OK**, **NOK**, **Cruce** o añade una nota/foto. El botón **Auto-siguiente** salta a la siguiente DI pendiente al marcar una OK. **Agrupar por armario** ayuda cuando hay muchas tarjetas.

La tarjeta muestra el **estado físico** (LED grande), la **dirección**, la **referencia PLC** y el bus. El estado de la señal se guarda en SQLite y se sincroniza por WebSocket con otros técnicos.

### 5.2.1. Evidencias fotográficas

- Pulsa **Foto** (o el icono de cámara en la lista) para adjuntar una evidencia a la señal.
- Cuando la señal ya tiene una foto, junto a la cámara aparece una **miniatura con un punto verde**. Púlsala para abrir el visor ampliado.
- El visor muestra **tag, dirección, descripción, autor** y la imagen; incluye **Abrir original** para verla a tamaño completo.
- Se cierra con la **X**, pulsando fuera o con **Esc**.
- La foto se sincroniza por WebSocket: los demás técnicos conectados al proyecto también ven la miniatura y pueden revisarla.

![I/O Check con Signal Hunter y simulador](screenshots/04_io_signal_hunter_sim.png)

### 5.3. Salidas (DO)

- **Vista:** por defecto las salidas se muestran como **lista compacta**, igual que las entradas. En escritorio puedes cambiar entre **Lista** y **Tarjetas** con el selector de la parte superior. En móvil se mantiene siempre la lista para no saturar la pantalla.
- **Pulso:** energiza la salida el tiempo elegido (normalmente entre 0,5 y 5 s) y la apaga sola.
- **Mantener pulsado (deadman/jog):** la salida solo permanece activa mientras mantienes pulsado; si sueltas o se corta la conexión, se apaga.
- La opción **Pedir confirmación** evita activar salidas por accidente.
- Las salidas **F-DO/Safety** están bloqueadas para forzado.
- **STOP ALL DO** de la barra superior apaga todo el proyecto inmediatamente.

![Pruebas de salidas digitales](screenshots/05_io_salidas_do.png)

### 5.4. Analógicas (AI/AO)

- Muestra **valor de ingeniería**, **valor crudo**, **mA**, **porcentaje** y una **gráfica en vivo**.
- Detecta **rotura de hilo** y **saturación**.
- **Linealidad:** captura 0 %, 50 % y 100 %, calcula el error máximo y guarda el resultado.
- En AO hay deslizador y botones `0/25/50/75/100 %` para enviar consignas.

![Verificador de analógicas 4-20 mA](screenshots/06_io_analogicas.png)

### 5.5. NC & Rebotes

- **Chequeo NC:** comprueba en un clic que setas, relés, térmicos y presostatos NC estén sanos (`1`).
- **Rebotes:** lista las señales con conmutaciones anormales en la ventana de 5 s, con nº de flancos y severidad. Los avisos **no desaparecen** al pasar la ventana: quedan registrados por proyecto e indican si el rebote **sigue pasando** o ya **ha pasado**. Cuando ya ha pasado, se puede pulsar **Confirmar y eliminar**; mientras sigue activo no se permite confirmarlo.

---

<a id="s6"></a>
## 6. Redes & Hardware

La pestaña **Redes & Hardware** se abre en **Config. Hardware** y tiene seis vistas:

1. **Config. Hardware:** dibujo por bastidores y módulos; estado (OK/aviso/error), canales, rango de direcciones, IP y modelo. Puedes editar la **designación eléctrica** de cada módulo (por ejemplo `550A1`) y guardarla en el proyecto. Si está vacía, la app intenta autocompletarla con la nomenclatura de red (CPU) o con el tag del bus/variador. **Doble clic en una tarjeta** abre una ventana con el detalle completo: errores y avisos, pilotos DIO (DI/DO) en vivo, valores de canales analógicos y tabla de todos los canales. El panel inferior permite editar la designación y simular fallos.
2. **Dispositivos IP:** inventario de PLCs, pasarelas, masters IO-Link, servos, variadores, switches y módulos remotos. Permite sincronizar con el proyecto, comprobar ping/TCP y ver latencia/errores. En la demo puedes probar el simulador para no depender de la red real.
3. **Escáner / PN / ECAT:** descubrimiento de dispositivos IP, PROFINET DCP (ver, parpadear LED, fijar IP/nombre) y EtherCAT. El modo simulado permite practicar sin hardware.
4. **Topología:** inventario esperado frente a nodos/vecinos LLDP/SNMP detectados. Guarda una **baseline** y muestra altas/bajas de nodos y enlaces. Incluye SNMPv2c y SNMPv3.
5. **ASi / IO-Link:** agrupa señales por esclavo ASi y puerto IO-Link; avisa de esclavos en dirección 0 o con fallo, y de eventos/errores IO-Link. Muestra lecturas en vivo.
6. **Analizador ASi:** analiza un backup de configuración exportado desde **ASimon** (`.ASCFZ`) y, opcionalmente, sus tags de TIA (`.xlsx`/`.xlsm`).

![Diagnóstico de redes ASi e IO-Link](screenshots/09_diagnostico_asi_iolink.png)

### 6.6. Analizador de backup ASimon

En **Redes & Hardware → Analizador ASi** puedes arrastrar o seleccionar:

- **`.ASCFZ`**: backup de configuración ASimon (obligatorio). Es un ZIP con `HardwareConfig.gz`; se lee en local.
- **`.AS3WKS`**: workspace de ASimon (opcional; ayuda a identificar el proyecto y el maestro).
- **`.xlsx` / `.xlsm`**: exportación de la tabla `PLC Tags` de TIA Portal (opcional). Si lo añades, se comprueban sus direcciones lógicas, el número de tags y los flags de diagnóstico.

El análisis muestra:

- **Maestro ASi:** nombre, referencia, IP, máscara, gateway, versión de ASimon, circuitos y esclavos.
- **Circuitos:** número de esclavos, ASi-5/Safety, direcciones y **consumo de corriente** frente al límite del maestro (verde, ámbar por encima del 80 %, rojo por encima del 100 %).
- **Esclavos:** dirección, tipo, dispositivo, corriente, corriente auxiliar y avisos (Safety, bits estándar en safety, desactivado, filtros, pre-direccionamiento).
- **Diagnóstico y recomendaciones:** cada hallazgo incluye severidad, causa, recomendación y evidencia.

Ejemplos de comprobaciones:

- Direcciones ASi duplicadas, direcciones 0 y huecos en la numeración.
- Esclavos desactivados o con filtros que ocultan errores.
- Bits estándar ASi-5 incluidos en la configuración de seguridad (ASimon recomienda no usarlos).
- Opción `HideInactiveFieldbusErrors` activada: suprime errores cuando el fieldbus está inactivo.
- Configuración estándar y de seguridad (`Config.AS3BW` y `SafetyConfig.AS3BW`) con contenido distinto.
- En el Excel de TIA: direcciones lógicas duplicadas y paths que no coinciden con el maestro.

> El analizador revisa la **configuración exportada**, no lee valores en tiempo real del maestro. Para diagnóstico en vivo usa la vista **ASi / IO-Link** con el PLC conectado.

> **Hardware config** se calcula a partir de los campos `cabinet`, `module`, `channel` y `bus_type` de las señales. Si faltan módulos, revisa la importación o corrige esos campos.

---

<a id="s7"></a>
## 7. Actuadores & Motion

La pestaña **Actuadores & Motion** tiene cinco vistas:

### 7.1. Accionamientos / EV

Banco de cilindros/electroválvulas con sus finales de carrera. Permite lanzar un **ciclo vigilado**, medir tiempos en milisegundos y detectar `TIMEOUT`, `BOTH_SENSORS_ON` o **sensores invertidos**. En la Demo hay un cilindro ASi y su electroválvula.

### 7.2. Motores & Cintas

Inventario/diagnóstico de motores y transportadores presentes en las señales o en las hojas `MOT` del RESUMEN. Muestra el estado en vivo y el mapeo de señales relacionadas.

### 7.3. Servos & Variadores

- Lista de equipos con su estado (`PENDING`, `WIRING_OK`, `TUNED`, `FAULT`).
- **Dimensionado:** inercia reflejada, relación de inercias, par de aceleración, par pico y porcentaje de par; aviso de eje vertical/freno/regenerativa y reductora recomendada.
- **Checklist de cableado/autotune:** alimentación, PE, encoder, freno, STO, red, resistencia de frenado, finales de carrera.
- **Ficha de motor:** potencia, RPM y corriente de placa; además puedes quitar el freno/térmico con confirmación.
- **Biblioteca de fallos de accionamientos:** 47 fichas de Siemens (G120C/G120/S200/S210), Omron (MX2/1S/G5) y Lenze (i550/Motec), con búsqueda normalizada (`F07900`, `7900`, `Err 16.0`, `0x3210`), filtros por fabricante, categoría, familia y tipo de evento (fallo, aviso o síntoma).
- Cada ficha incluye significado, causas posibles, comprobaciones, resolución recomendada, notas de seguridad y la fuente oficial del manual con su versión, sección y fecha de revisión, además de enlace al fabricante.
- **Añadir al informe PEM:** guarda el diagnóstico en el historial del proyecto vinculado a un variador/servo concreto, con las comprobaciones marcadas, resolución, notas y técnico. La próxima exportación PEM incluye la hoja / sección **Diagnóstico de accionamientos**.
- **Historial de intervenciones:** permite filtrar por equipo, reabrir o marcar como resuelto y eliminar registros.
- **Diagnóstico guiado:** pregunta por fabricante, tipo de equipo, si el motor gira, cuándo aparece el problema y si hay STO/seguridad; propone una lista orientativa de fichas.
- **Fuentes:** manuales oficiales del fabricante y, solo para síntomas transversales, la guía de campo de SignalCopilot. Verifica siempre la versión de firmware del equipo y las medidas de seguridad.

![Servos y variadores: dimensionado y autotune](screenshots/08_servos_autotune_fallos.png)

### 7.4. Robots

- Alta de robots con marca, modelo, controlador, protocolo, IP/puerto y variables.
- **Plantillas:** Siemens/ABB, KUKA, Fanuc, Kawasaki, etc. Kawasaki usa por defecto `ethernet_ip` y puerto **23**.
- **Importar backup:** sube los archivos del respaldo del robot (ABB `.cfg`, KUKA `.dat`, Fanuc `.ls`, Kawasaki `.as`...). La app detecta las señales y crea/actualiza las variables. En Kawasaki lee `varini` del `.PROGRAM` y `.ROBOTDATA`; las señales que terminan en `_b0` se importan como **GI** (si empiezan por `i_`) o **GO** (si empiezan por `o_`), con tipo **INT**, mientras que el resto de `i_`/`o_` quedan como DI/DO booleanas.
- **Live:** la tabla de variables muestra el valor en vivo de las variables que definas. No hay tarjetas fijas de estado/programa/error/tiempo de ciclo: esos roles deben mapearse con las señales reales del robot. En la Demo, el robot ABB usa `mock` y el Kawasaki está configurado por EtherNet/IP sin robot físico.

### 7.5. Handshake PLC↔Robot

1. Añade las señales DI/DO del handshake o pulsa **Autodetectar** para buscar patrones conocidos.
2. Pulsa **Iniciar** y acciona/observa las señales.
3. La app muestra el orden esperado, los flancos, el tiempo entre pasos y marca **OK**, **FUERA DE ORDEN**, **EXTRA** o **TIMEOUT**.
4. El proyecto Demo ya trae 6 señales de handshake (`DO_Robot_Enable`, `DI_Robot_Ready`, `DO_Robot_Start`, `DI_Robot_CycleDone`, `DO_Robot_Reset`, `DI_Robot_Error`).

---

<a id="s8"></a>
## 8. Diagnóstico Online

Aquí se agrupan las herramientas de diagnóstico en vivo:

- **¿Por qué no arranca?:** evalúa un árbol `AND`/`OR` con valores esperados y marca en rojo el bit que bloquea. En la Demo hay un árbol de marcha general y otro de permisivo robot.
- **Watchtable:** añade señales o variables OPC UA y observa su valor; en variables no-Safety puedes escribir consignas. En la Demo hay 10 variables precargadas.
- **Osciloscopio / Trace:** captura hasta 8 canales durante 30 s y exporta a CSV para ver microcortes, rebotes o retrasos.
- **Explorador OPC UA:** navega el árbol del servidor y añade nodos a Watchtable. Incluye el acceso a `DB.PLC`, `DB.SISTEMA` y `DB.PROYECTO`; el árbol de `DB.PLC` incluye **IN2**, por lo que puedes navegar a `DB.PLC.IN2` directamente desde el explorador. Si el driver principal es S7, la app abre una conexión OPC UA aparte al puerto 4840 de la IP configurada.
- **Chequeo NC:** repaso de entradas NC en reposo.
- **Rebotes:** entradas con conmutación anómala, con el mismo estado persistente **Sigue pasando / Ha pasado** y confirmación para eliminar los avisos ya pasados.
- **Auto-cableado DO→DI:** define pares salida/entrada (o usa **Autosugerir pares**), selecciona el pulso y ejecuta el **Watchdog**. La app activa la DO, comprueba que la DI esperada responde, mide el tiempo y registra el resultado. En Demo hay un par de ejemplo del cilindro; las F-DO se bloquean.

> **Explorador OPC UA:** el PLC debe tener el servidor OPC UA accesible. Si no lo tiene, verás el error de conexión y valores vacíos; no es un fallo de la app. La app usa la IP y credenciales de la conexión activa.

![Diagnóstico de enclavamientos ¿Por qué no arranca?](screenshots/10_diagnostico_enclavamientos.png)

---

<a id="s9"></a>
## 9. Inventario de elementos y avance PEM

En **Informe PEM → Elementos & zonas** tienes el inventario importado de las hojas de elementos del RESUMEN:

- **Tipos:** zona, robot, motor, electroválvula, puerta, puesto (`PTO*`), producto y pallet.
- **Datos por elemento:** tipo, grupo/bloque, número, nombre, descripción, tag HMI, zona, programa PLC y los tres tests.
- **Vista:** KPIs de elementos y avance; tarjetas por zona (pulsa una para filtrar); filtros por tipo, zona, estado y texto.
- **Marcar tests:** pulsa `TEST I/O`, `TEST PROG.` o `TEST HMI` en cada fila. Si una hoja no tiene esa columna, aparece `—` y no cuenta.
- **Persistencia:** las marcas hechas en la app se guardan y se conservan al reimportar si el Excel sigue en blanco.
- Los elementos también viajan en el backup `.zip`.

**Ejemplo de lectura:** una zona con 20 elementos y 3 tests por elemento tiene 60 casillas; el porcentaje de avance PEM se calcula sobre las casillas aplicables. Las zonas sin tests se muestran como “sin tests”.

---

<a id="s10"></a>
## 10. Comprobador del proyecto: Proyecto ↔ Esquema

En **Proyecto → Verificación → Proyecto ↔ Esquema** la app cruza las señales y servo/variadores del proyecto con los marcadores del esquema PDF:

- **Módulos/tarjetas del esquema sin referencia en el RESUMEN:** busca hojas de tipo `MÓDULO/TARJETA … E/S o CONTAJE` y comprueba si alguna de sus etiquetas aparece en las señales o variadores.
- **Servos/variadores del RESUMEN sin hoja en el esquema:** busca por tag o por número de hoja IEC (por ejemplo `316M1` → hoja `0316`).
- **Señales con dirección repetida**, **señales con la misma referencia PLC** y **servos/variadores duplicados**.
- Si no hay esquema o variadores, muestra un aviso informativo; no es un error del proyecto.

Cada aviso con página tiene botón **Ver hoja p.X** para abrirla en el visor. La comprobación se basa en los marcadores del PDF, no en el texto de todas las páginas, para evitar falsos positivos.

**Consejo:** tras importar el RESUMEN o cambiar el esquema, ejecuta este comprobador antes de empezar a probar en campo.

---

<a id="s11"></a>
## 11. Informe PEM, checklist y exportaciones

La pestaña **Informe PEM** tiene cuatro vistas:

### 11.1. Preparación PEM

La primera vista es la guía de preparación. **No genera el PDF**: revisa el proyecto y muestra el avance global y por apartados: datos del proyecto, E/S digitales, señales analógicas, elementos y sus pruebas, motores y variadores, actuadores, robots, red, topología, esquemas PDF y checklist de seguridad.

En **Motores y variadores** se comprueban los datos de motor (corriente nominal), el sentido de giro, el checklist de conexionado, el autotune completado (`TUNED`) y el térmico/freno de ejes verticales. Los pendientes indican qué equipo falta y cada tarjeta tiene un botón para abrir el apartado correspondiente. El estado se recalcula al pulsar **Actualizar**.

La etiqueta **En PDF** indica que el apartado se incluye en el informe PDF; **Solo guía** indica que se revisa aquí pero no se añade al PDF actual.

### 11.2. Resumen & incidencias

- KPIs: total, OK, NOK, cruces, pendientes y progreso.
- **Incidencias**: señales NOK/cruce con ubicación, hilo, cruce detectado y miniaturas de fotos.
- **Linealidad analógica:** resumen de los puntos 0/50/100.

### 11.3. Elementos & zonas

Es el inventario de la sección 9, con avance por zona. Se usa para preparar el estado real de la PEM antes de cerrar el informe.

### 11.4. Checklist Pre-Arranque

Checklist por secciones (seguridad, **puesta en marcha segura**, eléctrico/neumática, motores, comunicaciones) con estados `PENDIENTE`, `OK`, `NOK`, `NA`, notas, responsable y fecha. Puedes añadir, editar y borrar puntos. El Demo ya trae una checklist con estados variados.

La sección **Puesta en marcha segura** incluye las comprobaciones de validación de funciones de safety, accesos, setas de emergencia, reset, prueba con y sin carga y registro/firma. El resultado, las notas, el técnico y la fecha se incluyen en el **Acta PDF** y en la hoja **Checklist Pre-Arranque** del Excel.

Referencias orientativas: **ISO 12100** (análisis de riesgos), **ISO 13849-2** (validación), **ISO 13850** (paro de emergencia), **ISO 14118** (prevención de rearranque), **ISO 14119** (enclavamientos), **ISO 10218-1/-2** (robots), **IEC 62046** (muting) e **ISO 4414** (neumática). La aplicación concreta debe salir del análisis de riesgos.

### 11.5. Exportar

- **Exportar Excel (`.xlsx`):** libro con resumen, listado de E/S, analógicas, incidencias, checklist, motores, robots y topología/equipos según el contenido del proyecto. La hoja **Motores y Cintas** incluye el avance del checklist de conexionado y el estado de autotune.
- **Informe PEM (`.pdf`):** documento apaisado para imprimir/firmar, con resumen, incidencias, robots, topología y evidencias fotográficas. La sección de motores incluye potencia/RPM, giro, corrientes, freno, térmico, avance del checklist de conexionado y estado de autotune.
- **Hoja As-Built (`.xlsx`):** orientada a cambios de campo, cruces, motores invertidos y notas para EPLAN/SEE Electrical.

Los nombres de archivo son `PEM_<proyecto>.xlsx` y `PEM_<proyecto>.pdf`.

![Informe PEM y checklist](screenshots/12_informes_fat.png)

---

<a id="s12"></a>
## 12. Auditoría de archivos externos

En **Proyecto → Verificación → Archivos externos** puedes revisar exportaciones externas antes de ir a planta: programa PLC XML/L5X, listas EPLAN/SEE y PDF SEE Electrical. La otra sub-pestaña, **Proyecto ↔ Esquema**, se reserva para comparar lo ya importado en el proyecto con sus esquemas cargados.

- **XML / `.L5X`:** analiza TIA Portal Openness (XML), Sysmac Studio (PLCopen XML) y Rockwell Studio 5000 (`.L5X`). Detecta `DOUBLE_COIL`, `UNUSED_IO`, `UNDECLARED_TAG` y `MISSING_METADATA`.
- **Cruce PLC vs. EPLAN / SEE Electrical:** compara la tabla del proyecto con un Excel/CSV eléctrico y detecta `MISSING_IN_PLC`, `MISSING_IN_EPLAN`, `ADDRESS_MISMATCH`, `IOTYPE_MISMATCH` y `LOGIC_MISMATCH`.
- **PDF SEE Electrical:** analiza el PDF exportado con bookmarks de componentes. Si el proyecto ya tiene esquemas cargados, puedes **seleccionarlos en la lista** y pulsar **Auditar seleccionado** sin volver a subir el archivo. También puedes subir uno nuevo. Detecta:
  - **Lista de cables / mangueras:** identificadores repetidos en la misma ubicación (crítico), identificadores repetidos en ubicaciones distintas (aviso para revisar si es reutilización válida entre armarios) y líneas de la lista que no se pueden interpretar.
  - Polaridad neumática incorrecta en **parejas de dirección**:
    - `AVANCE`/`AVANZAR`/`ADELANTE` debe llevar `(+)` y `RETROCESO`/`RETROCEDER`/`ATRÁS` `(-)`.
    - `SUBIR`/`BAJAR` y `ABRIR`/`CERRAR` deben tener una dirección con `(+)` y la otra con `(-)`. El `(+)` siempre representa la salida del vástago (tubo rojo) y el `(-)` la recogida (tubo azul); según el montaje, la acción puede llamarse subir, bajar, abrir o cerrar, por lo que la palabra sola no decide el signo.
    - `SACAR`/`RECOGER` (y `SALIR`/`ENTRAR`) siguen la regla estricta: sacar/salir `(+)` y recoger/meter/entrar `(-)`.
    - Marca como crítico si ambos sentidos tienen el mismo signo o si falta una marca.
  - **Regla de bobinas:** la bobina `.1` (`W<válvula>.1`) debe activar el tubo rojo `(+)` y la bobina `.2` (`W<válvula>.2`) el tubo azul `(-)`. Se comprueba la posición de las etiquetas en el PDF para detectar bobinas cruzadas o en ubicación errónea. Se evalúa cuando la pareja de dirección es única y la asignación es inequívoca; los bloques con varios pares se revisan con la regla de polaridad general.
  - Falta de identificación de hilo en las salidas de válvula en hojas de circuito (se necesitan dos hilos distintos `W<válvula>.1` / `.2`).
  - Hilos del bloque que no coinciden con la identificación de la válvula (por ejemplo, una válvula `124QC1` con hilos `W122QC1.1` / `.2`).
  - Hilo de válvula repetido entre bloques de válvula de la misma hoja.
  - Solo se auditan componentes de tipo válvula (`QC`, `QB`, `QM`, `YV`, `EV`); los bloques de detectores o sensores con textos de dirección no se tratan como válvulas.
  - La comprobación de pareja se aplica cuando el bloque identifica las dos direcciones; una única dirección se considera válvula monoestable o bloque incompleto no concluyente.
  - Resumen de páginas, cables/hilos de la Lista de cables, válvulas analizadas y páginas con bookmarks de válvula.
- **Ir al error en el esquema:** pulsa un hallazgo de la auditoría PDF o su botón **Ver en esquema** para abrir el visor de esquemas en la página exacta. El PDF auditado se añade al proyecto (o se reutiliza si ya estaba) para que el enlace funcione también desde el historial.
- Archivos de ejemplo en un clic e historial de auditorías.
- La auditoría PDF se apoya en los bookmarks, en la Lista de cables y en el texto del PDF de SEE Electrical. Permite revisar identificadores de cable/hilo y la neumática, pero **no valida la conectividad completa del netlist** ni PDF escaneados sin capa de texto. Para una validación eléctrica completa se recomienda exportar de SEE Electrical la lista de conexiones/netlist (CSV/Excel) o facilitar el proyecto de SEE Electrical.

![Auditoría XML de TIA Portal](screenshots/11_auditoria_xml.png)

---

<a id="s13"></a>
## 13. Instalador, actualización y copia de seguridad

- **Instalador:** `SignalCopilot-Setup-<versión>.exe`, con el paquete embebido; funciona sin internet si Python 3.11+ ya está instalado. Si no hay Python, ofrece descargar e instalar Python 3.12.
- **Instalación por usuario:** `%LOCALAPPDATA%\SignalCopilot`; no requiere administrador. Al actualizar conserva `backend\data\` (proyectos, fotos, PDFs).
- **Lanzador:** `SignalCopilot.exe` comprueba el healthcheck, inicia el backend, abre el navegador y muestra las IPs LAN. Se puede ejecutar con `--port` o `--no-browser`.
- **Actualización:** la app consulta GitHub Releases, descarga el `SignalCopilot-win64.zip` y aplica la actualización sin tocar los datos. El diálogo de actualizaciones se cierra con **X**, con **Escape** o pulsando fuera.
- **Licencia:** SignalCopilot se distribuye bajo **PolyForm Noncommercial License 1.0.0**. El uso, estudio, modificación y distribución están permitidos para **fines no comerciales**; la venta, el uso con ánimo de lucro, el SaaS de pago o la integración en productos o servicios comerciales requieren una **licencia comercial aparte** del titular. Al distribuir copias o versiones modificadas debe conservarse el texto de la licencia y el **Required Notice** con la referencia al repositorio original: https://github.com/urtziDV/SignalCopilot. La licencia y la atribución están enlazadas desde la ayuda de la app y desde el repositorio. Las versiones hasta **v0.8.54** siguen amparadas por la AGPL-3.0 con la que se publicaron.
- **Backup manual:** **Exportar .zip** o copiar `backend/data/`. El ZIP del proyecto omite credenciales.
- **Desinstalación:** entrada en Aplicaciones instaladas; elimina la instalación (guarda una copia de `backend/data` antes si quieres conservar los proyectos).

---

<a id="s14"></a>
## 14. Puesta en marcha paso a paso

Este es el orden recomendado para una máquina real:

1. **Crear proyecto** y configurar cliente/código de máquina.
2. **Conectar PLC:** driver, IP y prueba TCP. Si quieres usar el **Explorador OPC UA**, comprueba que el puerto 4840 es accesible.
3. **Importar el RESUMEN** (revisa la vista previa y las opciones).
4. **Cruzar datos:** Proyecto → Verificación → Proyecto ↔ Esquema; sube ahí el **esquema PDF**, comprueba que se indexan las hojas y corrige tarjetas o servos sin hoja y señales duplicadas.
6. **Preparar el proyecto:** importa backups de robots, revisa variadores/checklist y designaciones de hardware.
7. **I/O Check:** empieza por las DI de seguridad, usa Signal Hunter con el móvil; después salidas, analógicas y NC/rebotes.
8. **Redes:** revisa dispositivos IP, topología, ASi e IO-Link; si usas DB.PLC/SISTEMA/PROYECTO, abre el **Explorador OPC UA**.
9. **Motion:** cilindros, motores, servos/variadores, robots y handshake PLC↔robot.
10. **Diagnóstico:** “¿Por qué no arranca?”, Watchtable, Trace y auto-cableado DO→DI.
11. **Elementos:** marca TEST I/O, PROG. y HMI en **Informe PEM → Elementos & zonas**.
12. **Cierre:** completa checklist, revisa incidencias y exporta Excel/PDF. Genera **Exportar .zip** como backup.

---

<a id="s15"></a>
## 15. Layout 3D

El visor **Layout 3D** representa el proyecto sobre un plano tridimensional: señales (fotocélulas, sensores, salidas), elementos (motores, electroválvulas, puertas, robots...), accionamientos y robots.

### 15.1. Detectar posiciones desde el esquema

1. Abre **Layout 3D** y pulsa **Detectar desde esquema**.
2. La app lee las hojas **LAYOUT INSTALACION** del esquema PDF y busca las nomenclaturas de los elementos del proyecto (por ejemplo `406B4`, `402B6`, `43QC1` o `3M1`).
3. Cada elemento encontrado se coloca en su posición; los no encontrados se sitúan con la distribución automática por zonas.
4. Si quieres limitar la búsqueda a una hoja, selecciónala en **Hoja** antes de detectar.

La detección es orientativa: se basa en que el PDF tenga capa de texto y en que las etiquetas del layout coincidan con la nomenclatura del proyecto. Un PDF escaneado sin texto no se puede leer automáticamente.

### 15.2. Interacción

- **Clic en un punto:** abre su ficha (tipo, zona, dirección, referencia PLC, estado y valor en vivo).
- **Enfocar cámara:** en la ficha del elemento seleccionado, centra el pivote de giro/zoom en ese punto. **Centrar** en la barra de cámara vuelve a la vista general. Las etiquetas se recolocan automáticamente para evitar solapes.
- **Abrir en I/O Check:** salta a la prueba de esa señal; si es DI, la deja como señal esperada.
- **Pulso 1 s:** fuerza un pulso en salidas digitales no Safety.
- **Simular ON/OFF:** en entradas digitales cuando el proyecto está en modo simulador.
- **Abrir en Motion / Accionamientos / Robots:** lleva el elemento a su pantalla de prueba.
- **Ver esquema p.X:** abre la hoja exacta del PDF de donde se extrajo la posición.

### 15.3. Editar posiciones

- Activa **Editar posiciones** y arrastra los puntos en el plano.
- Pulsa **Guardar posiciones** para guardarlas en el proyecto. **Reiniciar layout** elimina las posiciones guardadas y vuelve a la distribución automática.
- **Solo posicionados** muestra únicamente los elementos colocados desde el esquema; desactívalo para ver también los que están en distribución automática.
- **Etiquetas** muestra/oculta los nombres, y **Centrar** en la barra de cámara devuelve la vista isométrica a su posición inicial (también limpia el enfoque).
- Arrastra el fondo para girar la cámara, usa la rueda para acercar/alejar o los botones de zoom y giro.

> Las posiciones manuales se guardan en `layout_positions` dentro de la base de datos del proyecto.

---

<a id="s16"></a>
## 16. Ayuda 3D para nuevos

La pestaña **Ayuda 3D** es una guía visual para quien empieza: explica criterios de montaje con escenas tridimensionales que se pueden girar, ampliar y modificar. La checklist de **puesta en marcha segura** está en **Informe PEM → Checklist**, donde queda registrada y se incluye en el informe.

Los visores 3D (**Layout 3D** y **Ayuda 3D**) incorporan bajo el lienzo una barra **Cámara** con botones etiquetados: **Acercar**, **Alejar**, **Girar izq.**, **Girar der.** y **Centrar**, además de vistas predefinidas **Isométrica**, **Frontal**, **Lateral** y **Cenital**. Con ratón: **clic izquierdo** selecciona (y arrastra nodos en modo edición), **botón derecho + arrastrar** gira la cámara y la **rueda** hace zoom. En pantallas táctiles se mantiene el arrastre para girar, el **pellizco con dos dedos** hace zoom y el **doble toque** vuelve a la vista inicial/centrada (en Layout 3D, el doble clic o doble toque sobre el fondo). El giro y el zoom se realizan sobre el **centro del plano**, no sobre una esquina del sistema de coordenadas. La vista inicial de Ayuda 3D se encuadra automáticamente para dejar ver toda la barrera.

### 16.1. Barreras y resguardos

- Mueve la altura del hueco inferior con el deslizador y cambia la referencia entre **Suelo** y **Rodillos**. Con **Suelo**, el pallet se apoya en el suelo y se oculta el conveyor; con **Rodillos**, el pallet y el conveyor se muestran en su posición real.
- La escena muestra una **barrera fotoeléctrica de emisor y receptor**: emisor en un lateral del conveyor y receptor en el opuesto, con los haces entre ambos. Debajo queda el hueco inferior, con una **cota dinámica** que se mueve con el deslizador; se pone en verde cuando el hueco está entre **165 y 200 mm** y en rojo si queda por debajo o por encima. La acotación indica el punto de referencia (suelo/rodillos) y el borde inferior de la barrera. El pallet de la escena es EU 1200 × 800 × 150 mm y el resto de la instalación está a escala.
- Los postes de emisor y receptor se apoyan en **soportes metálicos con base anclada al suelo**, fuera del conveyor, unidos a los postes por brazos superiores e inferiores. La base queda siempre en el suelo aunque la referencia del hueco sea **Rodillos**, de modo que la barrera no flota sobre los rodillos.
- **Simulación:** con **Iniciar** el pallet recorre el conveyor y pasa bajo la barrera; **Pausar** congela el movimiento y **Detener** vuelve a la vista fija. La altura y la referencia se pueden cambiar en marcha.
- **Regla práctica:** el hueco inferior de la barrera fotoeléctrica debe quedar entre **165 y 200 mm** desde el suelo o desde los rodillos. Por debajo de 165 mm, el pallet vacío (130–165 mm) puede cortar o golpear la barrera; por encima de 200 mm queda un acceso inseguro.
- Prueba los botones `150`, `200` y `300 mm` para ver la diferencia.

Los **controles de simulación** están situados debajo del lienzo 3D, ocupando el ancho del visor, para que la columna derecha de ajustes de montaje no sea tan larga. La vista de Ayuda 3D dispone de **Capas** para mostrar u ocultar **Conveyor**, **Pallet**, **Carga**, **Sensores** y **Cotas**. Ocultar una capa solo afecta a la visualización; la simulación y la máquina de estados siguen funcionando. Los rodillos muestran marcas en movimiento sincronizadas con la simulación y los pallets y el conveyor tienen sombras suaves para mejorar la lectura de profundidad. Las etiquetas de la escena se recolocan automáticamente para evitar solapes.

### 16.2. Fotocélulas de muting

- Elige **Vacío** o **Con carga** y mueve la altura de las fotocélulas. Los pallets se dibujan a escala **EU 1200 × 800 × 150 mm** (largo × ancho × alto), con largueros, tacos y tablas superiores. El conveyor (4000 × 1000 mm) se prolonga 2000 mm a cada lado de la barrera, de modo que el pallet nunca queda fuera y no parece flotar en el aire; el suelo, las barreras, los sensores y el resto de elementos se han escalado en consecuencia.
- La carga es un **paletizado de cajas**: 24 cajas de cartón (4 × 3 por capa, 2 capas), con cinta y etiquetas en la capa superior y film de embalaje semitransparente. El conjunto mide 1000 × 600 × 300 mm sobre el pallet.
- La escena usa la **misma referencia que Barreras**: con **Suelo** se oculta el conveyor y el pallet queda apoyado en el suelo; con **Rodillos** se muestra el conveyor y el pallet sobre los rodillos. La altura de las fotocélulas se mide desde esa misma referencia.
- La escena muestra la **barrera fotoeléctrica emisor/receptor** que se va a mutear, con dos fotocélulas de muting en cotas distintas y **haces cruzados**. La barrera va montada en soportes metálicos con base en el suelo, fuera del conveyor, igual que en la escena de barreras.
- **Montaje:** las dos fotocélulas van en el **mismo lateral**, una al lado de la otra: **Muting 1 a 400 mm** y **Muting 2 a 200 mm** antes de la barrera. Los dos espejos van en el **lado opuesto**, también uno al lado del otro. Muting 1 apunta al espejo situado frente a Muting 2 y Muting 2 al espejo situado frente a Muting 1, de modo que los haces quedan **en cruz**. Los espejos quedan a **400 y 200 mm** de la barrera, cumpliendo el mínimo de **50 mm**.
- **Secuencia:** primero se corta **Muting 1**; después **Muting 2** sin dejar de cortar Muting 1; finalmente la **barrera** mientras siguen cortadas las dos fotocélulas. La escena muestra una cota vertical dinámica desde la referencia hasta el haz y dos cotas horizontales de 200 mm (separación entre fotocélulas y de Muting 2 a la barrera).
- La baliza blanca del emisor se enciende cuando se completa la secuencia y permanece mientras el pallet termina de cruzar la barrera.
- **Altura:** la zona correcta es **50–100 mm por encima de la parte superior del pallet**. Con un pallet de 150 mm, el haz debe quedar entre **200 y 250 mm sobre la referencia**.
- Si el haz queda **por debajo de la altura del pallet (150 mm)**, es incorrecto: el pallet vacío lo corta y el muting se activa sin carga.
- Si queda entre la parte superior del pallet y **50 mm por encima**, es incorrecto por demasiado cerca.
- Si queda a **más de 100 mm por encima** de la parte superior del pallet, es incorrecto por demasiado alto: puede no detectar la carga.
- **Simulación:** con **Iniciar** se ve el pallet cargado o vacío pasando bajo la barrera; se puede **Pausar**, **Reanudar** o **Detener**. La altura, la referencia y el estado de carga se pueden cambiar en marcha.
- **Controles de simulación:** sentido **Avance/Retroceso**, velocidad **0,5× / 1× / 2×**, botón **Paso** (avanza 100 mm y pausa), opción **Pallet corto** (600 mm), **Cola de pallets** de 1 a 3 pallets en pasadas consecutivas y botón **Fallo M2 primero** para inyectar ese fallo. El retroceso provoca el fallo de barrera sin secuencia; el pallet corto libera Muting 1 antes de tiempo.
- **Máquina de estados:** la escena evalúa de verdad `espera → Muting 1 → Muting 2 → MUTING ACTIVO → fin`. Muestra el estado actual, el tiempo de secuencia, el estado de la salida de seguridad **OSSD ON/OFF** en emisor y receptor y, si procede, el fallo: Muting 2 primero, Muting 1 liberada antes de tiempo, barrera sin secuencia o timeout de 10 s. Un fallo detiene la simulación y exige **Reiniciar** o **Detener**.
- **Baliza de muting:** si la barrera y las fotocélulas están correctamente posicionadas y se completa la secuencia `Muting 1 → Muting 2 → barrera`, aparece una **baliza blanca parpadeante sobre el emisor** con el rótulo `MUTING`, y el panel muestra `MUTING ACTIVO`. La baliza permanece hasta que el pallet termina de cruzar la barrera. Con el pallet vacío o con una altura incorrecta no se activa.
- **Escena de fallos:** los botones **Pallet vacío**, **Timeout** y **Persona** muestran el efecto de cada fallo y actualizan el estado **OSSD** y la baliza. El caso de pallet vacío deja OSSD en ON porque el peligro es precisamente que el muting se active sin carga; timeout y persona deben llevar OSSD a OFF. La secuencia incorrecta 2 → 1 se sigue probando con **Fallo M2 primero**.
- **Sí puede / No puede:** el panel resume que el muting solo es válido con carga real, secuencia 1 → 2 → barrera, dentro de 10 s, sin persona en la zona y con altura correcta. No debe activarse con pallet vacío, secuencia incorrecta, timeout, persona o altura fuera de rango.

### 16.3. Fotocélula con espejo

- Cambia entre **Diagonal (correcta)** y **Enfrentadas**.
- En diagonal, la fotocélula va **por encima del pallet** en un lado (unos **50 mm sobre la parte superior**) y el espejo **justo por encima de la tangente de los rodillos** en el lado opuesto (unos 20 mm sobre el conveyor); el haz cruza las tablas superiores y detecta el pallet.
- Los soportes van **laterales al transportador** y tienen un **ajuste máximo de 300 mm** de altura. La escena muestra la guía de ajuste del soporte.
- Enfrentadas a media altura, el haz puede pasar entre los tacos y no detectar el pallet.
- Gira la escena para ver la diagonal y el punto donde corta la tabla superior.

> La ayuda es interactiva: usa los deslizadores y botones del panel derecho y arrastra la escena para verla desde otros ángulos. Los ejemplos son orientativos: la solución final debe salir del análisis de riesgos y de la normativa vigente aplicable.

---

<a id="s17"></a>
## 17. Problemas frecuentes

**No conecta con el PLC.** Revisa IP, puerto, driver, firewall y que el PLC permita conexiones. Usa **Probar TCP / Driver** y la consola del backend.

**El Explorador OPC UA no muestra valores.** El PLC debe tener servidor OPC UA accesible en 4840. La app intenta usar el driver OPC UA si es el principal; si el driver es S7, abre una conexión OPC UA independiente con la misma IP. Si el PLC no expone OPC UA, verás `SIN DATOS` / error.

**Una señal aparece sin descripción.** Vuelve a importar el RESUMEN o corrige la descripción en el proyecto; la búsqueda y las tarjetas usan ese texto.

**No encuentro la hoja de un servo.** Sube el PDF con marcadores y ejecuta el **Comprobador del proyecto** (Verificación → Proyecto ↔ Esquema); si el PDF no tiene marcadores de servo, la app no puede deducir la hoja.

**Las pruebas de un elemento se han quedado a cero.** Los tests del Excel pueden venir vacíos; márcalos en **Elementos & zonas**. Si reimportas, las marcas de la app se conservan mientras el Excel siga en blanco.

**He perdido una salida energizada.** Pulsa **STOP ALL DO** en la barra superior. Para evitar dejar salidas forzadas, usa siempre pulso o deadman y no cierres la pestaña mientras una DO esté activa.

**La demo no tiene el esquema o el watch.** Vuelve a pulsar **Cargar Proyecto Demo** en la versión actual; se completa con los ejemplos nuevos.
