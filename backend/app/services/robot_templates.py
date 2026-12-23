"""Brand templates for robot commissioning (I/O naming hints and backup parsers)."""

from __future__ import annotations

import re
from typing import Any

# Shared role-name heuristics. They are intentionally generous: a wrong role can be
# changed by the technician in the UI, while a missed one costs time.
COMMON_ROLE_PATTERNS: dict[str, list[str]] = {
    "state": [
        r"(^|[_\W])(state|status|estado|mode|modo|auto|manual|remote|local)([_\W]|$)",
        r"(controller|controlador).*(state|estado)",
    ],
    "program": [r"(prog|program|programa|job|task|routine|rutina)"],
    "error": [r"(err|error|fault|fallo|alarm|alarma|alrm|stopmess)"],
    "servo_on": [
        r"(servo[_\-]?on|motor[_\-]?on|mot[_\-]?on|drive[_\-]?on|drives[_\-]?on|srvon|enabled|habilitad)",
    ],
    "sync": [r"(sync|sincron|synchron|in[_\-]?pos|inposition|homing|homed|referenc)"],
    "cycle_time": [r"(cycle[_\-]?time|tiempo[_\-]?ciclo|tciclo|cycletime|takt)"],
}

BRAND_TEMPLATES: dict[str, dict[str, Any]] = {
    "abb": {
        "label": "ABB (RAPID)",
        "default_protocol": "opcua",
        "default_port": 4840,
        "connection_note": "Conexión por OPC UA (o EtherNet/IP según opción del controlador).",
        "backup_extensions": [".cfg", ".mod", ".sys", ".txt", ".zip"],
        "io_prefixes": {"DI": "di_", "DO": "do_", "AI": "ai_", "AO": "ao_", "GI": "gi_", "GO": "go_"},
        "role_patterns": {
            "state": ["ControllerState", "state", "status"],
            "program": ["Program", "program", "job"],
            "error": ["Error", "error", "fault"],
            "servo_on": ["MotorsOn", "motor", "drives_on"],
            "sync": ["Synchronized", "sync", "in_pos"],
            "cycle_time": ["CycleTime", "cycle_time"],
        },
        "role_hints": {
            "state": "ControllerState / estado del controlador",
            "program": "Program / programa activo",
            "error": "Error / fallo activo",
            "servo_on": "MotorsOn / servos habilitados",
            "sync": "Synchronized / sincronismo",
            "cycle_time": "CycleTime / tiempo de ciclo",
        },
        "notes": "EIO.cfg: señales con -Name \"...\" -Type \"DI|DO|AI|AO|GI|GO\". RAPID: declaraciones SIGNAL.",
    },
    "kuka": {
        "label": "KUKA (KRL)",
        "default_protocol": "opcua",
        "default_port": 4840,
        "connection_note": "Conexión por OPC UA (o EtherNet/IP PROFINET según opción del controlador).",
        "backup_extensions": [".src", ".dat", ".zip", ".txt"],
        "io_prefixes": {"DI": "$IN", "DO": "$OUT", "AI": "$ANIN", "AO": "$ANOUT"},
        "role_patterns": {
            "state": ["$ROB_STOPPED", "$PRO_ACT", "state", "status"],
            "program": ["$PROG_INFO", "program", "prog"],
            "error": ["$STOPMESS", "$ALARM_STOP", "error", "fault"],
            "servo_on": ["$MOTOR_ON", "motor_on", "servo"],
            "sync": ["$SYNC_ACTIVE", "sync", "in_pos"],
            "cycle_time": ["cycle_time", "takt"],
        },
        "role_hints": {
            "state": "$ROB_STOPPED / $PRO_ACT / estado",
            "program": "$PROG_INFO / programa",
            "error": "$STOPMESS / $ALARM_STOP",
            "servo_on": "$MOTOR_ON / servos",
            "sync": "$SYNC_ACTIVE / sincronismo",
            "cycle_time": "variable de tiempo de ciclo",
        },
        "notes": "KRL: SIGNAL nombre $IN[n] / $OUT[n] / $ANIN[n] / $ANOUT[n].",
    },
    "fanuc": {
        "label": "Fanuc",
        "default_protocol": "opcua",
        "default_port": 4840,
        "connection_note": "Conexión por OPC UA o EtherNet/IP según opción del controlador.",
        "backup_extensions": [".ls", ".kl", ".vr", ".zip", ".txt"],
        "io_prefixes": {
            "DI": "DI[]",
            "DO": "DO[]",
            "RI": "RI[]",
            "RO": "RO[]",
            "UI": "UI[]",
            "UO": "UO[]",
            "GI": "GI[]",
            "GO": "GO[]",
        },
        "role_patterns": {
            "state": ["SRVO", "state", "status", "mode"],
            "program": ["program", "prog", "job"],
            "error": ["ALM", "error", "fault"],
            "servo_on": ["SRVO", "servo", "motor_on"],
            "sync": ["SYNC", "in_pos", "sync"],
            "cycle_time": ["cycle", "takt"],
        },
        "role_hints": {
            "state": "UO / estado del controlador",
            "program": "ProgramName / programa",
            "error": "ALM / fallo",
            "servo_on": "SRVO / servos",
            "sync": "IN_POS / sincronismo",
            "cycle_time": "tiempo de ciclo",
        },
        "notes": "Fanuc: referencias DI[n], DO[n], RI[n], RO[n], UI[n], UO[n], GI[n], GO[n].",
    },
    "kawasaki": {
        "label": "Kawasaki (AS)",
        "default_protocol": "ethernet_ip",
        "default_port": 23,
        "connection_note": "Kawasaki se conecta por EtherNet/IP (CIP); puerto por defecto 23, no OPC UA.",
        "backup_extensions": [".as", ".pg", ".zip", ".txt"],
        "io_prefixes": {"DI": "IN", "DO": "OUT"},
        "role_patterns": {
            "state": ["state", "status", "mode"],
            "program": ["program", "prog", "job"],
            "error": ["error", "fault", "alarm"],
            "servo_on": ["motor", "servo"],
            "sync": ["sync", "in_pos"],
            "cycle_time": ["cycle", "takt"],
        },
        "role_hints": {
            "state": "estado del controlador",
            "program": "programa activo",
            "error": "error / fallo",
            "servo_on": "servo / motor",
            "sync": "sincronismo",
            "cycle_time": "tiempo de ciclo",
        },
        "notes": "Kawasaki AS: un único archivo .as puede contener el backup completo (.PROGRAM, .ROBOTDATA, etc.). Se extraen señales SIGNAL, SIG(...) y programas. Conexión por EtherNet/IP (CIP).",
    },
    "generic": {
        "label": "Genérico",
        "default_protocol": "opcua",
        "default_port": 4840,
        "connection_note": "Selecciona el protocolo que expone el controlador (OPC UA o EtherNet/IP).",
        "backup_extensions": [".txt", ".cfg", ".csv", ".zip"],
        "io_prefixes": {"DI": "DI_", "DO": "DO_", "AI": "AI_", "AO": "AO_"},
        "role_patterns": {},
        "role_hints": {
            "state": "estado del robot",
            "program": "programa activo",
            "error": "error / fallo",
            "servo_on": "servos habilitados",
            "sync": "sincronismo",
            "cycle_time": "tiempo de ciclo",
        },
        "notes": "Se aceptan prefijos DI_/DO_/AI_/AO_ y referencias DI[n]/DO[n].",
    },
}

