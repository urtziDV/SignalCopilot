import math
from typing import Any


def evaluate_drive_sizing(
    motor_power_kw: float,
    rated_torque_nm: float,
    peak_torque_nm: float,
    rated_rpm: float,
    motor_inertia_kgcm2: float,
    load_inertia_kgcm2: float,
    gear_ratio: float = 1.0,
    load_torque_nm: float = 0.0,
    accel_time_sec: float = 0.3,
    vertical_axis: bool = False,
) -> dict[str, Any]:
    """Evaluate inertia matching, acceleration/peak torque, and regen brake guidance."""
    i = max(0.01, float(gear_ratio or 1.0))
    j_m = max(1e-6, float(motor_inertia_kgcm2 or 0.1))
    j_l = max(0.0, float(load_inertia_kgcm2 or 0.0))
    t_acc_s = max(0.02, float(accel_time_sec or 0.3))
    rpm = max(1.0, float(rated_rpm or 1500.0))
    t_rated = max(0.05, float(rated_torque_nm or 1.0))
    t_peak = max(t_rated, float(peak_torque_nm or t_rated * 2.5))
    t_load = max(0.0, float(load_torque_nm or 0.0))

    # Reflected load inertia (kg·cm²) and conversion to kg·m² for torque calculation
    j_ref_kgcm2 = j_l / (i * i)
    j_total_kgcm2 = j_m + j_ref_kgcm2
    inertia_ratio = j_ref_kgcm2 / j_m

    omega = (2.0 * math.pi * rpm) / 60.0  # rad/s
    alpha = omega / t_acc_s  # rad/s²
    j_total_kgm2 = j_total_kgcm2 * 1e-4

    efficiency = 0.9 if i > 1.0 else 1.0
    load_torque_motor = t_load / (i * efficiency)
    gravity_margin = load_torque_motor * 0.25 if vertical_axis else 0.0

    accel_torque_nm = j_total_kgm2 * alpha
    peak_req_nm = accel_torque_nm + load_torque_motor + gravity_margin
    continuous_req_nm = load_torque_motor + gravity_margin

    continuous_pct = (continuous_req_nm / t_rated) * 100.0
    peak_pct = (peak_req_nm / t_peak) * 100.0

    recs: list[str] = []

    if inertia_ratio <= 5.0:
        inertia_status = "OK"
    elif inertia_ratio <= 10.0:
        inertia_status = "WARNING"
        min_i = math.sqrt(j_l / (5.0 * j_m)) if j_l > 0 else i
        recs.append(
            f"Relación de inercias elevada ({inertia_ratio:.1f}:1). Considera subir la reductora a ≥ {min_i:.1f}:1 o reducir ganancia Kp en el autotune."
        )
    else:
        inertia_status = "CRITICAL"
        min_i = math.sqrt(j_l / (5.0 * j_m)) if j_l > 0 else i
        recs.append(
            f"Inercia desacoplada ({inertia_ratio:.1f}:1 > 10:1). Difícil estabilizar el autotune sin vibraciones. Sube reductora a ≥ {min_i:.1f}:1 o pasa a un motor de mayor inercia."
        )

    recommended_min_gear_ratio = round(math.sqrt(j_l / (5.0 * j_m)), 2) if j_l > 0 and inertia_ratio > 5.0 else round(i, 2)

    if peak_pct > 90.0 or continuous_pct > 85.0:
        torque_status = "CRITICAL"
        recs.append(
            f"Motor infradimensionado en par (pico {peak_pct:.0f}% / continuo {continuous_pct:.0f}%). Aumenta rampa de aceleración o sube talla de motor."
        )
    elif peak_pct > 70.0 or continuous_pct > 70.0:
        torque_status = "WARNING"
        recs.append(
            f"Margen de par ajustado (pico {peak_pct:.0f}% / continuo {continuous_pct:.0f}%). Verifica ciclo térmico RMS."
        )
    else:
        torque_status = "OK"

    regen_recommended = bool(vertical_axis or inertia_ratio > 5.0 or (motor_power_kw >= 2.2 and t_acc_s < 0.5))
    if vertical_axis:
        recs.append(
            "Eje vertical detectado: verifica freno de retención 24 VDC (secuencia liberación con retardo), contrapeso y resistencia de frenado regenerativo."
        )
    elif regen_recommended:
        recs.append(
            "Se recomienda resistencia de frenado externa para evitar fallos por sobretensión en bus DC durante deceleraciones rápidas."
        )

    if not recs:
        recs.append("Dimensionado equilibrado: relación de inercias y margen de par aptos para autotune rápido.")

    overall = (
        "CRITICAL"
        if "CRITICAL" in (inertia_status, torque_status)
        else "WARNING"
        if "WARNING" in (inertia_status, torque_status)
        else "OK"
    )

    return {
        "reflected_inertia_kgcm2": round(j_ref_kgcm2, 3),
        "total_inertia_kgcm2": round(j_total_kgcm2, 3),
        "inertia_ratio": round(inertia_ratio, 2),
        "inertia_status": inertia_status,
        "recommended_min_gear_ratio": recommended_min_gear_ratio,
        "accel_torque_nm": round(accel_torque_nm, 2),
        "continuous_required_torque_nm": round(continuous_req_nm, 2),
        "peak_required_torque_nm": round(peak_req_nm, 2),
        "continuous_torque_pct": round(continuous_pct, 1),
        "peak_torque_pct": round(peak_pct, 1),
        "torque_status": torque_status,
        "regen_brake_recommended": regen_recommended,
        "overall_status": overall,
        "recommendations": recs,
    }


