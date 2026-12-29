# Changelog

Todos los cambios notables de **SignalCopilot** se documentan en este archivo.

El formato sigue [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto utiliza [Versionado Semántico 2.0.0](https://semver.org/lang/es/).

## [No publicado]

### Añadido

- En preparación: ampliación de fuentes y familias de la biblioteca de fallos.

## [0.8.60] - 2026-12-29

### Añadido

- **Informe PEM → Preparación PEM:** guía general de completitud que no genera el PDF. Muestra avance global y por apartados: datos del proyecto, E/S digitales, analógicas, elementos, motores/variadores, actuadores, robots, red, topología, esquemas PDF y checklist.
- En **Motores y variadores** se comprueban datos de motor, sentido de giro, checklist de conexionado, autotune completado (`TUNED`) y térmico/freno de ejes verticales.
- Cada apartado muestra los pendientes/incidencias, un botón para abrir directamente la sección correspondiente y si se incluye o no en el PDF (`En PDF` / `Solo guía`).
- El **PDF** y el **Excel** de motores incluyen ahora el avance del checklist de conexionado y el estado de autotune; el PDF añade potencia, RPM y par nominal en la descripción del motor.

### Cambiado

- **Informe PEM** abre por defecto en la nueva pestaña **Preparación PEM**; el resumen, elementos y checklist siguen disponibles en sus pestañas.

## [0.8.59] - 2026-12-29

### Cambiado

- **Layout 3D** se mueve en la navegación principal para quedar justo antes de **Informe PEM**.

## [0.8.58] - 2026-12-29

### Añadido

- **Config. Hardware:** doble clic en una tarjeta de módulo abre una ventana emergente con el detalle completo: estado, modelo, armario, direcciones, IP/bus, errores y avisos, pilotos DIO (DI/DO) en vivo, valores analógicos y tabla de todos los canales.
- La ventana se puede cerrar con **Esc**, con la **X**, pulsando fuera o con el botón **Cerrar**; incluye **Ver en esquema PDF** cuando hay esquemas cargados.

## [0.8.57] - 2026-12-28

### Corregido

- **Redes & Hardware** abre siempre en la primera sub-pestaña, **Config. Hardware**, en lugar de recordar la última vista o cargar la pestaña de dispositivos IP.

## [0.8.56] - 2026-12-27

### Cambiado

- **Auditoría Offline** y **Comprobador** se unifican en una sola pestaña de **Proyecto**: **Verificación**.
- Dentro de Verificación hay dos sub-pestañas claras:
  - **Archivos externos** (antes Auditoría Offline): programa PLC XML/L5X, listas EPLAN/SEE y PDF SEE Electrical.
  - **Proyecto ↔ Esquema** (antes Comprobador): datos importados del proyecto frente a los esquemas PDF cargados, con gestión de PDFs incluida.
- Manual y README actualizados con la nueva organización.

## [0.8.55] - 2026-12-27

### Licencia

- SignalCopilot pasa a distribuirse bajo **PolyForm Noncommercial License 1.0.0** desde esta versión. El uso comercial, la venta, el SaaS de pago y la integración en productos o servicios comerciales requieren una licencia comercial aparte.
- Añadido el **Required Notice** con la referencia obligatoria al repositorio original en `LICENSE`, y el resumen de atribución en `ATTRIBUTION.md`.
- Actualizados README, manual, ayuda integrada, avisos de terceros e instalador con la nueva licencia y la atribución obligatoria.
- Las versiones hasta **v0.8.54** se publicaron bajo AGPL-3.0 y sus derechos ya concedidos no se revocan.

## [0.8.54] - 2026-12-27

### Cambiado

- La gestión de **esquemas eléctricos PDF** (subir, listar, abrir visor y eliminar) se ha movido de la pantalla de **Proyectos** a **Proyecto → Comprobador**, en la sección **Esquemas eléctricos (PDF) del proyecto**.
- La pantalla de Proyectos queda centrada en las tarjetas de proyecto y el alta/edición; los esquemas ya no se mezclan con esa vista.
- Manual y README actualizados con la nueva ubicación.

## [0.8.53] - 2026-12-27

### Cambiado

- **Ayuda 3D:** los postes de la barrera fotoeléctrica y de muting se apoyan ahora en **soportes metálicos con base anclada al suelo**, fuera del conveyor, con brazos de unión. Ya no aparecen flotando sobre los rodillos.

## [0.8.52] - 2026-12-27

### Documentación

- **README** actualizado: estado de tests, alta de proyectos por código y cliente, cruces con dirección `%I...`, informe PEM con checklist de puesta en marcha segura y referencias ISO, y Ayuda 3D con la escena de fallos de muting.
- **Manual de usuario** revisado con la checklist movida a Informe PEM, rebotes persistentes con confirmación, cruces con dirección, eliminación del Visor DB PLC y nuevo subtítulo de marca **COMMISSIONING SUITE**.
- Retiradas las referencias a los temas 3D de LOTO y Teach y a Kaizen en la documentación pública.

## [0.8.51] - 2026-12-27

### Cambiado

- En **I/O Check**, la indicación de cruce muestra ahora el tag de la señal cruzada **y su dirección `%I...`**.
- Los **informes PDF y Excel**, el resumen PEM y el As-Built incluyen también la dirección de la señal cruzada.
- Eliminado el botón/pestaña **Visor DB PLC**, redundante con **Explorador OPC UA**. El árbol `DB.PLC`/`DB.SISTEMA`/`DB.PROYECTO` se consulta desde el explorador.
- Manual y textos de interfaz actualizados sin referencias al visor eliminado.
- **Rebotes persistentes:** los avisos de chattering se guardan por proyecto y ya no desaparecen al pasar la ventana de detección. Indican **SIGUE PASANDO** o **HA PASADO**; cuando ya ha pasado se pueden **confirmar y eliminar**. Mientras sigue activo no se permite confirmarlo.
- Marca simplificada a **Commissioning Suite** en cabecera, instalador, acceso directo, lanzador y arranque: ya no se presenta como una herramienta solo de PLC.

## [0.8.50] - 2026-12-27

### Cambiado

- **Ayuda 3D:** eliminados los temas **LOTO / consignación** y **Teach / velocidad reducida**; la ayuda 3D queda centrada en barreras, muting y fotocélula con espejo.
- La **checklist de puesta en marcha segura** pasa a **Informe PEM → Checklist**, como sección persistente **Puesta en marcha segura** con seis comprobaciones.
- La checklist se integra en el procedimiento del proyecto: estado, notas, técnico y fecha se guardan por proyecto.
- El **informe PDF** incluye ahora responsable y fecha de cada punto, y tanto PDF como Excel incluyen las referencias orientativas de seguridad.
- Los proyectos con checklist ya creada reciben automáticamente la sección de puesta en marcha segura si faltaba.

## [0.8.49] - 2026-12-27

### Corregido

- Contraste en tema claro del **checklist de puesta en marcha segura**: los ítems marcados como hechos usan ahora texto verde oscuro sobre fondo verde claro, legible.

## [0.8.48] - 2026-12-27

### Cambiado

- En **Nuevo proyecto** se elimina el campo **Nombre**. El nombre se genera automáticamente como **Código Máquina + Cliente**; por ejemplo, `PS1-2218` + `JUNO` → `PS1-2218 JUNO`.
- **Código Máquina** pasa a ser obligatorio en el alta y en la edición del proyecto.
- La edición de proyecto también recalcula el nombre con código y cliente, y muestra una vista previa.
- El campo de cliente sigue siendo opcional; si está vacío, el nombre queda solo con el código de máquina.

## [0.8.47] - 2026-12-27

### Cambiado

- La presentación **Kaizen** y sus recursos quedan **solo en local**; `docs/kaizen` está ignorado por Git y ya no se publica en el repositorio.
- El instalador excluye `docs/kaizen` para que el material local no se distribuya.
- Eliminados el enlace del README y la imagen del manual que apuntaban a recursos de Kaizen.

## [0.8.46] - 2026-12-27

### Añadido

- **Fotocélulas de muting:** nueva **Escena de fallos** con pallet vacío, timeout y persona en la zona. Muestra el estado OSSD y la baliza, y añade la comparativa **Sí puede / No puede**.
- Nuevo ejemplo 3D **LOTO / consignación** con 8 pasos: eléctrico, neumático, gravedad, acumuladores, verificación de ausencia de energía, candado, tarjeta y retirada ordenada.
- Nuevo ejemplo 3D **Teach / velocidad reducida** con habilitación de 3 posiciones y comprobación de velocidad.
- **Checklist de puesta en marcha segura** con seis comprobaciones y referencias a ISO 12100 e ISO 13849-2.

## [0.8.45] - 2026-12-27

### Cambiado

- Subtítulo de marca en la cabecera: **PLC COMMISSIONING SUITE**, alineado con el texto del instalador.
- Eliminada la referencia a marcas Siemens / Omron / Rockwell de la cabecera.

## [0.8.44] - 2026-12-27

### Añadido

- En **Auditoría Offline → PDF SEE Electrical** aparece un selector con los **PDFs ya cargados en el proyecto**.
- Botón **Auditar seleccionado** para lanzar la auditoría sobre un esquema existente sin volver a subirlo.
- Nuevo endpoint de auditoría sobre un esquema indexado del proyecto; los hallazgos conservan el enlace al visor en la página exacta.

## [0.8.43] - 2026-12-27

### Añadido

- Regla de bobinas neumáticas: la bobina `.1` (`W<válvula>.1`) debe activar el tubo rojo `(+)` y la bobina `.2` (`W<válvula>.2`) el tubo azul `(-)`.
- La auditoría PDF comprueba la posición de las etiquetas de dirección junto a cada hilo para detectar bobinas `.1`/`.2` cruzadas o en ubicación errónea.
- Nuevo hallazgo crítico `NEUMATICA_BOBINA`; por ejemplo, en KARTOGROUP `58QC1` muestra que `.2` está junto a `RETROCESO (+)` en lugar de `(-)`.

### Limitación

- La regla de bobinas se aplica a bloques con una única pareja de dirección y una asignación de hilo inequívoca. Los bloques con varios pares de dirección (varios cilindros/funciones) se auditan con la regla general de `(+)`/`(-)`.

## [0.8.42] - 2026-12-27

### Añadido

- Al pulsar un hallazgo de la auditoría PDF (o el botón **Ver en esquema**) se abre el **visor de esquemas** en la página exacta del error.
- El PDF auditado se guarda y se indexa como esquema del proyecto; si se vuelve a auditar el mismo archivo, se reutiliza en lugar de duplicarlo.
- Los hallazgos de la auditoría PDF guardan la página y el identificador del esquema para que el salto funcione también desde el historial de auditorías.

## [0.8.41] - 2026-12-27

### Corregido

- Contraste del resumen de la **auditoría PDF SEE Electrical** en tema claro: fondo, texto principal y nota explicativa ahora usan colores de alto contraste.
- Añadidas reglas de tema claro para los tintes esmeralda `bg-emerald-950/20`, `border-emerald-500/30` y `text-emerald-300/70`.

## [0.8.40] - 2026-12-27

### Añadido

- Auditoría de la **Lista de cables/mangueras** del PDF de SEE Electrical, además de la neumática.
- Detecta identificadores de cable/hilo repetidos en la misma ubicación (crítico) y repetidos en ubicaciones distintas (aviso para revisar si es reutilización válida entre armarios).
- Detecta líneas de la Lista de cables no interpretables.
- El resumen de la auditoría PDF muestra filas de la Lista de cables y repeticiones entre ubicaciones.
- Pruebas con los cuatro PDF reales:
  - JUNO: 209 filas, sin duplicados.
  - KARTOGROUP: 498 filas; repetidos entre ubicaciones `PROF14;` y `WRF1`.
  - RADIADORES: 177 filas, sin duplicados.
  - ULMA: 764 filas; 15 identificadores repetidos entre ubicaciones (por ejemplo `W839P1`, `W12TC1`, `W235X1`).

### Limitación conocida

- La lista de cables permite auditar identificadores de cable/hilo, no la conectividad completa del netlist. Para validar conexiones, bornas y continuidad eléctrica se necesita un export de conexiones/netlist de SEE Electrical (CSV/Excel) o el propio proyecto.

## [0.8.39] - 2026-12-27

### Añadido

- La auditoría PDF de SEE Electrical revisa todas las parejas de dirección neumática: `AVANCE/RETROCESO`, `SUBIR/BAJAR`, `ABRIR/CERRAR` y `SACAR/RECOGER`, con sus sinónimos.
- En cada pareja debe haber una dirección con `(+)` (salida del vástago, tubo rojo) y otra con `(-)` (recogida, tubo azul). En `AVANCE/RETROCESO` y `SACAR/RECOGER` se aplica regla estricta; en `SUBIR/BAJAR` y `ABRIR/CERRAR` se exige la pareja (+) y (-), ya que la palabra depende del montaje del cilindro.
- Detecta hilos del bloque que no coinciden con la identificación de la válvula (por ejemplo, válvula `124QC1` con hilos `W122QC1.1` / `.2`).
- El resumen de la auditoría PDF muestra las parejas de dirección comprobadas.

### Probado con

- **PS1-2214 KARTOGROUP:** polaridad incorrecta en `58QC1` (avance y retroceso ambos `+`).
- **PS2188 ULMA:** 16 parejas de dirección comprobadas; 2 identificaciones de hilo no coincidentes (`124QC1` con `W122QC1` y `202QC2` con `W203QC2`).
- **PS1-2218 JUNO** y **PS1-2211 RADIADORES ORDOÑEZ:** sin hallazgos de polaridad en las parejas detectadas.

## [0.8.38] - 2026-12-27

### Añadido

- Auditoría de esquemas **PDF de SEE Electrical** en **Auditoría Offline**.
- Detecta polaridad neumática incorrecta en válvulas: avance (`AVANCE`, `AVANZAR`, `ADELANTE`) debe ser `(+)` y retroceso (`RETROCESO`, `RETROCEDER`, `ATRÁS`) `(-)`, incluyendo ambos signos iguales o invertidos.
- Detecta falta de polaridad en etiquetas de dirección, falta de identificación de hilo en salidas de válvula de doble efecto e hilo repetido entre bloques de válvula de la misma hoja.
- Resumen de páginas del PDF, bookmarks, páginas con válvulas y válvulas analizadas.
- La auditoría PDF se guarda en el historial de auditorías del proyecto.
- Pruebas con los cuatro esquemas SEE Electrical reales: PS1-2218 JUNO, PS1-2214 KARTOGROUP, PS1-2211 RADIADORES ORDOÑEZ y PS2188 ULMA.

## [0.8.37] - 2026-12-26

### Añadido

- Licencia **GNU Affero General Public License v3.0 (AGPL-3.0)** en `LICENSE`, con README y avisos de componentes de terceros.
- Sección de licencia AGPL-3.0 dentro de la ayuda de la app, con enlaces al código fuente, licencia y avisos de terceros.
- `THIRD-PARTY-NOTICES.md` incluido en el instalador junto con `LICENSE`.

### Cambiado

- La insignia **BETA** se muestra junto al título **SignalCopilot** en la barra superior.
- Eliminadas las insignias BETA duplicadas de la cabecera de la ayuda y de la zona de versión.

## [0.8.36] - 2026-12-26

### Añadido

- 7 fichas nuevas de Lenze 8200 motec (OC1, OC2, OC3, OC4, OC5, OC6 y LU) con fuente del manual oficial.
- Cobertura de familia **Motec** en la biblioteca de fallos.

## [0.8.35] - 2026-12-25

### Añadido

- Biblioteca de fallos de accionamientos con 40 fichas de Siemens (G120C/G120/S200/S210), Omron (MX2/1S/G5) y Lenze i550.
- Búsqueda normalizada de códigos (`F07900`, `7900`, `Err 16.0`, `0x3210`) y por síntoma.
- Filtros por fabricante, categoría, familia y tipo de evento (fallo, aviso o síntoma).
- Fichas ampliadas con significado, causas, comprobaciones, resolución, seguridad y fuente oficial (manual, versión, sección y fecha de revisión) con enlace al fabricante.
- Botón **Añadir al informe PEM** con vinculación a un variador/servo del proyecto, comprobaciones, resolución, notas y técnico.
- Historial de intervenciones por proyecto y equipo, con reapertura, resolución y eliminación.
- Diagnóstico guiado orientativo por preguntas rápidas.
- Hoja de Excel **Diagnóstico accionamientos** y sección PDF del informe PEM con las intervenciones.

### Cambiado

- La pestaña **Fallos y Síntomas** pasa a ser una biblioteca con búsqueda normalizada y fichas ampliadas.
- Los informes PEM incluyen el historial de diagnósticos de accionamientos.

## [0.8.34] - 2026-12-25

### Corregido

- El diálogo de actualizaciones se renderiza en `document.body` mediante un portal y ya no queda recortado por el `backdrop-filter` de la barra superior.
- El diálogo se puede cerrar con la **X**, con **Escape** o pulsando fuera; además tiene scroll interno y `role="dialog"`/`aria-modal`.

## [0.8.33] - 2026-12-25

### Añadido

- Insignia **BETA** en la barra superior y en la cabecera de Ayuda 3D.
- Aviso de versión beta en la cabecera de la documentación.

### Cambiado

- Se documenta el historial de versiones en `CHANGELOG.md` siguiendo Keep a Changelog y SemVer.

## [0.8.32] - 2026-12-25

### Añadido

- Modo operador en I/O Check: navegación con `J/K` y flechas, `O` para OK, `N` para NOK, `Enter` para fijar la DI esperada y `Esc` para salir.
- Botón **Siguiente pendiente**, selección múltiple con acciones masivas OK/NOK/Pendiente y botón **Seleccionar visibles**.
- Modo compacto de filas.
- Cabecera de filtros fija en escritorio.
- Persistencia por proyecto de pestaña, filtros, búsqueda, orden, agrupación, auto-siguiente y preferencias de DO.
- Carga diferida de páginas y división del bundle por rutas.
- Caché del fondo estático del canvas de Ayuda 3D (suelo y cuerpo del conveyor).
- Actualización selectiva de lecturas en vivo y `useDeferredValue` para el buscador.

### Cambiado

- Las filas de I/O Check usan `content-visibility: auto` para reducir el trabajo de pintado en listas largas.
- El bundle principal pasa de ~810 KB a ~282 KB (84 KB gzip); las páginas se cargan bajo demanda.

### Corregido

- Lecturas repetidas sin cambios ya no provocan actualizaciones ni repintados innecesarios.

## [0.8.31] - 2026-12-25

### Corregido

- Columnas de las filas de I/O Check alineadas con anchos fijos para **Esperar**, estado, OK/NOK y acciones.
- Los huecos de esquema y foto se reservan aunque la fila no tenga esos elementos, evitando el desfase entre filas.
- Mismo tratamiento aplicado a **Salidas (DO)**.

## [0.8.30] - 2026-12-25

### Cambiado

- El panel de simulación se mueve debajo del lienzo 3D de Ayuda 3D para acortar la columna de ajustes de montaje.

## [0.8.29] - 2026-12-25

### Corregido

- Conveyor ampliado a 4000 × 1000 mm, con 2000 mm antes y 2000 mm después de la barrera.
- Suelo ampliado a 4600 × 1600 mm para soportar el nuevo tramo.
- El recorrido del pallet se limita a `x = 3100` para que el pallet completo nunca sobresalga del conveyor.

## [0.8.28] - 2026-12-25

### Añadido

- Gestión automática de etiquetas para evitar solapes en las escenas de Ayuda 3D y Layout 3D.
- Botón **Enfocar cámara** en Layout 3D para situar el pivote de giro/zoom en el elemento seleccionado.
- **Centrar** limpia el enfoque de cámara.

## [0.8.27] - 2026-12-25

### Añadido

- Marcas en movimiento sobre los rodillos, sincronizadas con la simulación.
- Sombras suaves bajo conveyor y pallets.

## [0.8.26] - 2026-12-25

### Añadido

- Zoom con pinza táctil en Layout 3D y Ayuda 3D.
- Doble toque/clic para centrar la vista.
- Capas de visualización en Ayuda 3D: conveyor, pallet, carga, sensores y cotas.

## [0.8.25] - 2026-12-25

### Añadido

- Cola de 1–3 pallets en pasadas consecutivas.
- Escenario de fallo **Muting 2 primero**.
- Film de embalaje, cinta y etiquetas en las cajas del paletizado.

## [0.8.24] - 2026-12-25

### Añadido

- Máquina de estados real de muting: `espera → Muting 1 → Muting 2 → MUTING ACTIVO → fin`.
- Fallos de secuencia: Muting 2 primero, liberación prematura, barrera sin secuencia y timeout de 10 s.
- Estado OSSD visible en emisor, receptor y panel.
- Tiempo de secuencia, paso actual y estado de la máquina.
- Controles de avance/retroceso, velocidad 0,5×/1×/2×, paso a paso y pallet corto.
- Vistas predefinidas Isométrica, Frontal, Lateral y Cenital; encuadre inicial ajustado.

## [0.8.23] - 2026-12-25

### Corregido

- Haces de muting cruzados con las fotocélulas en el mismo lateral y los espejos en el opuesto.

## [0.8.22] - 2026-12-25

### Corregido

- Secuencia de muting ajustada con fotocélulas escalonadas.

## [0.8.21] - 2026-12-25

### Corregido

- Espejos de muting situados a 50 mm antes de la barrera de seguridad.

## [0.8.20] - 2026-12-25

### Añadido

- Carga paletizada con cajas de cartón en lugar de bloque.

## [0.8.19] - 2026-12-25

### Añadido

- Animación de pallets con Iniciar/Pausar/Detener y baliza de muting.

## [0.8.18] - 2026-12-25

### Añadido

- Pallet EUR a escala real (1200 × 800 × 150 mm) y escena proporcional.

## [0.8.17] - 2026-12-25

### Corregido

- Espejo diagonal elevado justo por encima de la tangente de los rodillos.

## [0.8.16] - 2026-12-25

### Corregido

- Altura de las fotocélulas de muting limitada a 50–100 mm por encima del pallet.

## [0.8.15] - 2026-12-25

### Corregido

- Giro y zoom de los visores 3D alrededor del centro del plano, no de la esquina.

## [0.8.14] - 2026-12-25

### Corregido

- Referencia compartida de suelo/rodillos en el ejemplo de muting.

## [0.8.13] - 2026-12-25

### Cambiado

- Botón derecho para orbitar y clic izquierdo para seleccionar de forma predecible.

## [0.8.12] - 2026-12-25

### Añadido

- Barra de cámara con controles etiquetados en los visores 3D.

## [0.8.11] - 2026-12-25

### Corregido

- Pallet apoyado en el suelo y conveyor oculto cuando la referencia es el suelo.

## [0.8.10] - 2026-12-25

### Corregido

- Pallet de 150 mm dibujado a escala y ajustado al conveyor.

## [0.8.9] - 2026-12-25

### Cambiado

- Barrera modelada como pareja emisor-receptor fotoeléctrica.

## [0.8.8] - 2026-12-25

### Corregido

- Hueco válido de barrera limitado a 165–200 mm.

## [0.8.7] - 2026-12-25

### Corregido

- Fotocélula de espejo rebajada y ajuste de soporte de 300 mm visible.

## [0.8.6] - 2026-12-25

### Corregido

- Bloques de pallet proporcionados, etiquetas de contraste y cotas dinámicas.

## [0.8.5] - 2026-12-25

### Corregido

- Barreras laterales y muting con haces cruzados y espejos.

## [0.8.4] - 2026-12-25

### Cambiado

- Controles de simulador ocultos salvo en el proyecto Demo.

## [0.8.3] - 2026-12-25

### Corregido

- Referencia PLC, seguridad, bus y estado visibles en móvil.

## [0.8.2] - 2026-12-25

### Añadido

- Miniaturas de evidencia fotográfica y visor ampliado.

## [0.8.1] - 2026-12-25

### Cambiado

- Salidas DO mostradas como lista compacta por defecto, con selector de tarjetas.

## [0.8.0] - 2026-12-24

### Añadido

- Análisis de backups ASimon y exportaciones de tags TIA.

## [0.7.0] - 2026-12-24

### Añadido

- Ayuda 3D interactiva de barreras, muting y fotocélulas con espejo.

## [0.6.0] - 2026-12-24

### Añadido

- Layout 3D interactivo del proyecto extraído de las hojas de esquema.

## [0.5.16 y anteriores] - hasta 2026-12-24

### Añadido

- Historial anterior: navegador OPC UA, presencia multitécnico, panel de robots, importador de backups, topología LLDP/SNMP, informes PEM, ES/EN, QR móvil, visor PLC.DB, comprobador de coherencia RESUMEN/esquema, designaciones eléctricas editables y vista móvil simplificada.

> Para el detalle completo de versiones anteriores a 0.8.0, consulta las
> [releases históricas](https://github.com/urtziDV/SignalCopilot/releases).

[No publicado]: https://github.com/urtziDV/SignalCopilot/compare/v0.8.60...HEAD
[0.8.60]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.60
[0.8.59]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.59
[0.8.58]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.58
[0.8.57]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.57
[0.8.56]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.56
[0.8.55]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.55
[0.8.54]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.54
[0.8.53]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.53
[0.8.52]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.52
[0.8.51]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.51
[0.8.50]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.50
[0.8.49]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.49
[0.8.48]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.48
[0.8.47]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.47
[0.8.46]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.46
[0.8.45]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.45
[0.8.44]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.44
[0.8.43]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.43
[0.8.42]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.42
[0.8.41]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.41
[0.8.40]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.40
[0.8.39]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.39
[0.8.38]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.38
[0.8.37]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.37
[0.8.36]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.36
[0.8.35]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.35
[0.8.34]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.34
[0.8.33]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.33
[0.8.32]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.32
[0.8.31]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.31
[0.8.30]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.30
[0.8.29]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.29
[0.8.28]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.28
[0.8.27]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.27
[0.8.26]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.26
[0.8.25]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.25
[0.8.24]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.24
[0.8.23]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.23
[0.8.22]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.22
[0.8.21]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.21
[0.8.20]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.20
[0.8.19]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.19
[0.8.18]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.18
[0.8.17]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.17
[0.8.16]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.16
[0.8.15]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.15
[0.8.14]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.14
[0.8.13]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.13
[0.8.12]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.12
[0.8.11]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.11
[0.8.10]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.10
[0.8.9]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.9
[0.8.8]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.8
[0.8.7]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.7
[0.8.6]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.6
[0.8.5]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.5
[0.8.4]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.4
[0.8.3]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.3
[0.8.2]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.2
[0.8.1]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.1
[0.8.0]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.8.0
[0.7.0]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.7.0
[0.6.0]: https://github.com/urtziDV/SignalCopilot/releases/tag/v0.6.0