ROLE_LABELS: dict[str, str] = {
    "state": "Estado",
    "program": "Programa",
    "error": "Error",
    "servo_on": "Servo ON",
    "sync": "Sincronismo",
    "cycle_time": "Tiempo de ciclo",
    "io": "E/S",
    "other": "Otro",
}


def get_templates() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key, tpl in BRAND_TEMPLATES.items():
        out.append(
            {
                "id": key,
                "label": tpl["label"],
                "default_protocol": tpl.get("default_protocol", "opcua"),
                "default_port": tpl.get("default_port", 4840),
                "connection_note": tpl.get("connection_note", ""),
                "backup_extensions": tpl["backup_extensions"],
                "io_prefixes": tpl["io_prefixes"],
                "role_hints": tpl["role_hints"],
                "role_patterns": tpl.get("role_patterns", {}),
                "notes": tpl["notes"],
            }
        )
    return out


def suggest_role(name: str, io_type: str = "", brand: str = "generic") -> str:
    """Infer a robot variable role from its symbolic name."""
    text = (name or "").strip()
    if not text:
        return "other"
    if io_type and io_type.upper() in ("DI", "DO", "AI", "AO", "GI", "GO", "RI", "RO", "UI", "UO"):
        # An I/O signal can still be a status/error/handshake flag if its name matches.
        pass
    patterns: list[str] = []
    brand_tpl = BRAND_TEMPLATES.get((brand or "generic").lower(), BRAND_TEMPLATES["generic"])
    for role, list_pat in brand_tpl.get("role_patterns", {}).items():
        for pat in list_pat:
            patterns.append(role + "\x00" + pat)
    for role, list_pat in COMMON_ROLE_PATTERNS.items():
        for pat in list_pat:
            patterns.append(role + "\x00" + pat)
    for entry in patterns:
        role, pat = entry.split("\x00", 1)
        try:
            if re.search(pat, text, re.IGNORECASE):
                return role
        except re.error:
            continue
    if io_type:
        io = io_type.upper()
        if io in ("DI", "DO", "AI", "AO", "GI", "GO", "RI", "RO", "UI", "UO"):
            return "io"
    return "other"
