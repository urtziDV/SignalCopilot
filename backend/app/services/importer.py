import csv
import io
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Signal
from app.services.analog_scaling import default_raw_max


TARGET_FIELDS = [
    "tag",
    "address",
    "io_type",
    "data_type",
    "description",
    "cabinet",
    "module",
    "channel",
    "wire_number",
    "normal_state",
    "bus_type",
    "bus_master",
    "bus_node_address",
    "bus_port_bit",
    "device_model",
    "eng_min",
    "eng_max",
    "eng_unit",
]

FIELD_ALIASES: dict[str, list[str]] = {
    "tag": [
        "tag",
        "name",
        "nombre",
        "variable",
        "symbol",
        "simbolo",
        "símbolo",
        "mnemónico",
        "mnemonico",
        "plc symbol",
        "símbolo plc",
        "simbolo plc",
        "marca",
        "elemento",
        "identificador",
        "device tag",
        "dt",
        "bmk",
        "plc tag",
    ],
    "address": [
        "logical address",
        "specifier",
        "dirección plc",
        "direccion plc",
        "plc address",
        "dirección e/s",
        "direccion e/s",
        "address",
        "direccion",
        "dirección",
        "at",
        "i/o address",
        "io address",
        "operando",
        "operand",
        "hardware address",
        "dir",
    ],
    "io_type": [
        "io_type",
        "io type",
        "plc type",
        "tipo plc",
        "i/o type",
        "tipo io",
        "tipo e/s",
        "signal type",
        "tipo señal",
        "tipo senal",
        "direction",
        "direccion io",
        "categoria",
        "category",
    ],
    "data_type": [
        "data type",
        "datatype",
        "data_type",
        "tipo dato",
        "tipo de dato",
        "type",
        "tipo",
    ],
    "description": [
        "comment",
        "comentario",
        "comentario 1",
        "comment 1",
        "description",
        "descripcion",
        "descripción",
        "descripción 1",
        "descripcion 1",
        "designación",
        "designacion",
        "function text",
        "texto de función",
        "texto de funcion",
        "texto funcion",
        "texto función",
        "label",
    ],
    "cabinet": [
        "cabinet",
        "armario",
        "panel",
        "enclosure",
        "localización",
        "localizacion",
        "folio",
        "location",
        "ubicacion",
        "ubicación",
        "mounting location",
        "lugar montaje",
    ],
    "module": [
        "module",
        "modulo",
        "módulo",
        "tarjeta plc",
        "plc card",
        "módulo plc",
        "modulo plc",
        "rack/slot",
        "card",
        "tarjeta",
        "slot",
        "dispositivo",
        "device",
    ],
    "channel": [
        "channel",
        "canal",
        "ch",
        "pin",
        "borna plc",
        "connection point",
        "punto conexión",
        "punto conexion",
        "borna",
        "terminal",
    ],
    "wire_number": [
        "wire",
        "wire_number",
        "wire number",
        "equipotencial",
        "nº cable",
        "numero cable",
        "numero hilo",
        "hilo",
        "nº hilo",
        "num hilo",
        "cable",
        "conductor",
        "terminal strip",
        "borna/hilo",
        "marca cable",
    ],
    "normal_state": [
        "normal_state",
        "normal state",
        "logica",
        "lógica",
        "no/nc",
        "nc/no",
        "contact",
        "contacto",
        "reposo",
    ],
    "bus_type": ["bus_type", "bus", "red", "network", "fieldbus", "protocolo", "tipo red"],
    "bus_master": ["bus_master", "master", "maestro", "gateway", "pasarela"],
    "bus_node_address": ["bus_node_address", "esclavo", "slave", "nodo", "node", "asi addr", "puerto iol", "port"],
    "bus_port_bit": ["bus_port_bit", "bit", "io bit", "pin", "pdin"],
    "device_model": ["device_model", "modelo", "model", "dispositivo", "referencia", "part number"],
    "eng_min": [
        "eng_min",
        "eng min",
        "min",
        "rango min",
        "minimo",
        "mínimo",
        "scale min",
        "low",
    ],
    "eng_max": [
        "eng_max",
        "eng max",
        "max",
        "rango max",
        "maximo",
        "máximo",
        "scale max",
        "high",
    ],
    "eng_unit": [
        "eng_unit",
        "eng unit",
        "unit",
        "unidad",
        "unidades",
        "uom",
        "units",
    ],
}