PLAYBOOKS: dict[tuple[str, str], dict[str, Any]] = {
    ("servo", "siemens"): {
        "title": "Siemens SINAMICS S200 / S210 / S120 / V90 (Servo)",
        "category": "servo",
        "vendor": "siemens",
        "models": ["S200", "S210", "S120", "V90"],
        "wiring_steps": [
            {"id": "pwr", "label": "Alimentación red + tierra PE apantallada (continuidad < 1 Ω)"},
            {"id": "occ", "label": "Cable híbrido OCC / potencia + encoder (U/V/W sin cruces, malla 360° en bornas EMC)"},
            {"id": "brk", "label": "Freno de retención 24 VDC independiente con fuente adecuada (si eje vertical)"},
            {"id": "sto", "label": "Doble canal STO (SH/F-DI) verificado a 24 VDC con pulsos OSSD limpios"},
            {"id": "pn", "label": "PROFINET nombre de estación y dirección IP coinciden con TIA Portal"},
            {"id": "res", "label": "Resistencia de frenado externa conectada en DCP/R1-R2 si aplica"},
            {"id": "lim", "label": "Finales de carrera HW (+/-) y sensor de Home probados antes de mover"},
        ],
        "autotune_steps": [
            "Desacopla o asegura carrera mecánica libre en ambos sentidos (al menos ±1 vuelta de motor).",
            "Verifica sentido positivo real con Jog lento (5–10% RPM) antes de habilitar tecnología TO en TIA Portal.",
            "Comprueba la relación de inercias real (r0341 / One-Button Tuning): ideal < 5:1.",
            "En Startdrive / Webserver, ejecuta One-Button Tuning (OBT) en modo Conservador primero si hay holgura mecánica.",
            "Revisa los filtros Notch automáticos si aparece resonancia/silbido agudo en parado.",
            "Copia RAM a ROM (Copy RAM to ROM) y guarda backup del proyecto.",
        ],
        "key_params": [
            {"param": "Telegram 3 / 105 / 111", "desc": "Telegrama PROFINET estándar (TO Positioning / EPos)"},
            {"param": "p0341 / p0342", "desc": "Inercia motor y factor de inercia de carga"},
            {"param": "p5300 / OBT", "desc": "Selección y modo de One-Button Tuning (Conservador/Estándar/Dinámico)"},
            {"param": "p1215 / p1216 / p1217", "desc": "Configuración y tiempos de apertura/cierre freno motor"},
            {"param": "p0219", "desc": "Potencia de resistencia de frenado externa (si conectada)"},
            {"param": "p1082", "desc": "Velocidad máxima de giro permitida"},
        ],
    },
    ("servo", "omron"): {
        "title": "Omron 1S / G5 (Servo EtherCAT)",
        "category": "servo",
        "vendor": "omron",
        "models": ["1S", "G5"],
        "wiring_steps": [
            {"id": "pwr", "label": "Alimentación L1/L2/L3 + PE y barra de tierras 360° para malla motor/encoder"},
            {"id": "enc", "label": "Conector encoder CN2 firmemente bloqueado y separado de cables de potencia"},
            {"id": "brk", "label": "Freno 24 VDC con relé/salida dedicada (sin alimentar directo desde CN1)"},
            {"id": "sto", "label": "Conector CN8 STO puenteado o cableado doble canal desde relé/PLC de seguridad"},
            {"id": "ecat", "label": "EtherCAT IN/OUT en orden topológico y selector rotativo Node Address ajustado"},
            {"id": "abs", "label": "Batería encoder absoluto (si G5) instalada y sin alarma Err 40/41"},
            {"id": "ot", "label": "Entradas de fin de carrera POT/NOT verificadas en Sysmac antes de habilitar"},
        ],
        "autotune_steps": [
            "Comprueba en Sysmac Studio que la lectura de encoder coincide con el avance físico positivo.",
            "Lanza Easy Tuning / One-Parameter Tuning con rigidez inicial baja (Nivel 8–10 en cargas con reductora).",
            "Observa la relación de inercias estimada (3004h / Pn004) durante varios movimientos cortos.",
            "Si aparece vibración metálica, activa el filtro Notch FFT automático (3204h / 3205h) o baja rigidez 2 pasos.",
            "Valida error de seguimiento (Following Error) en el Trace de Sysmac antes de subir aceleraciones.",
            "Guarda parámetros en EEPROM del driver (Save to EEPROM) y reinicia si cambiaste modo de encoder.",
        ],
        "key_params": [
            {"param": "3004h (Inertia Ratio)", "desc": "Relación de inercias estimada/manual (ideal ≤ 500% = 5:1)"},
            {"param": "3100h / Rigidity Level", "desc": "Nivel de rigidez en Easy Tuning (bajar si hay chillido)"},
            {"param": "3204h / 3205h", "desc": "Frecuencia y profundidad de filtro Notch supresor de resonancia"},
            {"param": "3310h / 3311h", "desc": "Tiempos de espera de freno de retención"},
            {"param": "3504h (Drive Prohibition)", "desc": "Configuración de finales de carrera POT / NOT"},
        ],
    },
    ("vfd", "siemens"): {
        "title": "Siemens SINAMICS G120C / G120 (Variador)",
        "category": "vfd",
        "vendor": "siemens",
        "models": ["G120C", "G120"],
        "wiring_steps": [
            {"id": "pwr", "label": "Fases entrada L1/L2/L3 + protección magnetotérmica y filtro EMC si aplica"},
            {"id": "mot", "label": "Salida U/V/W al motor con cable apantallado y verificación triángulo/estrella en caja de bornas"},
            {"id": "sto", "label": "Doble canal STO (Terminales 16/17 y 28/34 o PROFIsafe) a 24 VDC verificado"},
            {"id": "ptc", "label": "Sonda térmica motor (PTC/KTY/bimetal) correctamente cableada y sin circuito abierto"},
            {"id": "brk", "label": "Resistencia de frenado en DCP/R2 (solo en aplicaciones con inercia o rampa corta)"},
            {"id": "pn", "label": "Telegram 1 (o 352) y nombre PROFINET configurados en Startdrive/TIA Portal"},
        ],
        "autotune_steps": [
            "Introduce exactamente la placa del motor: p0304 (V), p0305 (A), p0307 (kW), p0310 (Hz), p0311 (RPM), p0308 (cos φ).",
            "Asegura conexión correcta Δ/Y acorde a la tensión de red (ej. 400 V en Estrella para motor 230/400 V).",
            "Ajusta p1900 = 2 (identificación de datos de motor en parado) y pulsa ON/ENABLE en modo manual.",
            "Espera a que finalice sin mover la carga (el motor hará un leve zumbido de medida).",
            "Comprueba sentido de giro a baja frecuencia (10 Hz); si va invertido, invierte fase o parámetro p1820 = 1.",
            "Ajusta rampas p1120 (acel) / p1121 (decel) y ejecuta Copy RAM to ROM.",
        ],
        "key_params": [
            {"param": "p0304..p0311", "desc": "Datos exactos de placa de características del motor"},
            {"param": "p1300", "desc": "Modo de control (0=V/f, 20=Vectorial SLVC sin encoder)"},
            {"param": "p1900 = 2", "desc": "Auto-identificación estacionaria de motor (obligatoria tras cablear)"},
            {"param": "p1120 / p1121", "desc": "Rampas de aceleración y deceleración (s)"},
            {"param": "p0219 / p1240", "desc": "Potencia de frenado y regulador Vdc_max"},
            {"param": "p1820", "desc": "Inversión lógica de sentido de giro"},
        ],
    },
    ("vfd", "omron"): {
        "title": "Omron MX2 / RX2 / 3G3 (Variador)",
        "category": "vfd",
        "vendor": "omron",
        "models": ["MX2", "RX2", "3G3"],
        "wiring_steps": [
            {"id": "pwr", "label": "Alimentación L1/L2/L3 + PE y comprobación tensión de red"},
            {"id": "mot", "label": "Cableado U/V/W y configuración triángulo/estrella correcta en caja de bornas"},
            {"id": "sto", "label": "Puentes o señales de seguridad STO GS1/GS2 verificados (evita bloqueo E37)"},
            {"id": "cmd", "label": "Fuente de mando y referencia (A001/A002) acordes a bornas o bus de campo"},
            {"id": "brk", "label": "Resistencia de frenado en +/RB con protección térmica si hay paradas bruscas"},
        ],
        "autotune_steps": [
            "Configura datos de motor: H003 (kW), H004 (polos), b012 (A nominal), A082 (V motor).",
            "Selecciona modo de control A044 = 3 (Vectorial SLV) si necesitas par alto a baja velocidad.",
            "Ejecuta autotuning: H001 = 1 (estacionario, eje frenado) o H001 = 2 (rotativo, motor libre).",
            "Prueba en Jog a 10 Hz y confirma sentido de giro y consumo de corriente en vacío.",
            "Ajusta rampas F002 (acel) / F003 (decel) y modo parada b091.",
        ],
        "key_params": [
            {"param": "H003 / H004 / b012", "desc": "Potencia (kW), polos y corriente nominal del motor"},
            {"param": "H001", "desc": "Autotuning (0=off, 1=parado, 2=rotativo)"},
            {"param": "A044", "desc": "Modo control (0=V/f, 3=Sensorless Vector SLV)"},
            {"param": "F002 / F003", "desc": "Rampas aceleración y deceleración (s)"},
            {"param": "A001 / A002", "desc": "Origen referencia de frecuencia y marcha/paro"},
        ],
    },
    ("vfd", "lenze"): {
        "title": "Lenze i550 Cabinet / Motec (Variador)",
        "category": "vfd",
        "vendor": "lenze",
        "models": ["i550", "i500", "Motec"],
        "wiring_steps": [
            {"id": "pwr", "label": "Alimentación L1/L2/L3 + PE y fusibles según talla i550 / Motec"},
            {"id": "mot", "label": "Conexión U/V/W y verificación Δ/Y (especialmente 230/400 V en motorreductores Lenze)"},
            {"id": "sto", "label": "STO doble canal (SIA/SIB en i550 o conector dedicado en Motec) alimentado a 24 VDC"},
            {"id": "bus", "label": "PROFINET / EtherCAT IP y dirección de estación validados en EASY Starter"},
            {"id": "brk", "label": "Resistencia de frenado en Rb1/Rb2 si la aplicación regenera"},
        ],
        "autotune_steps": [
            "Introduce datos de placa en EASY Starter (grupo 0x2C01: tensión, frecuencia, corriente, RPM, cos φ).",
            "Activa modo SLVC (0x2C00 = 4) para transportadores con arranque en carga.",
            "Lanza la identificación automática del motor (0x2822 = 1) con carga desacoplada o en parado.",
            "Verifica corriente en vacío (0x2D88) y sentido de giro a baja consigna.",
            "Guarda parámetros en memoria permanente (0x2022:003 Save user data).",
        ],
        "key_params": [
            {"param": "0x2C01", "desc": "Datos nominales de placa del motor"},
            {"param": "0x2C00", "desc": "Modo de control motor (V/f vs SLVC)"},
            {"param": "0x2822", "desc": "Rutina de identificación automática del motor"},
            {"param": "0x291C / 0x291D", "desc": "Tiempo rampa aceleración y deceleración"},
            {"param": "0x2022:003", "desc": "Guardar parámetros en memoria no volátil"},
        ],
    },
}


