"""Curated drive fault library with source metadata.

Codes and remedies are based on the manufacturer manuals listed on each entry.
Field symptoms are explicitly marked with ``source_kind="field"`` and are not
presented as manufacturer fault codes.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

REVIEWED_AT = "2026-12-25"

G120C_LIST = {
    "title": "SINAMICS G120C List Manual (LH13, 04/2014)",
    "url": "https://cache.industry.siemens.com/dl/files/780/99683780/att_863316/v1/G120C_List_Manual_LH13_0414_chs.pdf",
    "version": "LH13 04/2014",
    "section": "Lista de fallos y alarmas",
    "kind": "manual",
}
G120_CU250S2 = {
    "title": "SINAMICS G120 CU250S-2 Operating Instructions (10/2020)",
    "url": "https://cache.industry.siemens.com/dl/files/994/109782994/att_1036713/v1/G120_CU250S2_op_instr_1020_zh-CHS.pdf",
    "version": "10/2020",
    "section": "Lista de fallos y alarmas",
    "kind": "manual",
}
G120D_CU250D2 = {
    "title": "SINAMICS G120D CU250D-2 Operating Instructions (10/2020)",
    "url": "https://support.industry.siemens.com/cs/attachments/109782869/G120D_CU250D2_op_instr_1020_zh-CHS.pdf",
    "version": "10/2020",
    "section": "Lista de fallos y alarmas",
    "kind": "manual",
}
S200 = {
    "title": "SINAMICS S200 PROFINET with SIMOTICS S-1FL2 Operating Instructions (05/2024)",
    "url": "https://cache.industry.siemens.com/dl/files/878/109971878/att_1286901/v1/S200_PN_1FL2_op_instr_0524_it-IT.pdf",
    "version": "05/2024",
    "section": "Lista de fallos y alarmas",
    "kind": "manual",
}
S210 = {
    "title": "SINAMICS S210 with SIMOTICS S-1FK2/S-1FT2 Operating Instructions (04/2024)",
    "url": "https://support.industry.siemens.com/cs/attachments/109827474/S210_S-1FK2_S-1FT2_op_instr_0424_en-US.pdf",
    "version": "04/2024",
    "section": "List of faults and alarms",
    "kind": "manual",
}
OMRON_MX2 = {
    "title": "3G3MX2 Series Multi-function Compact Inverter User's Manual (I570-E1-02)",
    "url": "https://www.fa.omron.com.cn/data_pdf/closed/mnu/i570-e1-02_mx2_series.pdf",
    "version": "I570-E1-02",
    "section": "7-1 Error Display and Remedial Actions",
    "kind": "manual",
}
OMRON_1S = {
    "title": "1S Series AC Servo Drive with Built-in EtherCAT User's Manual",
    "url": "https://www.fa.omron.com.cn/data_pdf/mnu/i621-e1-08_r88m-1a___r88d-1san_-ect.pdf",
    "version": "I621-E1-08",
    "section": "12-3-1 Error List",
    "kind": "manual",
}
LENZE_I550 = {
    "title": "Lenze i550-C Frequency Inverter Operating Instructions (v3.0)",
    "url": "https://download.lenze.com/TD/BA__i550-C%200.25-132kW__v3-0__PT.pdf",
    "version": "v3.0",
    "section": "8.3 Códigos de erro",
    "kind": "manual",
}
LENZE_MOTEC = {
    "title": "Lenze 8200 motec Inverter Operating Instructions (v1.0)",
    "url": "https://download.lenze.com/TD/E82MV__8200motec%200.25-7.5kW__v1-0__DE.pdf",
    "version": "v1.0",
    "section": "3 Fehlersuche und Störungsbeseitigung",
    "kind": "manual",
}
FIELD_GUIDE = {
    "title": "Guía de campo SignalCopilot",
    "url": "",
    "version": "2026-12-25",
    "section": "Síntomas transversales",
    "kind": "field",
}


def _fault(
    *,
    code: str,
    vendor: str,
    families: Iterable[str],
    category: str,
    event_type: str,
    title: str,
    meaning: str,
    causes: Iterable[str],
    checks: Iterable[str],
    resolution: Iterable[str],
    safety: Iterable[str],
    source: dict[str, str],
    symptoms: Iterable[str] = (),
) -> dict[str, Any]:
    family_list = list(families)
    cause_list = list(causes)
    resolution_list = list(resolution)
    slug = re.sub(r"[^a-z0-9]+", "-", f"{vendor}-{code.lower()}").strip("-")
    categories = [category]
    if category == "vfd" and any(f in {"S200", "S210"} for f in family_list):
        categories.append("servo")
    if category == "servo" and any(f in {"G120C", "G120", "MX2", "i550"} for f in family_list):
        categories.append("vfd")
    return {
        "id": slug,
        "vendor": vendor,
        "family": family_list[0],
        "families": family_list,
        "category": category,
        "categories": categories,
        "event_type": event_type,
        "code": code,
        "title": title,
        "meaning": meaning,
        "causes": cause_list,
        "checks": list(checks),
        "resolution": resolution_list,
        "safety": list(safety),
        "symptoms": list(symptoms),
        # Compatible with the original API shape.
        "cause": " ".join(cause_list[:2]),
        "action": " ".join(resolution_list[:2]),
        "source_title": source["title"],
        "source_url": source["url"],
        "source_version": source["version"],
        "source_section": source["section"],
        "source_kind": source["kind"],
        "reviewed_at": REVIEWED_AT,
    }


FAULT_DB: list[dict[str, Any]] = [
    # ------------------------------------------------------------------ Siemens
    _fault(
        code="F07011",
        vendor="siemens",
        families=["G120C", "G120", "S200", "S210"],
        category="vfd",
        event_type="fault",
        title="Sobretemperatura del motor",
        meaning="La temperatura del motor ha superado el límite admisible.",
        causes=[
            "Sobrecarga mecánica o ciclo de trabajo demasiado intenso.",
            "Temperatura ambiente elevada o ventilación obstruida.",
            "Sensor de temperatura (PTC/KTY) mal cableado o defectuoso.",
        ],
        checks=[
            "Comprueba la carga real y el ciclo de trabajo del motor.",
            "Mide la temperatura ambiente y limpia rejillas/ventilador.",
            "Revisa la conexión y continuidad del sensor térmico.",
        ],
        resolution=[
            "Reduce la carga o aumenta el tiempo de ciclo.",
            "Mejora la ventilación del motor y del armario.",
            "Corrige el cableado o sustituye el sensor térmico.",
        ],
        safety=[
            "Deja enfriar el motor antes de manipularlo.",
            "Aplica bloqueo LOTO y verifica ausencia de tensión antes de tocar cables.",
        ],
        source=G120C_LIST,
        symptoms=["motor caliente", "temperatura", "térmico", "sobrecarga"],
    ),
    _fault(
        code="F07801",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Sobrecorriente del motor",
        meaning="La corriente del motor ha superado el máximo permitido por el accionamiento.",
        causes=[
            "Motor atascado o carga mecánica excesiva.",
            "Rampa de aceleración demasiado corta.",
            "Cortocircuito o aislamiento deficiente en motor/cable.",
            "Datos de placa del motor incorrectos.",
        ],
        checks=[
            "Comprueba si el eje gira libremente y si hay obstrucciones.",
            "Revisa p0640 y la rampa de aceleración.",
            "Mide aislamiento U/V/W frente a PE y revisa el cable de motor.",
            "Verifica la placa del motor (p0304..p0311).",
        ],
        resolution=[
            "Desbloquea la carga y reduce la aceleración.",
            "Corrige el cableado o sustituye el motor si hay derivación.",
            "Ajusta los datos de placa y repite la identificación del motor.",
        ],
        safety=[
            "Corta la alimentación antes de medir aislamiento.",
            "No puentees protecciones ni limites de corriente.",
        ],
        source=G120C_LIST,
        symptoms=["sobrecorriente", "corriente alta", "motor bloqueado", "aceleración"],
    ),
    _fault(
        code="F07900",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Motor bloqueado",
        meaning="El accionamiento detecta que el motor no responde al movimiento esperado.",
        causes=[
            "Freno de retención cerrado o cableado del freno incorrecto.",
            "Carga mecánica bloqueada o atasco.",
            "Límites de par (r1538/r1539) demasiado bajos.",
            "Parámetros de bloqueo (p2175/p2177) mal ajustados.",
        ],
        checks=[
            "Comprueba con la mano (sin tensión) si el eje gira libremente.",
            "Verifica la apertura del freno y su alimentación 24 V.",
            "Revisa p2175/p2177 y los límites de par.",
            "Revisa acoplamiento, reductora y rodamientos.",
        ],
        resolution=[
            "Libera la carga y corrige el freno.",
            "Ajusta los límites de par y repite la identificación.",
            "Sustituye el elemento mecánico dañado si persiste.",
        ],
        safety=[
            "Asegura la carga antes de liberar el freno.",
            "Usa LOTO antes de desmontar el acoplamiento.",
        ],
        source=G120C_LIST,
        symptoms=["eje bloqueado", "freno", "atasco", "no gira"],
    ),
    _fault(
        code="F07901",
        vendor="siemens",
        families=["G120C", "G120", "S200"],
        category="vfd",
        event_type="fault",
        title="Velocidad excesiva del motor",
        meaning="La velocidad del motor ha superado el valor máximo configurado.",
        causes=[
            "Límite de velocidad p1082 demasiado bajo o mal ajustado.",
            "Carga negativa/lastre que acelera el eje.",
            "Ajuste inestable del regulador de velocidad o inercia incorrecta.",
            "Retroalimentación de encoder con pulsos incorrectos.",
        ],
        checks=[
            "Observa la velocidad real en Trace y compara con p1082.",
            "Revisa si el fallo aparece al soltar una carga o en bajada.",
            "Verifica los parámetros del regulador y la inercia (p1498).",
            "Comprueba el encoder y el apantallamiento.",
        ],
        resolution=[
            "Ajusta p1082 y el regulador de velocidad.",
            "Aumenta la inercia identificada o reduce la dinámica.",
            "Revisa el encoder si la velocidad medida es incorrecta.",
        ],
        safety=[
            "Asegura la carga suspendida antes de anular el freno.",
            "Mantén la parada de emergencia operativa durante las pruebas.",
        ],
        source=G120C_LIST,
        symptoms=["velocidad excesiva", "overspeed", "carga negativa", "bajada"],
    ),
    _fault(
        code="F30002",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Sobretensión en el bus DC",
        meaning="La tensión del bus DC ha superado el límite máximo.",
        causes=[
            "Deceleración demasiado rápida o carga con mucha inercia.",
            "Resistencia de frenado ausente, desconectada o dañada.",
            "Tensión de red elevada o perturbaciones de red.",
        ],
        checks=[
            "Revisa la rampa de deceleración y el tiempo de parada.",
            "Mide la resistencia de frenado y su conexión.",
            "Comprueba la tensión de red y p0210.",
            "Activa/verifica el regulador Vdc (p1240/p1280) y el chopper.",
        ],
        resolution=[
            "Aumenta el tiempo de deceleración.",
            "Conecta o sustituye la resistencia de frenado.",
            "Ajusta el regulador Vdc o la dinámica del perfil de carga.",
        ],
        safety=[
            "El bus DC mantiene tensión peligrosa tras cortar la red; espera la descarga.",
            "No sustituyas la resistencia de frenado con el equipo en marcha.",
        ],
        source=G120C_LIST,
        symptoms=["sobretensión", "bus DC", "deceleración", "frenado", "resistor"],
    ),
    _fault(
        code="F30003",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Subtensión en el bus DC",
        meaning="La tensión del bus DC ha caído por debajo del mínimo operativo.",
        causes=[
            "Falta una fase de alimentación o fusible abierto.",
            "Contactor principal abierto o caída de red durante el arranque.",
            "Tensión de red demasiado baja.",
        ],
        checks=[
            "Mide L1-L2-L3 en bornas de entrada y en el punto de acometida.",
            "Revisa fusibles, contactor y borneras.",
            "Comprueba p0210 con la tensión real de red.",
        ],
        resolution=[
            "Restablece la fase/fusible y el contactor.",
            "Ajusta p0210 a la tensión real.",
            "Revisa la secuencia de arranque para que la red esté estable.",
        ],
        safety=[
            "Verifica ausencia de tensión en todas las fases, no solo en una.",
            "No sustituyas fusibles con valores superiores al indicado.",
        ],
        source=G120C_LIST,
        symptoms=["subtensión", "bus DC", "falta de fase", "caída de red", "no arranca"],
    ),
    _fault(
        code="F30005",
        vendor="siemens",
        families=["G120C", "G120", "S200"],
        category="vfd",
        event_type="fault",
        title="Sobrecarga I2t de la etapa de potencia",
        meaning="La etapa de potencia se ha sobrecargado según el modelo térmico I²t.",
        causes=[
            "Corriente continua o pico por encima de la nominal durante demasiado tiempo.",
            "Ciclo de carga no admitido por el equipo.",
            "Límite de corriente o rampas demasiado exigentes.",
        ],
        checks=[
            "Compara corriente de motor y de etapa de potencia con las nominales.",
            "Revisa el ciclo de carga y la refrigeración.",
            "Comprueba p0640 y el tiempo integral en V/f (p1341) si aplica.",
        ],
        resolution=[
            "Reduce la carga continua o aumenta el tiempo de pausa.",
            "Ajusta el límite de corriente y las rampas.",
            "Si el ciclo es correcto, valora una etapa de potencia mayor.",
        ],
        safety=[
            "Espera a que el disipador se enfríe antes de manipularlo.",
            "Verifica la ventilación del armario antes de volver a arrancar.",
        ],
        source=G120C_LIST,
        symptoms=["sobrecarga", "I2t", "etapa de potencia", "calor", "ciclo de carga"],
    ),
    _fault(
        code="F30021",
        vendor="siemens",
        families=["G120C", "G120", "S210"],
        category="vfd",
        event_type="fault",
        title="Fallo de tierra",
        meaning="El accionamiento detecta una derivación a tierra o un cortocircuito entre fases.",
        causes=[
            "Cable de motor dañado o mal conectado.",
            "Aislamiento del motor defectuoso.",
            "Resistencia de frenado en cortocircuito.",
            "Fallo interno de la etapa de potencia.",
        ],
        checks=[
            "Desconecta el motor y mide aislamiento U/V/W frente a PE.",
            "Revisa el cable de motor y la caja de bornas.",
            "Comprueba la resistencia de frenado y su cableado.",
            "Mide entre fases y entre fase y tierra con el equipo aislado.",
        ],
        resolution=[
            "Repara o sustituye el cable dañado.",
            "Sustituye el motor si el aislamiento es insuficiente.",
            "Corrige la resistencia de frenado o la etapa de potencia.",
        ],
        safety=[
            "Descarga el bus DC antes de medir.",
            "No pongas en marcha con el cable de motor desconectado sin seguir el procedimiento de prueba.",
        ],
        source=G120C_LIST,
        symptoms=["derivación", "tierra", "cortocircuito", "aislamiento", "fase"],
    ),
    _fault(
        code="F01600",
        vendor="siemens",
        families=["G120C", "G120", "S200", "S210"],
        category="vfd",
        event_type="fault",
        title="STOP A / STO activado",
        meaning="La función de seguridad STO (Safe Torque Off) ha sido activada.",
        causes=[
            "Apertura de un canal STO o discrepancia entre canales.",
            "Secuencia de rearme incompleta.",
            "Cableado, relé de seguridad o alimentación 24 V inestable.",
        ],
        checks=[
            "Revisa los dos canales STO y su alimentación 24 V.",
            "Comprueba el relé de seguridad y la secuencia de rearme.",
            "Verifica que STO se seleccione y se deseleccione según el procedimiento.",
        ],
        resolution=[
            "Restablece el circuito de seguridad y rearma STO.",
            "Corrige cableado o contactos del relé de seguridad.",
            "Sigue la secuencia de rearme indicada por el fabricante.",
        ],
        safety=[
            "No puentees canales STO para hacer pruebas productivas.",
            "Antes de rearmar, asegúrate de que la zona es segura.",
        ],
        source=G120_CU250S2,
        symptoms=["STO", "parada segura", "seguridad", "STOP A"],
    ),
    _fault(
        code="F01625",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Error de signo de vida en datos de seguridad",
        meaning="Error en la transmisión de datos de seguridad o en el signo de vida entre componentes.",
        causes=[
            "Cableado de seguridad con EMC deficiente o longitudes excesivas.",
            "Masa/malla mal conectada o interferencias de potencia.",
            "Alimentación 24 V inestable o componente de seguridad defectuoso.",
        ],
        checks=[
            "Revisa el diseño EMC y el tendido de cables de seguridad.",
            "Comprueba la puesta a tierra y la malla del cableado.",
            "Mide 24 V y revisa las salidas digitales de seguridad.",
        ],
        resolution=[
            "Corrige el apantallamiento y separa potencia/señal.",
            "Estabiliza la alimentación de 24 V.",
            "Sustituye el componente de seguridad si el fallo persiste.",
        ],
        safety=[
            "Trabaja con el equipo bloqueado y con la zona despejada.",
            "No modifiques el cableado de seguridad sin validar la función después.",
        ],
        source=G120_CU250S2,
        symptoms=["seguridad", "life sign", "datos de seguridad", "EMC"],
    ),
    _fault(
        code="F31100",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Error de distancia de marca cero",
        meaning="La distancia entre marcas cero medida no coincide con la configurada.",
        causes=[
            "Encoder con marcas cero irregulares o suciedad.",
            "Número de pulsos/relación de encoder mal configurado.",
            "Cableado o apantallamiento de encoder deficiente.",
            "Velocidad demasiado alta para la evaluación de la marca cero.",
        ],
        checks=[
            "Revisa la configuración del encoder y los pulsos por vuelta.",
            "Comprueba la señal A/B/zero del encoder con osciloscopio.",
            "Verifica el cable apantallado y la puesta a tierra.",
            "Prueba a baja velocidad.",
        ],
        resolution=[
            "Limpia o sustituye el encoder.",
            "Corrige los parámetros del encoder y repite el ajuste.",
            "Mejora el apantallamiento y la tierra.",
        ],
        safety=[
            "No ajustes el encoder con el motor girando por inercia.",
            "Asegura el eje antes de abrir la carcasa del encoder.",
        ],
        source=G120D_CU250D2,
        symptoms=["encoder", "marca cero", "pulsos", "posición"],
    ),
    _fault(
        code="F07806",
        vendor="siemens",
        families=["G120C", "G120"],
        category="vfd",
        event_type="fault",
        title="Límite de potencia regenerativa superado",
        meaning="La potencia regenerada hacia la red o el bus DC ha superado el límite.",
        causes=[
            "Deceleración demasiado rápida con gran inercia.",
            "Resistencia de frenado insuficiente o ausente.",
            "Perfil de carga con retorno de energía habitual.",
        ],
        checks=[
            "Aumenta la rampa de deceleración y observa el bus DC.",
            "Revisa la resistencia de frenado y su configuración.",
            "Valora el ciclo de energía regenerada.",
        ],
        resolution=[
            "Alarga la deceleración.",
            "Instala o ajusta una resistencia de frenado adecuada.",
            "Usa un chopper/regenerador si el ciclo lo exige.",
        ],
        safety=[
            "La resistencia de frenado puede alcanzar temperaturas altas.",
            "Respeta la distancia de montaje y ventilación indicada.",
        ],
        source=G120D_CU250D2,
        symptoms=["regeneración", "potencia regenerativa", "frenado", "inercia"],
    ),
    _fault(
        code="F07452",
        vendor="siemens",
        families=["S200", "S210"],
        category="servo",
        event_type="fault",
        title="Error de seguimiento",
        meaning="El error de seguimiento de posición ha superado el límite permitido.",
        causes=[
            "Carga o fricción excesiva; el eje no sigue la consigna.",
            "Aceleración/ganancia demasiado agresiva o inercia desacoplada.",
            "Par insuficiente, freno cerrado o tope mecánico.",
        ],
        checks=[
            "Comprueba que el eje no tiene obstrucciones ni topes.",
            "Revisa el par y el error de seguimiento en Trace.",
            "Verifica inercia, reductora y ajuste del regulador.",
        ],
        resolution=[
            "Reduce la dinámica o ajusta el regulador.",
            "Corrige la mecánica o el freno.",
            "Si persiste, valora una relación de transmisión o motor mayor.",
        ],
        safety=[
            "Asegura el eje antes de retirar el freno.",
            "Mantén activas las paradas de seguridad durante las pruebas.",
        ],
        source=S210,
        symptoms=["error de seguimiento", "following error", "posición", "tope"],
    ),
    _fault(
        code="F01002",
        vendor="siemens",
        families=["S210"],
        category="servo",
        event_type="fault",
        title="Error interno de software",
        meaning="El firmware del accionamiento ha detectado un error interno.",
        causes=[
            "Error de firmware o fallo durante la actualización.",
            "Parámetros corruptos o tarjeta de memoria defectuosa.",
            "Fallo interno de hardware.",
        ],
        checks=[
            "Anota el código y el valor de fallo, y guarda el diagnóstico.",
            "Reinicia el equipo y comprueba si el fallo se repite.",
            "Revisa la versión de firmware y la integridad de los datos guardados.",
        ],
        resolution=[
            "Actualiza/restaura el firmware siguiendo el procedimiento del fabricante.",
            "Restaura parámetros desde una copia válida.",
            "Solicita servicio técnico si el fallo se repite.",
        ],
        safety=[
            "No sigas operando si el fallo se repite en cada arranque.",
            "Haz copia de parámetros antes de un reinicio de fábrica.",
        ],
        source=S210,
        symptoms=["error interno", "software", "firmware", "arranque"],
    ),
    # -------------------------------------------------------------------- Omron MX2
    _fault(
        code="E01",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Sobrecorriente a velocidad constante",
        meaning="La corriente de salida ha superado el nivel de protección durante velocidad constante.",
        causes=[
            "Motor atascado o carga excesiva.",
            "Cortocircuito en cable/motor.",
            "Curva V/f o datos de motor inadecuados.",
        ],
        checks=[
            "Comprueba si el motor y la carga giran libremente.",
            "Revisa cableado U/V/W y aislamiento.",
            "Comprueba parámetros de motor y V/f.",
        ],
        resolution=[
            "Libera la carga y revisa la mecánica.",
            "Corrige el cableado o el motor.",
            "Ajusta los parámetros de motor y la curva V/f.",
        ],
        safety=[
            "Corta la alimentación antes de medir el circuito de motor.",
            "No rearmes sin encontrar la causa del sobreconsumo.",
        ],
        source=OMRON_MX2,
        symptoms=["sobrecorriente", "corriente alta", "motor bloqueado", "constante"],
    ),
    _fault(
        code="E02",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Sobrecorriente durante la deceleración",
        meaning="La corriente de salida ha superado el nivel de protección durante la deceleración.",
        causes=[
            "Deceleración demasiado rápida.",
            "Frenado regenerativo excesivo o carga de gran inercia.",
            "Resistencia de frenado mal dimensionada.",
        ],
        checks=[
            "Alarga el tiempo de deceleración (F003/A093).",
            "Revisa la resistencia de frenado y su temperatura.",
            "Comprueba la inercia de la carga.",
        ],
        resolution=[
            "Aumenta la rampa de deceleración.",
            "Ajusta o sustituye la resistencia de frenado.",
            "Reduce la inercia o usa una unidad mayor si es necesario.",
        ],
        safety=[
            "La resistencia de frenado puede estar muy caliente.",
            "No desactives la protección de sobretensión para evitar el fallo.",
        ],
        source=OMRON_MX2,
        symptoms=["sobrecorriente", "deceleración", "frenado", "inercia"],
    ),
    _fault(
        code="E03",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Sobrecorriente durante la aceleración",
        meaning="La corriente de salida ha superado el nivel de protección durante la aceleración.",
        causes=[
            "Aceleración demasiado rápida.",
            "Carga atascada o par de arranque insuficiente.",
            "Datos de motor incorrectos o autotune pendiente.",
        ],
        checks=[
            "Alarga la rampa de aceleración (F002/A092).",
            "Comprueba la carga y el par de arranque.",
            "Revisa los datos de motor y ejecuta el autotune.",
        ],
        resolution=[
            "Aumenta el tiempo de aceleración.",
            "Libera la carga o reduce el par resistente.",
            "Ajusta los datos de motor y repite el autotune.",
        ],
        safety=[
            "Asegura la carga antes de probar el arranque.",
            "No arranques repetidamente con el motor bloqueado.",
        ],
        source=OMRON_MX2,
        symptoms=["sobrecorriente", "aceleración", "arranque", "par"],
    ),
    _fault(
        code="E04",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Sobrecorriente (otras causas / frenado DC)",
        meaning="Sobrecorriente producida por causas distintas de la aceleración o deceleración.",
        causes=[
            "Frenado por inyección de CC demasiado intenso.",
            "Fallo de salida o carga con comportamiento anómalo.",
            "Parámetros de control incompatibles con el motor.",
        ],
        checks=[
            "Revisa la intensidad y duración del frenado DC.",
            "Comprueba el cableado de salida y la carga.",
            "Revisa los parámetros de control y motor.",
        ],
        resolution=[
            "Reduce el frenado DC.",
            "Corrige la anomalía mecánica/eléctrica.",
            "Ajusta los parámetros de motor/control.",
        ],
        safety=[
            "El frenado DC puede mantener el eje bajo par; asegura la carga.",
            "Corta la alimentación antes de inspeccionar el motor.",
        ],
        source=OMRON_MX2,
        symptoms=["sobrecorriente", "frenado DC", "motor", "otras causas"],
    ),
    _fault(
        code="E06",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Sobrecarga del motor",
        meaning="La protección térmica electrónica del motor ha detectado una sobrecarga.",
        causes=[
            "Carga excesiva o ciclo de trabajo demasiado intenso.",
            "Nivel de protección térmica mal ajustado.",
            "Ventilación del motor reducida o ambiente caliente.",
        ],
        checks=[
            "Comprueba la carga y el ciclo de trabajo.",
            "Revisa el nivel térmico configurado.",
            "Verifica ventilación y temperatura ambiente.",
        ],
        resolution=[
            "Reduce la carga y aumenta las pausas.",
            "Ajusta la protección térmica al motor real.",
            "Mejora la refrigeración.",
        ],
        safety=[
            "Deja enfriar el motor antes de manipularlo.",
            "No anules la protección térmica sin justificación.",
        ],
        source=OMRON_MX2,
        symptoms=["sobrecarga", "térmico", "motor caliente", "ciclo"],
    ),
    _fault(
        code="E07",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Sobretensión en el bus DC",
        meaning="La tensión del bus DC ha superado el umbral de protección.",
        causes=[
            "Deceleración con inercia alta sin resistencia de frenado.",
            "Tensión de entrada elevada.",
            "Resistencia de frenado desconectada o dañada.",
        ],
        checks=[
            "Alarga la rampa de deceleración (F003/A093).",
            "Revisa la tensión de entrada y la resistencia de frenado.",
            "Observa el comportamiento en paradas repetidas.",
        ],
        resolution=[
            "Aumenta el tiempo de deceleración.",
            "Instala o repara la resistencia de frenado.",
            "Ajusta la protección de sobretensión si el fabricante lo permite.",
        ],
        safety=[
            "Comprueba la temperatura de la resistencia antes de tocarla.",
            "Espera la descarga del bus DC antes de medir.",
        ],
        source=OMRON_MX2,
        symptoms=["sobretensión", "bus DC", "deceleración", "frenado"],
    ),
    _fault(
        code="E08",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Error de EEPROM",
        meaning="El inversor detecta un error en su memoria EEPROM interna.",
        causes=[
            "Ruido eléctrico intenso en el armario.",
            "Temperatura elevada o refrigeración insuficiente.",
            "Fallo de la propia memoria o de la electrónica de control.",
        ],
        checks=[
            "Busca fuentes de ruido (contactores, variadores, cables de potencia).",
            "Revisa limpieza y ventilación del inversor.",
            "Prueba con una inicialización de parámetros si el fabricante lo indica.",
        ],
        resolution=[
            "Instala filtros y mejora el apantallamiento.",
            "Limpia el disipador y la ventilación.",
            "Sustituye el inversor si el error se repite.",
        ],
        safety=[
            "Corta la alimentación antes de limpiar el interior.",
            "No hacer reset repetido sin corregir la causa.",
        ],
        source=OMRON_MX2,
        symptoms=["EEPROM", "memoria", "ruido", "temperatura"],
    ),
    _fault(
        code="E10",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Error del detector de corriente",
        meaning="El detector de corriente interno ha informado de un fallo.",
        causes=[
            "Fallo interno del inversor.",
            "Temperatura o ruido extremo.",
            "Daño en la etapa de potencia.",
        ],
        checks=[
            "Reinicia el inversor y comprueba si el error se repite.",
            "Revisa la alimentación y las condiciones ambientales.",
            "Comprueba el cableado de salida por si hay cortocircuito.",
        ],
        resolution=[
            "Si se repite, reparar o sustituir el inversor.",
            "Corregir la causa ambiental o el cortocircuito aguas abajo.",
        ],
        safety=[
            "No abrir el inversor sin desconectar y esperar la descarga.",
            "Usa personal cualificado para intervenir la etapa de potencia.",
        ],
        source=OMRON_MX2,
        symptoms=["detector de corriente", "interno", "hardware", "salida"],
    ),
    _fault(
        code="E37",
        vendor="omron",
        families=["MX2"],
        category="vfd",
        event_type="fault",
        title="Parada de emergencia",
        meaning="Se ha activado la entrada de parada de emergencia o el circuito de seguridad.",
        causes=[
            "Entrada de emergencia (GS1/GS2) abierta.",
            "Seta, puerta o relé de seguridad abierto.",
            "Cableado o secuencia de seguridad incorrecta.",
        ],
        checks=[
            "Revisa setas, puertas y el relé de seguridad.",
            "Comprueba la alimentación y el cableado de GS1/GS2.",
            "Verifica el estado de la orden de habilitación del PLC.",
        ],
        resolution=[
            "Cierra la cadena de seguridad y rearma de forma controlada.",
            "Corrige el cableado y la secuencia de seguridad.",
            "Valida la función de parada tras la reparación.",
        ],
        safety=[
            "No puentees la cadena de emergencia para arrancar.",
            "Confirma que la zona está despejada antes de rearmar.",
        ],
        source=OMRON_MX2,
        symptoms=["emergencia", "STO", "seguridad", "GS1", "GS2"],
    ),
    # ------------------------------------------------------------- Omron 1S / G5
    _fault(
        code="Err 14.0",
        vendor="omron",
        families=["1S"],
        category="servo",
        event_type="fault",
        title="Sobrecorriente",
        meaning="La corriente del motor ha superado el nivel de protección del servo.",
        causes=[
            "Cortocircuito o derivación en U/V/W.",
            "Fases mal conectadas o cable de motor dañado.",
            "Fallo de la etapa de potencia.",
        ],
        checks=[
            "Desconecta el motor y mide aislamiento y continuidad entre fases.",
            "Revisa conector y cable U/V/W.",
            "Prueba el servo sin motor si el fabricante lo permite.",
        ],
        resolution=[
            "Corrige el cableado o sustituye el motor.",
            "Sustituye el servo si persiste el fallo interno.",
        ],
        safety=[
            "Corta la alimentación antes de medir.",
            "No reinicies repetidamente con la salida en cortocircuito.",
        ],
        source=OMRON_1S,
        symptoms=["sobrecorriente", "servo", "cortocircuito", "motor"],
    ),
    _fault(
        code="Err 15.0",
        vendor="omron",
        families=["1S"],
        category="servo",
        event_type="fault",
        title="Sobretemperatura del servo",
        meaning="La temperatura del disipador del servo ha superado el límite.",
        causes=[
            "Ventilación bloqueada o entorno caliente.",
            "Carga continua elevada.",
            "Fallo del ventilador o del termostato interno.",
        ],
        checks=[
            "Limpia el disipador y verifica la ventilación.",
            "Mide la temperatura ambiente del armario.",
            "Revisa el ciclo de trabajo y la carga.",
        ],
        resolution=[
            "Mejora la refrigeración y limpia el equipo.",
            "Reduce la carga o el ciclo de trabajo.",
            "Sustituye el servo si el sensor/ventilador está dañado.",
        ],
        safety=[
            "Deja enfriar antes de manipular el disipador.",
            "No cubras las rejillas del servo.",
        ],
        source=OMRON_1S,
        symptoms=["servo caliente", "disipador", "temperatura", "ventilación"],
    ),
    _fault(
        code="Err 15.1",
        vendor="omron",
        families=["1S"],
        category="servo",
        event_type="fault",
        title="Sobretemperatura del motor",
        meaning="La protección térmica del motor ha detectado una temperatura excesiva.",
        causes=[
            "Sobrecarga o ciclo de trabajo intenso.",
            "Sensor térmico mal cableado o defectuoso.",
            "Motor con refrigeración obstruida.",
        ],
        checks=[
            "Comprueba la carga y la temperatura real del motor.",
            "Revisa el sensor térmico y su cableado.",
            "Verifica la ventilación del motor.",
        ],
        resolution=[
            "Reduce la carga y mejora la refrigeración.",
            "Corrige el cableado del sensor.",
            "Sustituye el motor si está dañado.",
        ],
        safety=[
            "Deja enfriar el motor antes de tocarlo.",
            "No anules la protección térmica.",
        ],
        source=OMRON_1S,
        symptoms=["motor caliente", "térmico", "sobrecarga", "temperatura"],
    ),
    _fault(
        code="Err 16.0",
        vendor="omron",
        families=["1S", "G5"],
        category="servo",
        event_type="fault",
        title="Sobrecarga",
        meaning="La carga del servo o del motor ha superado el 100 % durante demasiado tiempo.",
        causes=[
            "Carga mecánica excesiva o freno que no abre.",
            "Ganancia/ajuste de inercia inadecuados.",
            "Motor infradimensionado para el ciclo.",
        ],
        checks=[
            "Comprueba si el eje gira libremente y si el freno libera.",
            "Revisa el porcentaje de par RMS y el pico en Trace.",
            "Verifica el ajuste de ganancia e inercia.",
        ],
        resolution=[
            "Reduce la carga o mejora el dimensionado del motor.",
            "Ajusta ganancias, inercia o autotune.",
            "Corrige el freno o la mecánica.",
        ],
        safety=[
            "Asegura el eje vertical antes de retirar el par.",
            "No aumentes el límite de par sin revisar la mecánica.",
        ],
        source=OMRON_1S,
        symptoms=["sobrecarga", "par", "freno", "motor", "16.0"],
    ),
    _fault(
        code="Err 21.0",
        vendor="omron",
        families=["1S"],
        category="servo",
        event_type="fault",
        title="Error de comunicación del encoder",
        meaning="El servo no puede comunicarse correctamente con el encoder.",
        causes=[
            "Cable CN2/encoder roto, flojo o mal apantallado.",
            "Longitud excesiva o ruido EMI de potencia.",
            "Encoder o conector dañado.",
        ],
        checks=[
            "Revisa el conector CN2 y la continuidad del cable.",
            "Comprueba el apantallamiento y la separación de potencia.",
            "Prueba con un cable/encoder conocido correcto.",
        ],
        resolution=[
            "Sustituye el cable o reasienta el conector.",
            "Mejora la tierra y el apantallamiento.",
            "Sustituye el encoder si está dañado.",
        ],
        safety=[
            "No desconectes el encoder con el eje en movimiento.",
            "Asegura el eje antes de acceder al motor.",
        ],
        source=OMRON_1S,
        symptoms=["encoder", "CN2", "comunicación", "posición"],
    ),
    _fault(
        code="Err 24.0",
        vendor="omron",
        families=["1S", "G5"],
        category="servo",
        event_type="fault",
        title="Desviación de posición excesiva",
        meaning="La desviación de posición ha superado el valor configurado.",
        causes=[
            "Tope mecánico, obstrucción o limitación de par.",
            "Ganancia insuficiente o dinámica demasiado alta.",
            "Consigna mal ajustada o escala incorrecta.",
        ],
        checks=[
            "Comprueba que el eje no golpea topes.",
            "Revisa el límite de par y el error de posición en Trace.",
            "Ajusta ganancias/autotune y la consigna.",
        ],
        resolution=[
            "Libera la mecánica y revisa topes.",
            "Ajusta el lazo de posición y reduce la dinámica.",
            "Corrige la escala o la consigna del PLC.",
        ],
        safety=[
            "Asegura el eje antes de liberar el freno.",
            "No aumentes el límite de error sin corregir la causa.",
        ],
        source=OMRON_1S,
        symptoms=["desviación", "posición", "tope", "sigue mal"],
    ),
    _fault(
        code="Err 87.0",
        vendor="omron",
        families=["1S", "G5"],
        category="servo",
        event_type="fault",
        title="Entrada de parada anormal",
        meaning="La entrada de parada inmediata ha sido activada o está mal cableada.",
        causes=[
            "Circuito de parada de emergencia abierto.",
            "Entrada ESTP mal cableada o sin alimentación.",
            "Ajuste de la función de parada no utilizado.",
        ],
        checks=[
            "Revisa el circuito de seta/relé de seguridad.",
            "Comprueba la entrada ESTP y su polaridad.",
            "Verifica el parámetro de función de parada (Pn400/3400 si aplica).",
        ],
        resolution=[
            "Restablece el circuito de seguridad y rearma.",
            "Corrige el cableado o la polaridad.",
            "Configura la entrada según el uso real y valida la parada.",
        ],
        safety=[
            "No puentees la entrada de parada para hacer pruebas.",
            "Valida la función de seguridad antes de volver a producción.",
        ],
        source=OMRON_1S,
        symptoms=["parada", "emergencia", "ESTP", "87"],
    ),
    _fault(
        code="CO.00",
        vendor="omron",
        families=["1S"],
        category="servo",
        event_type="fault",
        title="STO detectado",
        meaning="La entrada de par de seguridad (STO) está abierta o se ha detectado su apertura.",
        causes=[
            "Cable de STO desconectado o roto.",
            "Uno de los dos canales de seguridad abierto.",
            "Secuencia de habilitación del PLC/relé incorrecta.",
        ],
        checks=[
            "Revisa los dos canales de STO y su alimentación.",
            "Comprueba el cableado y el conector de seguridad.",
            "Verifica la secuencia de rearme.",
        ],
        resolution=[
            "Corrige el cableado y rearma la seguridad.",
            "Sustituye el cable si está dañado.",
            "Ajusta la secuencia de habilitación.",
        ],
        safety=[
            "Asegura la zona antes de rearmar STO.",
            "No puentees canales de seguridad.",
        ],
        source=OMRON_1S,
        symptoms=["STO", "seguridad", "par de seguridad", "CO.00"],
    ),
    # ------------------------------------------------------------------- Lenze
    _fault(
        code="0x2310",
        vendor="lenze",
        families=["i550"],
        category="vfd",
        event_type="fault",
        title="Sobrecorriente",
        meaning="La corriente de salida ha superado el nivel de protección.",
        causes=[
            "Cortocircuito en cableado o motor.",
            "Motor bloqueado o carga excesiva.",
            "Datos de placa incorrectos o rampa demasiado rápida.",
        ],
        checks=[
            "Revisa cableado U/V/W y aislamiento.",
            "Comprueba si el eje gira libremente.",
            "Verifica los datos de placa y repite la identificación.",
        ],
        resolution=[
            "Corrige el cableado y la carga.",
            "Ajusta los datos del motor y la rampa.",
            "Sustituye el motor si hay avería.",
        ],
        safety=[
            "Corta la alimentación antes de medir.",
            "No reinicies con la salida en cortocircuito.",
        ],
        source=LENZE_I550,
        symptoms=["sobrecorriente", "cortocircuito", "motor bloqueado"],
    ),
    _fault(
        code="0x3210",
        vendor="lenze",
        families=["i550"],
        category="vfd",
        event_type="fault",
        title="Sobretensión en el bus DC",
        meaning="La tensión del bus DC ha superado el límite.",
        causes=[
            "Deceleración demasiado rápida.",
            "Carga de alta inercia sin resistencia de frenado.",
            "Tensión de red elevada.",
        ],
        checks=[
            "Aumenta la rampa de deceleración.",
            "Revisa la resistencia de frenado y su conexión.",
            "Comprueba la tensión de red.",
        ],
        resolution=[
            "Aumenta el tiempo de deceleración.",
            "Instala o repara la resistencia de frenado.",
            "Ajusta la dinámica del perfil de carga.",
        ],
        safety=[
            "Espera la descarga del bus DC antes de medir.",
            "La resistencia de frenado puede estar muy caliente.",
        ],
        source=LENZE_I550,
        symptoms=["sobretensión", "bus DC", "deceleración", "frenado"],
    ),
    _fault(
        code="0x3220",
        vendor="lenze",
        families=["i550"],
        category="vfd",
        event_type="fault",
        title="Subtensión en el bus DC",
        meaning="La tensión del bus DC está por debajo del mínimo operativo.",
        causes=[
            "Falta de fase o tensión de red baja.",
            "Fusible o contactor de entrada abierto.",
            "Caída de red durante el arranque.",
        ],
        checks=[
            "Mide L1/L2/L3 y revisa fusibles y contactores.",
            "Comprueba la tensión de red configurada.",
            "Verifica la secuencia de arranque.",
        ],
        resolution=[
            "Restablece la alimentación y los fusibles.",
            "Ajusta la tensión de red configurada.",
            "Corrige la secuencia de arranque.",
        ],
        safety=[
            "Verifica ausencia de tensión en todas las fases.",
            "No sustituyas fusibles por valores mayores.",
        ],
        source=LENZE_I550,
        symptoms=["subtensión", "bus DC", "falta de fase", "red"],
    ),
    _fault(
        code="0x3221",
        vendor="lenze",
        families=["i550"],
        category="vfd",
        event_type="warning",
        title="Aviso de subtensión en el bus DC",
        meaning="Aviso de tensión baja en el bus DC sin disparo inmediato.",
        causes=[
            "Red inestable o caída breve de tensión.",
            "Sección/cableado de alimentación insuficiente.",
            "Arranque simultáneo de varias cargas.",
        ],
        checks=[
            "Registra la tensión de red durante el aviso.",
            "Revisa secciones y bornas de alimentación.",
            "Comprueba si coincide con el arranque de otras cargas.",
        ],
        resolution=[
            "Estabiliza la red o reduce la caída de tensión.",
            "Refuerza el cableado/alimentación.",
            "Escalona el arranque de cargas.",
        ],
        safety=[
            "Verifica la tensión antes de tocar bornas.",
            "No ignores avisos repetidos de subtensión.",
        ],
        source=LENZE_I550,
        symptoms=["aviso", "subtensión", "red", "bus DC"],
    ),
    _fault(
        code="0x7121",
        vendor="lenze",
        families=["i550"],
        category="vfd",
        event_type="fault",
        title="Motor bloqueado / sobrecarga térmica",
        meaning="El accionamiento detecta motor bloqueado o sobrecarga térmica del motor.",
        causes=[
            "Atasco mecánico o carga excesiva.",
            "Freno cerrado o cableado del freno incorrecto.",
            "Refrigeración del motor insuficiente.",
        ],
        checks=[
            "Comprueba si el eje gira libremente.",
            "Revisa el freno y su apertura.",
            "Comprueba la ventilación y la corriente nominal configurada.",
        ],
        resolution=[
            "Libera la carga y corrige el freno.",
            "Ajusta la corriente nominal y el ciclo.",
            "Sustituye el motor si está dañado.",
        ],
        safety=[
            "Asegura la carga antes de liberar el freno.",
            "Deja enfriar el motor antes de manipularlo.",
        ],
        source=LENZE_I550,
        symptoms=["motor bloqueado", "sobrecarga", "térmico", "freno"],
    ),
    # ------------------------------------------------------------- Lenze Motec
    _fault(
        code="OC1",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Cortocircuito / capacidad excesiva del cable de motor",
        meaning="El accionamiento detecta un cortocircuito o una corriente capacitiva excesiva en la salida.",
        causes=[
            "Cortocircuito en el cable de motor o en las borneras.",
            "Cable de motor excesivamente largo o de alta capacidad.",
            "Aislamiento del motor defectuoso.",
        ],
        checks=[
            "Desconecta el motor y comprueba continuidad entre fases.",
            "Mide aislamiento de cada fase frente a PE.",
            "Revisa longitud y tipo de cable de motor.",
        ],
        resolution=[
            "Corrige el cortocircuito o sustituye el cable.",
            "Usa un cable más corto o de menor capacidad.",
            "Sustituye el motor si el aislamiento es insuficiente.",
        ],
        safety=[
            "Corta la alimentación y espera la descarga del bus DC.",
            "No reinicies con el cable de motor desconectado sin seguir el procedimiento.",
        ],
        source=LENZE_MOTEC,
        symptoms=["cortocircuito", "capacidad", "cable motor", "OC1"],
    ),
    _fault(
        code="OC2",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Fallo de tierra",
        meaning="El accionamiento detecta una derivación a tierra en el motor o en el cable.",
        causes=[
            "Fase del motor con contacto a tierra.",
            "Cable de motor dañado o húmedo.",
            "Corriente capacitiva elevada.",
        ],
        checks=[
            "Mide aislamiento de U/V/W frente a PE.",
            "Revisa el cable, prensaestopas y caja de bornas.",
            "Comprueba la longitud y capacidad del cable.",
        ],
        resolution=[
            "Repara o sustituye el cable o el motor.",
            "Mejora la estanqueidad y el tendido.",
            "Usa un cable más corto o de menor capacidad.",
        ],
        safety=[
            "Verifica ausencia de tensión antes de medir.",
            "Descarga el bus DC antes de manipular la salida.",
        ],
        source=LENZE_MOTEC,
        symptoms=["tierra", "derivación", "aislamiento", "OC2"],
    ),
    _fault(
        code="OC3",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Sobrecarga del accionamiento durante aceleración o cortocircuito",
        meaning="El accionamiento se ha sobrecargado durante la aceleración o ha detectado un cortocircuito.",
        causes=[
            "Tiempo de aceleración C012 demasiado corto.",
            "Cortocircuito en la salida o carga atascada.",
            "Motor mal dimensionado o datos incorrectos.",
        ],
        checks=[
            "Aumenta el tiempo de aceleración C012.",
            "Revisa el cableado de salida y la carga mecánica.",
            "Comprueba los datos de motor.",
        ],
        resolution=[
            "Alarga la rampa de aceleración.",
            "Corrige la causa del cortocircuito o el atasco.",
            "Ajusta el dimensionado del accionamiento.",
        ],
        safety=[
            "Asegura la carga antes de probar el arranque.",
            "No repetir arranques con el motor bloqueado.",
        ],
        source=LENZE_MOTEC,
        symptoms=["aceleración", "sobrecarga", "cortocircuito", "OC3"],
    ),
    _fault(
        code="OC4",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Sobrecarga del accionamiento durante deceleración",
        meaning="El accionamiento se ha sobrecargado durante la deceleración.",
        causes=[
            "Tiempo de deceleración C013 demasiado corto.",
            "Resistencia de frenado insuficiente o chopper sin conectar.",
            "Carga con inercia elevada.",
        ],
        checks=[
            "Aumenta el tiempo de deceleración C013.",
            "Revisa la resistencia de frenado y el chopper.",
            "Comprueba la inercia de la carga.",
        ],
        resolution=[
            "Alarga la rampa de deceleración.",
            "Ajusta o instala la resistencia de frenado.",
            "Revisa el dimensionado del accionamiento.",
        ],
        safety=[
            "La resistencia de frenado puede estar muy caliente.",
            "Espera la descarga del bus DC antes de medir.",
        ],
        source=LENZE_MOTEC,
        symptoms=["deceleración", "frenado", "inercia", "OC4"],
    ),
    _fault(
        code="OC5",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Sobrecarga del accionamiento en servicio estacionario",
        meaning="El accionamiento se ha sobrecargado durante el servicio estacionario.",
        causes=[
            "Motor térmicamente sobrecargado por corriente permanente no admisible.",
            "Aceleraciones frecuentes o demasiado largas.",
            "Ajuste C0120 incorrecto.",
        ],
        checks=[
            "Revisa el dimensionado del accionamiento.",
            "Comprueba la corriente permanente y el ciclo de trabajo.",
            "Verifica el ajuste C0120.",
        ],
        resolution=[
            "Reduce la carga permanente.",
            "Revisa el dimensionado y el ciclo.",
            "Ajusta C0120 al motor real.",
        ],
        safety=[
            "Deja enfriar el motor y el accionamiento antes de manipular.",
            "No anules la protección térmica.",
        ],
        source=LENZE_MOTEC,
        symptoms=["estacionario", "sobrecarga", "corriente", "OC5"],
    ),
    _fault(
        code="OC6",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Sobrecarga térmica del motor",
        meaning="La protección térmica I²t del motor ha detectado una sobrecarga.",
        causes=[
            "Temperatura ambiente superior a +60 °C.",
            "Corriente permanente no admisible.",
            "Refrigeración insuficiente o motor mal dimensionado.",
        ],
        checks=[
            "Mide la temperatura ambiente del armario.",
            "Revisa la corriente y el ciclo del motor.",
            "Comprueba la ventilación y el ajuste C0120.",
        ],
        resolution=[
            "Deja enfriar y mejora la ventilación.",
            "Reduce la carga o el ciclo de trabajo.",
            "Ajusta C0120 y valora un motor mayor.",
        ],
        safety=[
            "Deja enfriar el motor antes de manipularlo.",
            "No cubras la ventilación del armario.",
        ],
        source=LENZE_MOTEC,
        symptoms=["motor caliente", "térmico", "Temperatura", "OC6"],
    ),
    _fault(
        code="LU",
        vendor="lenze",
        families=["Motec"],
        category="vfd",
        event_type="fault",
        title="Subtensión en el bus DC",
        meaning="La tensión del bus DC está por debajo del mínimo operativo.",
        causes=[
            "Red de alimentación caída o inestable.",
            "Fusible o contactor de entrada abierto.",
            "Caída de tensión durante el arranque.",
        ],
        checks=[
            "Mide L1/L2/L3 y revisa fusibles y contactores.",
            "Comprueba la sección y las bornas de alimentación.",
            "Valora si hay arranques simultáneos de otras cargas.",
        ],
        resolution=[
            "Restablece la alimentación y los fusibles.",
            "Refuerza el cableado o la sección.",
            "Escalona el arranque de cargas.",
        ],
        safety=[
            "Verifica ausencia de tensión en todas las fases.",
            "No sustituyas fusibles por valores mayores.",
        ],
        source=LENZE_MOTEC,
        symptoms=["subtensión", "bus DC", "red", "LU"],
    ),
    # ---------------------------------------------------------------- Symptoms
    _fault(
        code="SINTOMA_EJE_CAE",
        vendor="siemens",
        families=["S200", "S210"],
        category="servo",
        event_type="symptom",
        title="El eje vertical cae al retirar Enable",
        meaning="El eje vertical desciende unos milímetros al retirar la habilitación.",
        causes=[
            "El freno de retención cierra tarde o abre demasiado pronto.",
            "Secuencia de par/freno sin solape.",
            "Freno desgastado o con holgura.",
        ],
        checks=[
            "Mide el retardo entre retirada de par y cierre del freno.",
            "Revisa el tiempo de apertura/cierre del freno y su alimentación.",
            "Comprueba el desgaste y el entrehierro del freno.",
        ],
        resolution=[
            "Ajusta el retardo de cierre del freno para solapar par hasta que trabe.",
            "Revisa la secuencia de habilitación y el relé del freno.",
            "Sustituye el freno si está desgastado.",
        ],
        safety=[
            "Asegura la carga con un tope mecánico antes de probar.",
            "No ajustes el freno con el eje suspendido sin protección.",
        ],
        source=FIELD_GUIDE,
        symptoms=["eje cae", "vertical", "freno", "enable", "se descuelga"],
    ),
    _fault(
        code="SINTOMA_AUTOTUNE_VIB",
        vendor="siemens",
        families=["S210"],
        category="servo",
        event_type="symptom",
        title="Vibración o chillido durante/después del autotune",
        meaning="El eje vibra o emite un chillido durante o después del autotune.",
        causes=[
            "Relación de inercias > 10:1 o mecánica con holgura.",
            "Ganancia demasiado alta o filtros insuficientes.",
            "Acoplamiento mal alineado o reductora con juego.",
        ],
        checks=[
            "Revisa acoplamiento, holgura y alineación.",
            "Prueba en modo Conservador y reduce ganancia.",
            "Analiza la frecuencia de vibración en Trace.",
        ],
        resolution=[
            "Repite el autotune en modo Conservador.",
            "Ajusta filtro notch y ganancia.",
            "Corrige la mecánica o reduce la dinámica.",
        ],
        safety=[
            "Asegura la zona antes de repetir el autotune.",
            "No toques el eje durante la sintonización.",
        ],
        source=FIELD_GUIDE,
        symptoms=["vibración", "chillido", "autotune", "ganancia", "resonancia"],
    ),
    _fault(
        code="SINTOMA_GIRO_INV",
        vendor="omron",
        families=["1S", "G5"],
        category="servo",
        event_type="symptom",
        title="Sentido de giro invertido",
        meaning="El eje gira al contrario de la dirección positiva de la máquina.",
        causes=[
            "Polaridad del encoder o del eje invertida.",
            "Inversión de fases en motor de inducción.",
            "Consigna o escala negativa en el PLC.",
        ],
        checks=[
            "Compara el sentido comandado con el sentido real.",
            "Comprueba la polaridad del encoder.",
            "Revisa la configuración de dirección del PLC.",
        ],
        resolution=[
            "En un servo brushless, invierte la dirección por parámetro, no cambiando fases.",
            "Corrige la polaridad del encoder o la consigna.",
            "En un VFD comprueba la secuencia de fases y el parámetro de dirección.",
        ],
        safety=[
            "Asegura el eje antes de probar el sentido.",
            "Valida los límites de carrera antes de mover en producción.",
        ],
        source=FIELD_GUIDE,
        symptoms=["giro invertido", "sentido", "encoder", "fases"],
    ),
    _fault(
        code="SINTOMA_FRENO_NO_ABRE",
        vendor="lenze",
        families=["i550"],
        category="vfd",
        event_type="symptom",
        title="El motor no gira / el freno no se abre",
        meaning="El motor no gira y no se oye el freno abrir.",
        causes=[
            "Freno sin alimentación 24 V o rectificador defectuoso.",
            "Secuencia de habilitación no llega al freno.",
            "Bobina del freno abierta o cable cortado.",
        ],
        checks=[
            "Mide 24 V en la bobina del freno al habilitar.",
            "Comprueba el relé/contacto de freno y su cableado.",
            "Mide continuidad de la bobina y del rectificador.",
        ],
        resolution=[
            "Restablece la alimentación y corrige el cableado.",
            "Sustituye el rectificador o la bobina del freno.",
            "Ajusta la secuencia de habilitación para que el freno abra antes de mover.",
        ],
        safety=[
            "Asegura la carga antes de retirar el freno.",
            "Verifica ausencia de tensión antes de medir la bobina.",
        ],
        source=FIELD_GUIDE,
        symptoms=["freno", "no abre", "no gira", "habilitación", "24V"],
    ),
]


def normalize_fault_code(value: str) -> set[str]:
    """Return normalized search variants for a code or user query."""
    raw = (value or "").strip().lower().replace(" ", "")
    if not raw:
        return set()
    raw = raw.replace("0x", "")
    raw = re.sub(r"^(?:err|error|alarm)", "", raw)
    raw = re.sub(r"^(?:f|e)(?=\d)", "", raw)
    variants = {raw}
    if raw:
        variants.add(re.sub(r"^0+(?=\d)", "", raw))
        variants.add(raw.replace(".", ""))
        variants.add(raw.split(".", 1)[0])
    return {variant for variant in variants if variant}


def _entry_search_blob(item: dict[str, Any]) -> str:
    fields: list[str] = [
        item.get("code", ""),
        item.get("title", ""),
        item.get("meaning", ""),
        item.get("vendor", ""),
        item.get("category", ""),
        item.get("event_type", ""),
        " ".join(item.get("families", [])),
        " ".join(item.get("symptoms", [])),
        " ".join(item.get("causes", [])),
        " ".join(item.get("checks", [])),
        " ".join(item.get("resolution", [])),
        " ".join(item.get("safety", [])),
    ]
    variants = normalize_fault_code(item.get("code", ""))
    return " ".join(fields + list(variants)).lower()


def fault_matches_query(item: dict[str, Any], query: str) -> bool:
    q = (query or "").strip().lower()
    if not q:
        return True
    if q in _entry_search_blob(item):
        return True
    return any(variant in _entry_search_blob(item) for variant in normalize_fault_code(query))


def search_drive_faults(
    query: str = "",
    vendor: str = "",
    category: str = "",
    family: str = "",
    event_type: str = "",
) -> list[dict[str, Any]]:
    ven = (vendor or "").strip().lower()
    cat = (category or "").strip().lower()
    fam = (family or "").strip().lower()
    evt = (event_type or "").strip().lower()
    results: list[dict[str, Any]] = []
    for item in FAULT_DB:
        if ven and item["vendor"] != ven:
            continue
        if cat and cat not in {c.lower() for c in item.get("categories", [item["category"]])}:
            continue
        if fam and fam not in {f.lower() for f in item.get("families", [])}:
            continue
        if evt and item.get("event_type") != evt:
            continue
        if not fault_matches_query(item, query):
            continue
        results.append(item)
    order = {"siemens": 0, "omron": 1, "lenze": 2}
    return sorted(results, key=lambda item: (order.get(item["vendor"], 9), item["vendor"], item["families"][0], item["code"]))


def get_drive_fault(fault_id: str) -> dict[str, Any] | None:
    for item in FAULT_DB:
        if item.get("id") == fault_id:
            return item
    return None