NC_KEYWORDS = (
    "SETA",
    "ESTOP",
    "E_STOP",
    "E-STOP",
    "TERMICO",
    "TÉRMICO",
    "THERM",
    "PARO",
    "SAFETY",
    "SEGURIDAD",
    "EMERG",
    "NC",
    "N.C.",
    "PRESOSTATO",
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _decode_csv_bytes(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1", errors="replace")


def _detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:10])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        return dialect.delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in (";", ",", "\t")}
        return max(counts, key=counts.get) if any(counts.values()) else ";"


def read_tabular_file(
    filename: str,
    content: bytes,
    sheet_name: str | None = None,
) -> tuple[list[str], list[dict[str, str]], list[str], str]:
    ext = Path(filename).suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
        sheet_names = list(wb.sheetnames)
        active_name = sheet_name if sheet_name and sheet_name in sheet_names else (wb.active.title if wb.active else sheet_names[0])
        ws = wb[active_name]
        raw_rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if not raw_rows:
            return [], [], sheet_names, active_name
        headers = [str(h).strip() if h is not None else f"Col_{i+1}" for i, h in enumerate(raw_rows[0])]
        rows: list[dict[str, str]] = []
        for r in raw_rows[1:]:
            if not any(cell is not None and str(cell).strip() != "" for cell in r):
                continue
            row_dict = {
                headers[i]: ("" if i >= len(r) or r[i] is None else str(r[i]).strip())
                for i in range(len(headers))
            }
            rows.append(row_dict)
        return headers, rows, sheet_names, active_name

    text = _decode_csv_bytes(content)
    delim = _detect_delimiter(text)
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    headers = [h.strip() for h in (reader.fieldnames or []) if h is not None]
    rows = []
    for raw in reader:
        cleaned = {
            (k.strip() if k else ""): ("" if v is None else str(v).strip())
            for k, v in raw.items()
            if k is not None
        }
        if any(cleaned.values()):
            rows.append(cleaned)
    return headers, rows, [], ""


def detect_profile_and_vendor(headers: list[str], rows: list[dict[str, str]]) -> tuple[str, str]:
    norm_headers = {_norm(h) for h in headers}
    if "specifier" in norm_headers and "scope" in norm_headers:
        return "studio_5000", "rockwell"
    if "logical address" in norm_headers and ("path" in norm_headers or "hmi visible" in norm_headers):
        return "tia_portal", "siemens"
    if "data type" in norm_headers and ("at" in norm_headers or "retain" in norm_headers or "network publish" in norm_headers):
        return "sysmac_studio", "omron"
    if any(
        k in norm_headers
        for k in (
            "mnemónico",
            "mnemonico",
            "equipotencial",
            "tarjeta plc",
            "plc card",
            "borna plc",
            "localización",
            "localizacion",
            "designación",
            "designacion",
        )
    ):
        sample_vals = " ".join(str(v) for r in rows[:15] for v in r.values())
        vendor = (
            "rockwell"
            if ":I." in sample_vals or ":O." in sample_vals
            else "siemens"
            if re.search(r"%[IQ][WDXB]?\d+", sample_vals, re.IGNORECASE)
            else "omron"
        )
        return "see_electrical", vendor
    if any(k in norm_headers for k in ("armario", "módulo", "modulo", "borna", "hilo", "no/nc")):
        # Check if addresses look Siemens (%I/%Q) or Omron
        sample_vals = " ".join(
            str(v) for r in rows[:15] for v in r.values()
        )
        vendor = "siemens" if re.search(r"%[IQ][WDXB]?\d+", sample_vals, re.IGNORECASE) else "omron"
        return "eplan", vendor

    sample_vals = " ".join(str(v) for r in rows[:15] for v in r.values())
    if re.search(r"%[IQ][WDXB]?\d+", sample_vals, re.IGNORECASE):
        return "generic", "siemens"
    return "generic", "omron"