FAULT_DB: list[dict[str, str]] = [
    # --- Siemens ---
    {
        "vendor": "siemens",
        "category": "vfd",
        "code": "F07900",
        "title": "Motor bloqueado / límite de corriente",
        "cause": "Sobrecarga mecánica, freno cerrado, datos de placa erróneos o conexión Δ/Y incorrecta.",
        "action": "Verifica que el freno abre, gira el eje a mano, comprueba p0304..p0311 y repite p1900=2.",
    },
    {
        "vendor": "siemens",
        "category": "servo",
        "code": "F07452",
        "title": "Error de seguimiento (Following Error) excedido",
        "cause": "Obstrucción mecánica, aceleración demasiado agresiva, par insuficiente o inercia desacoplada.",
        "action": "Comprueba carga mecánica y par pico en Trace; reduce dinámica o ejecuta OBT en modo Conservador.",
    },
    {
        "vendor": "siemens",
        "category": "servo",
        "code": "F30002",
        "title": "Sobretensión en Bus DC",
        "cause": "Deceleración demasiado rápida, alta inercia reflejada o resistencia de frenado ausente/abierta.",
        "action": "Aumenta rampa de deceleración, revisa continuidad ohmica de resistencia de frenado y p0219.",
    },
    {
        "vendor": "siemens",
        "category": "vfd",
        "code": "F30003",
        "title": "Subtensión en Bus DC",
        "cause": "Falta una fase de alimentación, contactor principal abierto o caída de red en arranque.",
        "action": "Mide tensiones entre fases L1-L2-L3 en bornas de entrada bajo carga.",
    },
    {
        "vendor": "siemens",
        "category": "servo",
        "code": "F01600",
        "title": "Fallo de seguridad STOP A / STO",
        "cause": "Discrepancia entre canales F-DI/STO, pulsos de test OSSD incompatibles o 24 V inestables.",
        "action": "Revisa cableado de doble canal, tiempo de discrepancia y elimina puentes cruzados.",
    },
    {
        "vendor": "siemens",
        "category": "servo",
        "code": "F31100",
        "title": "Fallo señal encoder / DRIVE-CLiQ",
        "cause": "Conector mal asentado, cable apantallado dañado o interferencias EMI de potencia.",
        "action": "Reseatea conector OCC/DRIVE-CLiQ, separa cables de potencia/encoder y revisa malla 360°.",
    },
    {
        "vendor": "siemens",
        "category": "servo",
        "code": "AUTOTUNE_VIB",
        "title": "Vibración / chillido agudo durante o tras One-Button Tuning",
        "cause": "Relación de inercias > 10:1, holgura en reductora o ganancia demasiado alta.",
        "action": "Ejecuta OBT en modo Conservador, revisa acoplamiento mecánico y activa filtro Notch.",
    },
    # --- Omron ---
    {
        "vendor": "omron",
        "category": "servo",
        "code": "Err 16.0",
        "title": "Sobrecarga (Overload) servo 1S/G5",
        "cause": "Motor infradimensionado, fricción excesiva, freno sin abrir o fases U/V/W invertidas.",
        "action": "Revisa % par RMS en Trace, secuencia de freno 24 V y comprueba fases U/V/W.",
    },
    {
        "vendor": "omron",
        "category": "servo",
        "code": "Err 21.0",
        "title": "Error comunicación encoder",
        "cause": "Cable CN2 roto/flojo, ruido EMI o longitud excesiva.",
        "action": "Asegura cierre CN2, conecta pantalla a tierra y separa de cables de motor.",
    },
    {
        "vendor": "omron",
        "category": "servo",
        "code": "Err 24.0",
        "title": "Desviación de posición excesiva",
        "cause": "Ganancia insuficiente, tope mecánico o límite de par muy bajo.",
        "action": "Verifica que el eje no golpea tope, revisa torque limit y repite Easy Tuning.",
    },
    {
        "vendor": "omron",
        "category": "servo",
        "code": "Err 14.0",
        "title": "Sobrecorriente en etapa de potencia",
        "cause": "Cortocircuito entre fases o a tierra en cable de motor, o aislamiento dañado.",
        "action": "Desconecta el motor del driver y mide continuidad/aislamiento (megger) entre U/V/W y PE.",
    },
    {
        "vendor": "omron",
        "category": "servo",
        "code": "Err 85.0",
        "title": "Parada de seguridad STO / fallo CN8",
        "cause": "Uno de los dos canales STO de CN8 está abierto o mal cableado.",
        "action": "Comprueba 24 VDC simultáneos en ambos canales CN8 y rearma relé de seguridad.",
    },
    {
        "vendor": "omron",
        "category": "vfd",
        "code": "E01 / E02 / E03",
        "title": "Sobrecorriente MX2 (velocidad cte / acel / decel)",
        "cause": "Rampa muy corta, motor atascado o autotune no realizado.",
        "action": "Sube F002/F003, comprueba carga mecánica y realiza H001=1/2.",
    },
    {
        "vendor": "omron",
        "category": "vfd",
        "code": "E07",
        "title": "Sobretensión bus DC en MX2",
        "cause": "Deceleración regenerativa sin resistencia o F003 demasiado bajo.",
        "action": "Alarga rampa de deceleración F003 o instala resistencia de frenado en +/RB.",
    },
    {
        "vendor": "omron",
        "category": "vfd",
        "code": "E37",
        "title": "Parada de emergencia / STO activo en MX2",
        "cause": "Falta señal GS1/GS2 o fallo en circuito de seguridad.",
        "action": "Verifica alimentación 24 VDC en GS1/GS2 y estado de setas/puertas.",
    },
    # --- Lenze ---
    {
        "vendor": "lenze",
        "category": "vfd",
        "code": "0x2310",
        "title": "Sobrecorriente Lenze i550 / Motec",
        "cause": "Cortocircuito en cableado, motor bloqueado o datos erróneos de placa.",
        "action": "Revisa cableado U/V/W, conexión Δ/Y, grupo 0x2C01 y repite identificación 0x2822.",
    },
    {
        "vendor": "lenze",
        "category": "vfd",
        "code": "0x3210",
        "title": "Sobretensión en bus DC (i550 / Motec)",
        "cause": "Frenado demasiado brusco con carga de alta inercia.",
        "action": "Aumenta tiempo rampa deceleración 0x291D o añade resistencia de frenado.",
    },
    {
        "vendor": "lenze",
        "category": "vfd",
        "code": "0x3220",
        "title": "Subtensión en bus DC",
        "cause": "Falta de fase, magnetotérmico caído o red inestable.",
        "action": "Comprueba alimentación L1/L2/L3 y bornas de potencia.",
    },
    {
        "vendor": "lenze",
        "category": "vfd",
        "code": "0x7121",
        "title": "Sobrecarga térmica / bloqueo de motor",
        "cause": "Corriente excesiva sostenida o motor trabajando por debajo de su refrigeración.",
        "action": "Comprueba atascos mecánicos, ventilador motor y valor de corriente nominal en 0x2C01.",
    },
    {
        "vendor": "lenze",
        "category": "vfd",
        "code": "0xFF06",
        "title": "STO activo / seguridad abierta",
        "cause": "Canales SIA/SIB sin 24 VDC simultáneos.",
        "action": "Revisa relé/PLC seguridad y cableado SIA/SIB.",
    },
    # --- Síntomas transversales ---
    {
        "vendor": "siemens",
        "category": "servo",
        "code": "SINTOMA_EJE_CAE",
        "title": "El eje vertical cae unos milímetros al quitar Enable",
        "cause": "Freno de retención abre/cierra tarde respecto a la retirada de par.",
        "action": "Ajusta retardo de cierre de freno (p1217 Siemens / 3311h Omron) para solapar par hasta trabar mecánicamente.",
    },
    {
        "vendor": "omron",
        "category": "servo",
        "code": "SINTOMA_GIRO_INV",
        "title": "Sentido de giro invertido respecto al programa PLC",
        "cause": "Polaridad de eje/encoder distinta a la dirección física positiva de máquina.",
        "action": "No inviertas fases de un servo brushless: cambia inversión por parámetro (p1820 en Siemens / 3000h en Omron).",
    },
]


def get_drive_playbook(drive_category: str, vendor: str, model: str = "") -> dict[str, Any]:
    cat = (drive_category or "vfd").lower()
    ven = (vendor or "siemens").lower()
    key = (cat, ven)
    if key in PLAYBOOKS:
        return PLAYBOOKS[key]
    # Fallback to VFD playbook of same vendor or Siemens VFD
    if ("vfd", ven) in PLAYBOOKS:
        return PLAYBOOKS[("vfd", ven)]
    return PLAYBOOKS[("vfd", "siemens")]


def search_drive_faults(query: str = "", vendor: str = "", category: str = "") -> list[dict[str, str]]:
    q = (query or "").strip().lower()
    ven = (vendor or "").strip().lower()
    cat = (category or "").strip().lower()
    results = []
    for item in FAULT_DB:
        if ven and item["vendor"] != ven:
            continue
        if cat and item["category"] != cat:
            continue
        if q:
            hay = f"{item['code']} {item['title']} {item['cause']} {item['action']}".lower()
            if q not in hay:
                continue
        results.append(item)
    return results