def suggest_mapping(headers: list[str]) -> dict[str, str | None]:
    mapping: dict[str, str | None] = {f: None for f in TARGET_FIELDS}
    used_headers: set[str] = set()

    # Exact alias pass first
    for field in TARGET_FIELDS:
        aliases = FIELD_ALIASES[field]
        for alias in aliases:
            for h in headers:
                if h in used_headers:
                    continue
                if _norm(h) == alias:
                    mapping[field] = h
                    used_headers.add(h)
                    break
            if mapping[field] is not None:
                break

    # Substring alias pass for unmapped fields
    for field in TARGET_FIELDS:
        if mapping[field] is not None:
            continue
        for alias in FIELD_ALIASES[field]:
            for h in headers:
                if h in used_headers:
                    continue
                nh = _norm(h)
                if len(alias) >= 3 and alias in nh:
                    mapping[field] = h
                    used_headers.add(h)
                    break
            if mapping[field] is not None:
                break

    return mapping


def _infer_io_type(address: str, data_type: str, tag: str, explicit: str) -> str:
    exp = (explicit or "").strip().upper()
    if exp in ("DI", "ED", "INPUT", "ENTRADA", "INPUT_BOOL", "DIGITAL INPUT", "ENTRADA DIGITAL"):
        return "DI"
    if exp in ("DO", "SD", "DQ", "OUTPUT", "SALIDA", "OUTPUT_BOOL", "DIGITAL OUTPUT", "SALIDA DIGITAL"):
        return "DO"
    if exp in ("AI", "EA", "ANALOG INPUT", "ENTRADA ANALOGICA", "ENTRADA ANALÓGICA"):
        return "AI"
    if exp in ("AO", "SA", "AQ", "ANALOG OUTPUT", "SALIDA ANALOGICA", "SALIDA ANALÓGICA"):
        return "AO"

    addr = (address or "").strip().upper()
    dt = (data_type or "").strip().upper()
    t = (tag or "").strip().upper()

    # Siemens classic addresses
    if re.match(r"^%?P?IW\d+", addr) or re.match(r"^%?P?ID\d+", addr):
        return "AI"
    if re.match(r"^%?P?QW\d+", addr) or re.match(r"^%?P?QD\d+", addr) or re.match(r"^%?P?AW\d+", addr):
        return "AO"
    if re.match(r"^%?I\d+\.\d+", addr) or re.match(r"^%?E\d+\.\d+", addr):
        return "DI"
    if re.match(r"^%?Q\d+\.\d+", addr) or re.match(r"^%?A\d+\.\d+", addr):
        return "DO"

    # Rockwell Studio 5000 addresses (e.g. Local:1:I.Data.0, Local:3:I.Ch0Data, Local:2:O.Data.1)
    is_analog = dt in ("INT", "UINT", "DINT", "WORD", "REAL", "LREAL")
    if ":I." in addr or ":I:" in addr:
        return "AI" if (is_analog or "CH" in addr) else "DI"
    if ":O." in addr or ":O:" in addr:
        return "AO" if (is_analog or "CH" in addr) else "DO"

    # Omron / symbolic conventions
    if addr.startswith(("AI", "IN_ANA")) or t.startswith(("AI_", "TT_", "PT_", "LT_", "FT_", "WT_")):
        return "AI"
    if addr.startswith(("AO", "OUT_ANA")) or t.startswith(("AO_", "SP_", "CV_", "AO")):
        return "AO"
    if t.startswith(("DI_", "I_", "B_", "SQ_", "S_")) or "SENSOR" in t or "ESTOP" in t:
        return "AI" if is_analog else "DI"
    if t.startswith(("DO_", "Q_", "Y_", "EV_", "KM_", "K_", "H_", "M_")) or "VALVE" in t:
        return "AO" if is_analog else "DO"
    if "OUT" in addr or "OUTPUT" in addr or "W_OUT" in addr:
        return "AO" if is_analog else "DO"
    return "AI" if is_analog else "DI"


def _normalize_data_type(raw_dt: str, io_type: str) -> str:
    dt = (raw_dt or "").strip().upper()
    if dt in ("BOOL", "BIT"):
        return "BOOL"
    if dt in ("INT", "UINT", "DINT", "SINT", "USINT"):
        return "INT"
    if dt in ("WORD", "DWORD"):
        return "WORD"
    if dt in ("REAL", "LREAL", "FLOAT"):
        return "REAL"
    return "BOOL" if io_type in ("DI", "DO") else "INT"


def _infer_normal_state(explicit: str, tag: str, description: str, io_type: str) -> str:
    exp = (explicit or "").strip().upper()
    if exp in ("NC", "N.C.", "CLOSED", "CERRADO", "1"):
        return "NC"
    if exp in ("NO", "N.O.", "NA", "N.A.", "OPEN", "ABIERTO", "0"):
        return "NO"
    if io_type != "DI":
        return "NO"
    haystack = f"{tag} {description}".upper()
    for kw in NC_KEYWORDS:
        if re.search(rf"(?<![A-Z0-9]){re.escape(kw)}(?![A-Z0-9])", haystack):
            return "NC"
    return "NO"


def _parse_float(value: str, default: float) -> float:
    if not value:
        return default
    cleaned = value.replace(",", ".").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not m:
        return default
    try:
        return float(m.group(0))
    except ValueError:
        return default


def _infer_bus_type(explicit: str, module: str, address: str, description: str, master: str) -> str:
    combined = f"{explicit} {module} {address} {description} {master}".upper()
    if any(k in combined for k in ("CONVEYLINX", "PULSEROLLER")):
        return "CONVEYLINX"
    if any(k in combined for k in ("IO-LINK", "IOLINK", "IO_LINK", "IOL-", "NX-ILM", "CM 4XIO-LINK", "BNI IOL", "AL11", "AL13")):
        return "IOLINK"
    if any(k in combined for k in ("AS-I", "ASI", "AS_I", "AS-INTERFACE", "BWU", "AC24", "AC14", "AC22")):
        return "ASI"
    exp = (explicit or "").strip().upper()
    if exp in ("CONVEYLINX", "CMT", "CYX"):
        return "CONVEYLINX"
    if exp in ("ASI", "AS-I"):
        return "ASI"
    if exp in ("IOLINK", "IO-LINK", "IOL"):
        return "IOLINK"
    return "HARDWIRED"


_SAFETY_TOKENS = (
    "F-DI",
    "F-DO",
    "F_DI",
    "F_DO",
    "FDI",
    "FDO",
    "SAFETY",
    "SEGURIDAD",
    "SETA",
    "EMERG",
    "STO",
    "BARRERA",
    "CORTINA",
    "FIELDBUS",
    "NX-SI",
    "NX-SO",
    "6ES7136",
    "6ES7526",
    "1734-IB8S",
    "1734-OB8S",
    "5069-IB8S",
    "5069-OBV8S",
)
_SAFETY_WORD_RE = re.compile(r"(?<![A-Z0-9])(?:EDM|ESTOP|E-STOP|F-CPU)(?![A-Z0-9])")


def infer_is_safety(*parts: str) -> bool:
    hay = " ".join(p for p in parts if p).upper()
    if not hay:
        return False
    if _SAFETY_WORD_RE.search(hay):
        return True
    return any(tok in hay for tok in _SAFETY_TOKENS)


def parse_row_with_mapping(
    row: dict[str, str],
    mapping: dict[str, str | None],
    vendor: str,
) -> dict[str, Any] | None:
    def get(field: str) -> str:
        col = mapping.get(field)
        if not col:
            return ""
        return (row.get(col) or "").strip()

    tag = get("tag")
    if not tag:
        return None

    address = get("address")
    description = get("description")
    module = get("module")
    raw_io = get("io_type")
    raw_dt = get("data_type")
    io_type = _infer_io_type(address, raw_dt, tag, raw_io)
    data_type = _normalize_data_type(raw_dt, io_type)
    normal_state = _infer_normal_state(get("normal_state"), tag, description, io_type)
    bus_master = get("bus_master")
    bus_type = _infer_bus_type(get("bus_type"), module, address, description, bus_master)
    is_safety = infer_is_safety(tag, description, module, get("device_model"), bus_master)

    eng_min = _parse_float(get("eng_min"), 0.0)
    eng_max = _parse_float(get("eng_max"), 100.0)
    eng_unit = get("eng_unit") or ("%" if io_type in ("AI", "AO") else "")
    raw_max = default_raw_max(vendor)

    return {
        "tag": tag,
        "address": address,
        "io_type": io_type,
        "data_type": data_type,
        "description": description,
        "cabinet": get("cabinet"),
        "module": module,
        "channel": get("channel"),
        "wire_number": get("wire_number"),
        "normal_state": normal_state,
        "is_safety": is_safety,
        "plc_vendor": vendor,
        "bus_type": bus_type,
        "bus_master": bus_master,
        "bus_node_address": get("bus_node_address"),
        "bus_port_bit": get("bus_port_bit"),
        "device_model": get("device_model"),
        "raw_min": 0.0,
        "raw_max": raw_max,
        "eng_min": eng_min,
        "eng_max": eng_max,
        "eng_unit": eng_unit,
    }


def preview_import(filename: str, content: bytes, sheet_name: str | None = None) -> dict[str, Any]:
    from app.services.resumen_importer import is_resumen_workbook

    ext = Path(filename).suffix.lower()
    resumen_flag = ext in (".xlsx", ".xlsm") and is_resumen_workbook(content)
    headers, rows, sheet_names, active_sheet = read_tabular_file(filename, content, sheet_name=sheet_name)
    profile, vendor = detect_profile_and_vendor(headers, rows)
    mapping = suggest_mapping(headers)
    parsed_preview = []
    for row in rows[:20]:
        parsed = parse_row_with_mapping(row, mapping, vendor)
        if parsed:
            parsed_preview.append(parsed)
    return {
        "filename": filename,
        "detected_profile": "psxxxx_resumen" if resumen_flag else profile,
        "detected_vendor": vendor,
        "total_rows": len(rows),
        "headers": headers,
        "suggested_mapping": mapping,
        "sample_rows": rows[:10],
        "parsed_preview": parsed_preview,
        "sheet_names": sheet_names,
        "active_sheet": active_sheet or None,
        "is_resumen_workbook": resumen_flag,
    }


async def commit_import(
    db: AsyncSession,
    project_id: int,
    filename: str,
    content: bytes,
    mapping: dict[str, str | None],
    vendor: str,
    mode: str = "merge",
    sheet_name: str | None = None,
) -> dict[str, Any]:
    _headers, rows, _sheets, _active = read_tabular_file(filename, content, sheet_name=sheet_name)
    warnings: list[str] = []
    imported = 0
    updated = 0
    skipped = 0

    if mode == "replace":
        await db.execute(delete(Signal).where(Signal.project_id == project_id))
        await db.flush()

    existing_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    existing_by_tag = {s.tag: s for s in existing_res.scalars().all()}
    seen_in_file: set[str] = set()

    for idx, row in enumerate(rows, start=2):
        parsed = parse_row_with_mapping(row, mapping, vendor)
        if not parsed:
            skipped += 1
            continue
        tag = parsed["tag"]
        if tag in seen_in_file:
            warnings.append(f"Fila {idx}: tag duplicado '{tag}' omitido.")
            skipped += 1
            continue
        seen_in_file.add(tag)

        existing = existing_by_tag.get(tag)
        if existing is not None:
            for key, value in parsed.items():
                setattr(existing, key, value)
            updated += 1
        else:
            sig = Signal(project_id=project_id, **parsed)
            db.add(sig)
            existing_by_tag[tag] = sig
            imported += 1

    await db.commit()
    total_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    total = len(total_res.scalars().all())
    return {
        "imported": imported,
        "updated": updated,
        "skipped": skipped,
        "total_project_signals": total,
        "warnings": warnings[:20],
    }
