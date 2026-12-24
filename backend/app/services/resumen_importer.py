import io
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CheckEvent, DriveAsset, ElementAsset, NetworkDevice, PLCConnection, Signal
from app.services.actuator_sync import sync_actuators_from_project
from app.services.analog_scaling import default_raw_max
from app.services.importer import infer_is_safety
from app.services.plc_refs import extract_io_plc_ref, format_element_plc_ref


IPV4_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
ASI5_NAME_RE = re.compile(r"^(\d+-\d+)\s+([A-Za-z0-9_-]+)\s+(.*)$")
ASI3_NAME_RE = re.compile(r"^(\d+-\d+)\s+([IO]\d+)\s+([A-Za-z0-9_-]+)\s*(.*)$")
OMRON_IN_SYM_RE = re.compile(r",\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*\d+\s*\)")
OMRON_OUT_SYM_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:=")

NC_WORD_RE = re.compile(r"(?<![A-Z0-9])(?:NC|N\.C\.|EDM|DIS|DISY|PARO)(?![A-Z0-9])")

NC_SUBSTRINGS = (
    "SETA",
    "EMERG",
    "PRESOST",
    "TERMICO",
    "TÉRMICO",
    "THERM",
    "PROTECCION 24VDC",
    "PROTECCIÓN 24VDC",
    "24VDC OK",
    "SEGUR",
    "SAFETY",
    "BARRERA",
    "PUERTA",
)


def _norm_cell(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _norm_addr_key(addr: str) -> str:
    return re.sub(r"\s+", "", (addr or "").upper()).lstrip("%")


def _format_plc_addr(addr: str, vendor: str) -> str:
    cleaned = re.sub(r"\s+", "", (addr or "").strip().upper())
    if not cleaned:
        return ""
    if vendor == "siemens" and not cleaned.startswith("%") and re.match(r"^P?[IQM][WDXB]?\d", cleaned):
        return f"%{cleaned}"
    return cleaned


def _infer_normal_state(nombre: str, descripcion: str, io_type: str) -> str:
    if io_type != "DI":
        return "NO"
    hay = f"{nombre} {descripcion}".upper()
    if NC_WORD_RE.search(hay):
        return "NC"
    for kw in NC_SUBSTRINGS:
        if kw in hay:
            return "NC"
    return "NO"


def _infer_io_type(sheet_kind: str, address: str) -> str:
    key = _norm_addr_key(address)
    if sheet_kind == "IN":
        if re.match(r"^P?I[WD]\d+", key):
            return "AI"
        return "DI"
    if re.match(r"^P?Q[WD]\d+", key):
        return "AO"
    return "DO"


def _extract_sheet_names(content: bytes) -> list[str]:
    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    names = list(wb.sheetnames)
    wb.close()
    return names


def is_resumen_workbook(content: bytes) -> bool:
    try:
        names = _extract_sheet_names(content)
    except Exception:
        return False
    name_set = {n.strip().upper() for n in names}
    if "IN" not in name_set or "OUT" not in name_set:
        return False
    markers = {"RED ETHERNET", "IO PLC", "IO ASI-3", "IO ASI-5", "EV", "MOT", "DETECTORES", "IP PROFINET"}
    return bool(name_set & markers)


def _norm_tag_keys(tag: str) -> list[str]:
    up = (tag or "").strip().upper()
    if not up:
        return []
    keys = [up]
    if "-" in up:
        suffix = up.split("-")[-1].strip()
        if suffix and suffix != up:
            keys.append(suffix)
    return keys


def _parse_ip_profinet_map(wb) -> tuple[dict[str, str], dict[str, str] | None]:
    """Build tag -> IP map and locate PLC IP row from visible IP PROFINET / IP ETHERNET sheets."""
    tag_to_ip: dict[str, str] = {}
    plc_ip_row: dict[str, str] | None = None

    for sh_name in ("IP PROFINET", "IP ETHERNET"):
        if sh_name not in wb.sheetnames:
            continue
        ws = wb[sh_name]
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue
        rows = list(ws.iter_rows(min_row=1, max_row=250, max_col=14, values_only=True))
        header_idx: int | None = None
        cols: dict[str, int] = {}
        for i, r in enumerate(rows[:6]):
            vals = [_norm_cell(c).upper() for c in r]
            if "TAG" in vals and "IP" in vals:
                header_idx = i
                for ci, h in enumerate(vals):
                    if h == "TAG":
                        cols["tag"] = ci
                    elif h == "IP":
                        cols["ip"] = ci
                    elif h == "EXISTE":
                        cols["existe"] = ci
                    elif h == "TIPO":
                        cols["tipo"] = ci
                break
        if header_idx is None:
            continue

        for r in rows[header_idx + 1 :]:
            if not r:
                continue
            tag = _norm_cell(r[cols["tag"]]) if cols["tag"] < len(r) else ""
            ip_raw = _norm_cell(r[cols["ip"]]) if cols["ip"] < len(r) else ""
            existe = _norm_cell(r[cols["existe"]]) if "existe" in cols and cols["existe"] < len(r) else ""
            tipo = _norm_cell(r[cols["tipo"]]) if "tipo" in cols and cols["tipo"] < len(r) else ""
            if not tag or not ip_raw:
                continue
            if existe and existe.upper() not in ("SI", "SÍ", "TRUE", "1"):
                continue
            ip_m = IPV4_RE.search(ip_raw)
            if not ip_m:
                continue
            ip = ip_m.group(1)
            for k in _norm_tag_keys(tag):
                tag_to_ip.setdefault(k, ip)
            if plc_ip_row is None and (tipo.upper() == "PLC" or "PLC" in tag.upper()):
                plc_ip_row = {"tag": tag, "ip": ip, "tipo": tipo, "sheet": sh_name}

    return tag_to_ip, plc_ip_row


def _lookup_tag_ip(tag: str, tag_to_ip: dict[str, str]) -> str:
    for k in _norm_tag_keys(tag):
        if k in tag_to_ip:
            return tag_to_ip[k]
    return ""


def _classify_network_device(equipo: str, fabricante: str, referencia: str, tag: str) -> tuple[str, int | None]:
    eq_up = f"{equipo} {referencia} {tag}".upper()
    fab_up = (fabricante or "").upper()
    is_siemens = "SIEMENS" in fab_up or "S7-" in eq_up or "6ES7" in eq_up or "6SL" in eq_up
    if "PLC" in eq_up or "CPU" in eq_up:
        return "plc", 102 if is_siemens else 44818
    if any(k in eq_up for k in ("SERVO", "S200", "S210", "V90", "R88D", "1SN", "G5")):
        return "servo", None
    if any(k in eq_up for k in ("VARIADOR", "VFD", "G120", "MX2", "MOTEC", "I550", "INVERTER", "SINAMICS")):
        return "vfd", None
    if any(k in eq_up for k in ("IO-LINK", "IO LINK", "IOLINK")):
        return "iolink_master", 80
    if any(k in eq_up for k in ("ASI", "AS-I", "PASARELA", "GATEWAY")):
        return "gateway", 80
    if any(k in eq_up for k in ("CONVEYLINX", "CMT", "CYX", "PULSROLLER")):
        return "conveylinx", 44818
    if any(k in eq_up for k in ("ET200", "ET 200", "MODULO", "MÓDULO", "REMOTA", "DISTRIBUIDA", "F-DI", "F-DO")):
        return "io_module", None
    if any(k in eq_up for k in ("HMI", "PANTALLA", "PANEL", "KTP", "TP700", "TP900", "TP1200")):
        return "hmi", None
    if any(k in eq_up for k in ("SWITCH", "SCALANCE", "ROUTER", "WIFI")):
        return "switch", 80
    if any(k in eq_up for k in ("ROBOT", "ABB", "KUKA", "FANUC", "YASKAWA")):
        return "robot", None
    return "other", None


def _parse_red_ethernet(wb) -> dict[str, Any]:
    tag_to_ip, plc_ip_row = _parse_ip_profinet_map(wb)
    devices: list[dict[str, Any]] = []
    network_devices: list[dict[str, Any]] = []
    seen_net_devs: set[tuple[str, str]] = set()
    plc_info: dict[str, Any] | None = None
    asi_gateways: list[dict[str, Any]] = []
    iolink_masters: list[dict[str, Any]] = []

    def _scan_network_sheet(ws, is_main_sheet: bool) -> None:
        nonlocal plc_info
        for row in ws.iter_rows(min_row=2, max_row=150, max_col=12, values_only=True):
            vals = [_norm_cell(c) for c in row]
            if not any(vals[:11]):
                continue
            port = vals[0]
            name = vals[1]
            ip_raw = vals[2]
            equipo = vals[5]
            fabricante = vals[6]
            referencia = vals[7]
            tag = vals[10] if len(vals) > 10 else ""

            ip_m = IPV4_RE.search(ip_raw)
            ip = ip_m.group(1) if ip_m else ""
            if not ip and tag:
                ip = _lookup_tag_ip(tag, tag_to_ip)
            if not (ip or equipo):
                continue

            dev = {
                "port": port,
                "name": name,
                "ip": ip,
                "equipo": equipo,
                "fabricante": fabricante,
                "referencia": referencia,
                "tag": tag,
            }
            if is_main_sheet:
                devices.append(dev)
            if ip:
                key = (ip, (tag or name or equipo).upper())
                if key not in seen_net_devs:
                    seen_net_devs.add(key)
                    cat, default_port = _classify_network_device(equipo, fabricante, referencia, tag)
                    network_devices.append(
                        {
                            "tag": (tag or name or ip)[:120],
                            "name": (equipo or name or tag or ip)[:200],
                            "category": cat,
                            "vendor": fabricante[:80],
                            "model": (referencia or equipo)[:160],
                            "ip_address": ip,
                            "tcp_port": default_port,
                            "source": "resumen",
                        }
                    )

            eq_up = equipo.upper()
            fab_up = fabricante.upper()
            if is_main_sheet and plc_info is None and ("PLC" in eq_up or "CPU" in eq_up):
                resolved_ip = ip or ((plc_ip_row or {}).get("ip", ""))
                if resolved_ip:
                    if any(k in fab_up or k in eq_up for k in ("ROCKWELL", "ALLEN-BRADLEY", "ALLEN BRADLEY", "COMPACTLOGIX", "CONTROLLOGIX")) or fab_up == "AB":
                        vendor = "rockwell"
                    elif "OMRON" in fab_up:
                        vendor = "omron"
                    else:
                        vendor = "siemens"
                    plc_info = {
                        "host": resolved_ip,
                        "vendor": vendor,
                        "model": referencia or equipo,
                        "name": equipo,
                        "tag": tag,
                        "port": 102 if vendor == "siemens" else 44818,
                    }
            if is_main_sheet and ("ASI" in eq_up or "AS-I" in eq_up):
                asi_gateways.append(dev)
            if "IO LINK" in eq_up or "IO-LINK" in eq_up or "IOLINK" in eq_up:
                iolink_masters.append(dev)

    if "Red Ethernet" in wb.sheetnames:
        _scan_network_sheet(wb["Red Ethernet"], is_main_sheet=True)

    for sh_name in wb.sheetnames:
        if sh_name.strip().upper().startswith("RED CAMPO"):
            ws_campo = wb[sh_name]
            if getattr(ws_campo, "sheet_state", "visible") == "visible":
                _scan_network_sheet(ws_campo, is_main_sheet=False)

    # Deduplicate ASi gateways: prefer rows with IP; fallback to unique (tag, referencia).
    with_ip = [g for g in asi_gateways if g.get("ip")]
    if with_ip:
        seen_ips: set[str] = set()
        dedup_gw: list[dict[str, Any]] = []
        for g in with_ip:
            if g["ip"] not in seen_ips:
                seen_ips.add(g["ip"])
                dedup_gw.append(g)
        asi_gateways = dedup_gw
    else:
        seen_keys: set[tuple[str, str]] = set()
        dedup_gw = []
        for g in asi_gateways:
            k = (g.get("tag", ""), g.get("referencia", ""))
            if k not in seen_keys:
                seen_keys.add(k)
                dedup_gw.append(g)
        asi_gateways = dedup_gw

    # Deduplicate IO-Link masters by (tag, ip, referencia)
    seen_iol: set[tuple[str, str, str]] = set()
    dedup_iol: list[dict[str, Any]] = []
    for m in iolink_masters:
        k = (m.get("tag", ""), m.get("ip", ""), m.get("referencia", ""))
        if k not in seen_iol:
            seen_iol.add(k)
            dedup_iol.append(m)
    iolink_masters = dedup_iol

    return {
        "plc": plc_info,
        "asi_gateways": asi_gateways,
        "iolink_masters": iolink_masters,
        "devices": devices[:40],
        "network_devices": network_devices,
    }


def _parse_asi_index(wb) -> dict[str, dict[str, str]]:
    """Build address_key -> ASi metadata map from IO ASI-5, IO ASI-3, and IO ASI FIELDBUS sheets."""
    index: dict[str, dict[str, str]] = {}

    for sheet_name, mode in (("IO ASI-5", "asi5"), ("IO ASI-3", "asi3"), ("IO ASI FIELDBUS", "fieldbus")):
        if sheet_name not in wb.sheetnames:
            continue
        ws = wb[sheet_name]
        for idx, row in enumerate(ws.iter_rows(max_col=7, values_only=True)):
            if idx == 0:
                continue
            vals = [_norm_cell(c) for c in row]
            name = vals[0] if len(vals) > 0 else ""
            path = vals[1] if len(vals) > 1 else ""
            logical_addr = vals[3] if len(vals) > 3 else ""
            comment = vals[4] if len(vals) > 4 else ""
            key = _norm_addr_key(logical_addr)
            if not key or not re.match(r"^[IQ]\d+\.\d+$", key):
                continue

            if mode == "asi5":
                m = ASI5_NAME_RE.match(name)
                if m:
                    node, dev_code, _rest = m.groups()
                    index[key] = {
                        "bus_type": "ASI",
                        "bus_master": f"{path or 'ASi-5'} (ASi-5)",
                        "bus_node_address": node,
                        "bus_port_bit": "",
                        "module": comment or dev_code,
                        "device_model": f"ASi-5 {dev_code}",
                    }
                elif name.upper().startswith("ASI-5"):
                    index[key] = {
                        "bus_type": "ASI",
                        "bus_master": f"{path or 'ASi-5'} (ASi-5)",
                        "bus_node_address": "MASTER",
                        "bus_port_bit": "DIAG",
                        "module": path or "ASi-5",
                        "device_model": "Diagnóstico maestro ASi-5",
                    }
            elif mode == "asi3":
                m = ASI3_NAME_RE.match(name)
                if m:
                    node, bit, dev_code, _rest = m.groups()
                    index[key] = {
                        "bus_type": "ASI",
                        "bus_master": f"{path or 'ASi-3'} (ASi-3)",
                        "bus_node_address": node,
                        "bus_port_bit": bit,
                        "module": comment or dev_code,
                        "device_model": f"ASi-3 {dev_code}",
                    }
            else:
                index[key] = {
                    "bus_type": "ASI",
                    "bus_master": f"{path or 'ASi-FB'} (ASi-FB)",
                    "bus_node_address": "FIELDBUS",
                    "bus_port_bit": "FB",
                    "module": comment or path,
                    "device_model": "ASi Safety Fieldbus",
                }
    return index


def _count_elements(wb, sheet_name: str, max_sample: int = 12) -> tuple[int, list[dict[str, str]]]:
    if sheet_name not in wb.sheetnames:
        return 0, []
    ws = wb[sheet_name]
    count = 0
    items: list[dict[str, str]] = []
    kind = sheet_name.strip().upper()
    for row in ws.iter_rows(min_row=3, max_row=400, max_col=6, values_only=True):
        vals = [_norm_cell(c) for c in row]
        num = vals[0]
        nombre = vals[1] if len(vals) > 1 else ""
        desc = vals[2] if len(vals) > 2 else ""
        tag = vals[3] if len(vals) > 3 else ""
        if not nombre and not desc:
            continue
        count += 1
        if len(items) < max_sample:
            plc_ref = format_element_plc_ref(kind, num, tag) if kind in ("EV", "MOT") else ""
            items.append({"num": num, "name": nombre, "description": desc, "tag": tag, "plc_ref": plc_ref})
    return count, items


def _parse_io_sheet(
    wb,
    sheet_name: str,
    vendor: str,
    asi_index: dict[str, dict[str, str]],
    include_spares: bool,
    import_test_status: bool,
) -> tuple[list[dict[str, Any]], int, int]:
    """Return (parsed_signals, spares_skipped, asi_enriched_count)."""
    if sheet_name not in wb.sheetnames:
        return [], 0, 0

    ws = wb[sheet_name]
    header_row_idx: int | None = None
    col_map: dict[str, int | None] = {
        "num": 0,
        "addr": 1,
        "nombre": 2,
        "desc": 3,
        "prog": 4,
        "test_io": 5,
        "omron_map": None,
        "siemens_map": None,
    }

    rows = list(ws.iter_rows(max_col=14, values_only=True))
    for i, row in enumerate(rows[:15]):
        joined = [_norm_cell(c).upper() for c in row]
        if any(h in ("NÚMERO", "NUMERO") for h in joined) and any(h in ("DIRECCIÓN", "DIRECCION") for h in joined):
            header_row_idx = i
            for ci, h in enumerate(joined):
                if h in ("NÚMERO", "NUMERO"):
                    col_map["num"] = ci
                elif h in ("DIRECCIÓN", "DIRECCION"):
                    col_map["addr"] = ci
                elif h == "NOMBRE":
                    col_map["nombre"] = ci
                elif h in ("DESCRIPCION", "DESCRIPCIÓN"):
                    col_map["desc"] = ci
                elif h == "PROG. PLC":
                    col_map["prog"] = ci
                elif h == "TEST I/O":
                    col_map["test_io"] = ci
                elif "MAPEO" in h and "OMRON" in h:
                    col_map["omron_map"] = ci
                elif "MAPEO" in h and "SIEMENS" in h:
                    col_map["siemens_map"] = ci
            break

    if header_row_idx is None:
        return [], 0, 0

    parsed: list[dict[str, Any]] = []
    spares_skipped = 0
    asi_enriched = 0
    seen_tags: set[str] = set()
    seq = 0
    prefix = "IN" if sheet_name == "IN" else "OUT"

    for row in rows[header_row_idx + 1 :]:
        if not row:
            continue
        def get_col(k: str) -> str:
            idx = col_map[k]
            if idx is None or idx >= len(row):
                return ""
            return _norm_cell(row[idx])

        raw_num = get_col("num")
        raw_addr = get_col("addr")
        nombre = get_col("nombre")
        desc = get_col("desc")
        prog = get_col("prog")
        test_io = get_col("test_io")
        omron_map = get_col("omron_map")
        siemens_map = get_col("siemens_map")

        if not raw_addr:
            continue
        # Skip range header rows like "1 - 256"
        if "-" in raw_num and not re.search(r"[IQ]\d", raw_addr.upper()):
            continue

        desc_up = desc.upper()
        nombre_up = nombre.upper()
        is_spare = desc_up in ("LIBRE", "RESERVA") or (
            not desc and ("LIBRE" in nombre_up or "RESERVA" in nombre_up)
        )
        if is_spare and not include_spares:
            spares_skipped += 1
            continue

        seq += 1
        try:
            num_str = f"{int(float(raw_num)):03d}"
        except (ValueError, TypeError):
            num_str = f"{seq:03d}"

        clean_name = re.sub(r"[^A-Za-z0-9_-]+", "_", nombre).strip("_")
        base_tag = f"{prefix}{num_str}_{clean_name}" if clean_name else f"{prefix}{num_str}"
        tag = base_tag
        dup_n = 2
        while tag in seen_tags:
            tag = f"{base_tag}_{dup_n}"
            dup_n += 1
        seen_tags.add(tag)

        addr_fmt = _format_plc_addr(raw_addr, vendor)
        io_type = _infer_io_type(sheet_name, addr_fmt)
        if vendor == "omron" and omron_map:
            sym_re = OMRON_IN_SYM_RE if sheet_name == "IN" else OMRON_OUT_SYM_RE
            sym_m = sym_re.search(omron_map)
            if sym_m:
                addr_fmt = sym_m.group(1)
        data_type = "BOOL" if io_type in ("DI", "DO") else "INT"
        normal_state = _infer_normal_state(nombre, desc, io_type)

        addr_key = _norm_addr_key(raw_addr)
        asi_meta = asi_index.get(addr_key)
        bus_type = "HARDWIRED"
        bus_master = ""
        bus_node = ""
        bus_bit = ""
        module = prog
        device_model = ""

        if asi_meta:
            bus_type = asi_meta["bus_type"]
            bus_master = asi_meta["bus_master"]
            bus_node = asi_meta["bus_node_address"]
            bus_bit = asi_meta["bus_port_bit"]
            module = asi_meta["module"] or prog
            device_model = asi_meta["device_model"]
            asi_enriched += 1
        else:
            hay = f"{nombre} {desc} {prog}".upper()
            if "IO-LINK" in hay or "IOLINK" in hay or "IOL-" in hay:
                bus_type = "IOLINK"

        check_status = "PENDING"
        if import_test_status and test_io.upper() in ("TRUE", "1", "OK", "SI", "SÍ"):
            check_status = "OK"

        parsed.append(
            {
                "tag": tag,
                "address": addr_fmt,
                "io_type": io_type,
                "data_type": data_type,
                "description": desc or nombre,
                "cabinet": "",
                "module": module,
                "channel": bus_bit,
                "wire_number": nombre,
                "plc_ref": extract_io_plc_ref(sheet_name, raw_num, siemens_map or omron_map),
                "normal_state": normal_state,
                "is_safety": infer_is_safety(tag, desc or nombre, module, device_model, bus_master),
                "plc_vendor": vendor,
                "bus_type": bus_type,
                "bus_master": bus_master,
                "bus_node_address": bus_node,
                "bus_port_bit": bus_bit,
                "device_model": device_model,
                "raw_min": 0.0,
                "raw_max": default_raw_max(vendor),
                "eng_min": 0.0,
                "eng_max": 100.0,
                "eng_unit": "%" if io_type in ("AI", "AO") else "",
                "check_status": check_status,
            }
        )

    return parsed, spares_skipped, asi_enriched


LEADING_NUM_RE = re.compile(r"^(\d+)")


def _leading_num_prefix(tag: str) -> str:
    cleaned = (tag or "").strip()
    if "-" in cleaned:
        cleaned = cleaned.split("-")[-1].strip()
    m = LEADING_NUM_RE.match(cleaned)
    return m.group(1) if m else ""


def _parse_mot_drive_descriptions(wb) -> dict[str, dict[str, str]]:
    """Build lookup map (exact tag & numeric sheet prefix) -> {tag, description, kind} from visible MOT sheet."""
    out: dict[str, dict[str, str]] = {}
    if "MOT" not in wb.sheetnames:
        return out
    ws = wb["MOT"]
    if getattr(ws, "sheet_state", "visible") != "visible":
        return out
    rows = list(ws.iter_rows(min_row=1, max_row=400, max_col=10, values_only=True))
    header_idx: int | None = None
    cols: dict[str, int] = {}
    for i, r in enumerate(rows[:6]):
        vals = [_norm_cell(c).upper() for c in r]
        if "NOMBRE" in vals and any("DESCRIP" in h for h in vals):
            header_idx = i
            for ci, h in enumerate(vals):
                if h in ("NÚMERO", "NUMERO"):
                    cols["num"] = ci
                elif h == "NOMBRE":
                    cols["nombre"] = ci
                elif "DESCRIP" in h:
                    cols["desc"] = ci
                elif h == "TAG":
                    cols["tag"] = ci
                elif "PD/VAR" in h or h == "TIPO":
                    cols["kind"] = ci
            break
    if header_idx is None:
        return out
    for r in rows[header_idx + 1 :]:
        if not r:
            continue
        num = _norm_cell(r[cols["num"]]) if "num" in cols and cols["num"] < len(r) else ""
        nombre = _norm_cell(r[cols["nombre"]]) if cols["nombre"] < len(r) else ""
        desc = _norm_cell(r[cols["desc"]]) if cols["desc"] < len(r) else ""
        raw_tag = _norm_cell(r[cols["tag"]]) if "tag" in cols and cols["tag"] < len(r) else ""
        kind = _norm_cell(r[cols["kind"]]).upper() if "kind" in cols and cols["kind"] < len(r) else ""
        if not nombre or not desc:
            continue
        plc_ref = format_element_plc_ref("MOT", num, raw_tag)
        entry = {"tag": nombre, "description": desc, "kind": kind, "plc_ref": plc_ref}
        out[nombre.upper()] = entry
        pref = _leading_num_prefix(nombre)
        if pref and (pref not in out or kind in ("VAR", "SERVO")):
            out[pref] = entry
    return out


def _classify_network_drive(equipo: str, fabricante: str, referencia: str) -> tuple[str, str, str] | None:
    """Return (category, vendor, model) if row describes a Servo or VFD, else None."""
    eq_up = (equipo or "").upper()
    fab_up = (fabricante or "").upper()
    ref_up = (referencia or "").upper()

    is_servo = any(k in eq_up for k in ("SERVO", "S200", "S210", "S120", "V90", "SERVODRIVER"))
    is_vfd = any(k in eq_up for k in ("VARIADOR", "INVERTER", "MOTEC", "G120", "MX2", "I550", "MS300", "MOVITRAC", "VFD"))
    if not (is_servo or is_vfd):
        return None

    cat = "servo" if is_servo else "vfd"

    if "LENZE" in fab_up or "I55" in ref_up or "MOTEC" in eq_up:
        vendor = "lenze"
    elif "OMRON" in fab_up or "MX2" in eq_up or "3G3" in ref_up or "R88D" in ref_up:
        vendor = "omron"
    elif "SIEMENS" in fab_up or "6SL" in ref_up or "6SE" in ref_up:
        vendor = "siemens"
    else:
        vendor = "siemens"

    model = ""
    for token, label in (
        ("S200", "S200"),
        ("S210", "S210"),
        ("S120", "S120"),
        ("V90", "V90"),
        ("G120C", "G120C"),
        ("G120", "G120"),
        ("MOTEC", "Motec"),
        ("I550", "i550"),
        ("MX2", "MX2"),
        ("1S", "1S"),
        ("G5", "G5"),
        ("MS300", "MS300"),
        ("MOVITRAC", "MOVITRAC"),
    ):
        if token in eq_up or token in ref_up:
            model = label
            break
    if not model and "I55 AM" in ref_up:
        model = "Motec"
    if not model and "I55AE" in ref_up:
        model = "i550"

    return cat, vendor, model


def _parse_network_drives(wb, mot_map: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """Extract Servos and VFDs from visible 'Red Ethernet', handling vertically merged Equipo/Fabricante cells."""
    if "Red Ethernet" not in wb.sheetnames:
        return []
    ws = wb["Red Ethernet"]
    if getattr(ws, "sheet_state", "visible") != "visible":
        return []

    found: list[dict[str, Any]] = []
    last_equipo = ""
    last_fab = ""

    for row in ws.iter_rows(min_row=2, max_row=150, max_col=12, values_only=True):
        vals = [_norm_cell(c) for c in row]
        if not any(vals[:11]):
            last_equipo = ""
            last_fab = ""
            continue
        port = vals[0]
        ip_raw = vals[2]
        equipo = vals[5]
        fabricante = vals[6]
        referencia = vals[7]
        tag = vals[10] if len(vals) > 10 else ""

        # Stop before IP range legend table
        joined_up = f"{vals[0]} {vals[1]} {ip_raw} {equipo}".upper()
        if "RANGO DIRECCIONES" in joined_up or "MASCÁRA DE RED" in joined_up or "MÁSCARA DE RED" in joined_up:
            break

        if equipo:
            last_equipo = equipo
            last_fab = fabricante
        elif port:
            # New switch port row without equipo resets carried-forward merged group
            last_equipo = ""
            last_fab = ""

        ip_m = IPV4_RE.search(ip_raw)
        ip = ip_m.group(1) if ip_m else ""
        if not (tag or ip or referencia):
            continue

        eff_equipo = equipo or last_equipo
        eff_fab = fabricante or last_fab
        # Continuation rows only inherit merged cells if they carry an IP or reference
        if not equipo and not (ip or referencia):
            continue

        classified = _classify_network_drive(eff_equipo, eff_fab, referencia)
        if classified is None:
            continue
        cat, vendor, model = classified
        if not tag:
            continue

        mot_info = mot_map.get(tag.upper()) or mot_map.get(_leading_num_prefix(tag))
        if mot_info and mot_info.get("description"):
            name = f"{mot_info['tag']} — {mot_info['description']}"
        else:
            name = f"{eff_equipo} {tag}".strip()

        found.append(
            {
                "tag": tag,
                "plc_ref": (mot_info or {}).get("plc_ref", ""),
                "name": name[:200],
                "drive_category": cat,
                "vendor": vendor,
                "model": model,
                "reference": referencia[:200],
                "ip_address": ip,
            }
        )

    return found


def _merge_drives(
    sheet_drives: list[dict[str, Any]],
    net_drives: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge visible sheet drives with Red Ethernet drives, backfilling IPs without duplicating."""
    merged = [dict(d) for d in sheet_drives]
    by_tag = {d["tag"].upper(): d for d in merged}
    by_prefix_cat: dict[tuple[str, str], dict[str, Any]] = {}
    for d in merged:
        pref = _leading_num_prefix(d["tag"])
        if pref:
            by_prefix_cat[(pref, d["drive_category"])] = d

    for nd in net_drives:
        tag_up = nd["tag"].upper()
        pref = _leading_num_prefix(nd["tag"])
        existing = by_tag.get(tag_up) or (by_prefix_cat.get((pref, nd["drive_category"])) if pref else None)
        if existing is not None:
            if not existing.get("ip_address") and nd.get("ip_address"):
                existing["ip_address"] = nd["ip_address"]
            if not existing.get("plc_ref") and nd.get("plc_ref"):
                existing["plc_ref"] = nd["plc_ref"]
            if not existing.get("reference") and nd.get("reference"):
                existing["reference"] = nd["reference"]
            if not existing.get("model") and nd.get("model"):
                existing["model"] = nd["model"]
            continue
        merged.append(nd)
        by_tag[tag_up] = nd
        if pref:
            by_prefix_cat[(pref, nd["drive_category"])] = nd

    return merged


def _parse_drives_sheets(wb) -> list[dict[str, Any]]:
    sheet_specs = [
        ("Servos SIEMENS", "servo", "siemens"),
        ("Servos OMRON", "servo", "omron"),
        ("Variadores SIEMENS", "vfd", "siemens"),
        ("Variadores OMRON", "vfd", "omron"),
        ("Variadores LENZE", "vfd", "lenze"),
    ]
    drives: list[dict[str, Any]] = []
    for sh_name, cat, ven in sheet_specs:
        if sh_name not in wb.sheetnames:
            continue
        ws = wb[sh_name]
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue
        rows = list(ws.iter_rows(min_row=1, max_row=40, max_col=16, values_only=True))
        if not rows:
            continue
        header_idx = None
        cols: dict[str, int] = {}
        for i, r in enumerate(rows[:6]):
            vals = [_norm_cell(c).upper() for c in r]
            if "TAG" in vals:
                header_idx = i
                for ci, h in enumerate(vals):
                    if h == "TAG":
                        cols["tag"] = ci
                    elif "MODELO" in h:
                        cols["model"] = ci
                    elif "REFERENCIA" in h:
                        cols["ref"] = ci
                    elif "DESCRIP" in h:
                        cols["desc"] = ci
                break
        if header_idx is None:
            continue
        for r in rows[header_idx + 1 :]:
            vals = [_norm_cell(c) for c in r]
            if not any(vals):
                continue
            tag = vals[cols["tag"]] if cols.get("tag") is not None and cols["tag"] < len(vals) else ""
            if not tag or tag.upper() in ("G120C", "MX2", "I550", "S200", "CONFIGURACIÓN DATOS MOTOR", "PARÁMETRO"):
                break
            model = vals[cols["model"]] if cols.get("model") is not None and cols["model"] < len(vals) else ""
            ref = vals[cols["ref"]] if cols.get("ref") is not None and cols["ref"] < len(vals) else ""
            desc = vals[cols["desc"]] if cols.get("desc") is not None and cols["desc"] < len(vals) else ""
            if not (model or ref or desc):
                continue
            drives.append(
                {
                    "tag": tag,
                    "name": desc or f"{cat.upper()} {tag}",
                    "drive_category": cat,
                    "vendor": ven,
                    "model": model,
                    "reference": ref,
                }
            )
    return drives


INTRA_MAPEO_RE = re.compile(r"DET\s*:=\s*([^,)]+)")


def _make_unique_tag(raw_tag: str, fallback: str, seen_tags: set[str]) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]+", "_", (raw_tag or "").strip()).strip("_")
    base = clean or fallback
    tag = base
    dup_n = 2
    while tag in seen_tags:
        tag = f"{base}_{dup_n}"
        dup_n += 1
    seen_tags.add(tag)
    return tag


def _parse_io_intra_sheet(
    wb,
    vendor: str,
    seen_tags: set[str],
    include_io_intra: bool,
) -> tuple[dict[str, dict[str, str]], list[dict[str, Any]], int, int, int]:
    """Parse visible PS3 'IO INTRA' sheet.

    Returns (io_intra_index, io_intra_signals, io_intra_count, conveylinx_count, iolink_count).
    """
    io_intra_index: dict[str, dict[str, str]] = {}
    signals: list[dict[str, Any]] = []
    io_intra_count = 0
    conveylinx_count = 0
    iolink_count = 0

    if "IO INTRA" not in wb.sheetnames:
        return io_intra_index, signals, 0, 0, 0
    ws = wb["IO INTRA"]
    if getattr(ws, "sheet_state", "visible") != "visible":
        return io_intra_index, signals, 0, 0, 0

    rows = list(ws.iter_rows(min_row=1, max_row=1500, max_col=14, values_only=True))
    header_idx: int | None = None
    cols: dict[str, int] = {}
    for i, r in enumerate(rows[:6]):
        vals = [_norm_cell(c).upper() for c in r]
        if "TAG" in vals and ("DIR IN" in vals or "BYTE INICIO" in vals):
            header_idx = i
            for ci, h in enumerate(vals):
                if h == "TAG":
                    cols["tag"] = ci
                elif h == "ZONA":
                    cols["zona"] = ci
                elif h == "BYTE INICIO":
                    cols["byte_start"] = ci
                elif h == "BYTE FINAL":
                    cols["byte_end"] = ci
                elif h == "EXISTE":
                    cols["existe"] = ci
                elif h == "TAG IN":
                    cols["tag_in"] = ci
                elif h == "ST IN":
                    cols["st_in"] = ci
                elif h == "DIR IN":
                    cols["dir_in"] = ci
                elif h == "TAG OUT":
                    cols["tag_out"] = ci
                elif h == "ST OUT":
                    cols["st_out"] = ci
                elif h == "DIR OUT":
                    cols["dir_out"] = ci
            break

    if header_idx is None:
        return io_intra_index, signals, 0, 0, 0

    def _classify_st(st_val: str) -> str:
        up = st_val.upper()
        if "CMT" in up or "CYX" in up:
            return "CONVEYLINX"
        if "_MS_" in up or "_ES_" in up or "_ESA_" in up:
            return "IOLINK"
        return "HARDWIRED"

    for r in rows[header_idx + 1 :]:
        if not r:
            continue

        def _ci(k: str) -> str:
            idx = cols.get(k)
            return _norm_cell(r[idx]) if idx is not None and idx < len(r) else ""

        mod_tag = _ci("tag")
        if not mod_tag:
            continue
        existe = _ci("existe").upper()
        if existe and existe not in ("SI", "SÍ", "TRUE", "1"):
            continue

        zona = _ci("zona")
        byte_start = _ci("byte_start")
        byte_end = _ci("byte_end")
        tag_in = _ci("tag_in")
        st_in = _ci("st_in")
        dir_in = _ci("dir_in")
        tag_out = _ci("tag_out")
        st_out = _ci("st_out")
        dir_out = _ci("dir_out")

        info = {
            "zona": zona,
            "byte_start": byte_start,
            "byte_end": byte_end,
            "dir_in": dir_in,
            "dir_out": dir_out,
            "st_in": st_in,
            "st_out": st_out,
        }
        for k in _norm_tag_keys(mod_tag):
            io_intra_index[k] = info
        io_intra_count += 1

        if not include_io_intra:
            continue

        bus_type = _classify_st(st_in or st_out)
        byte_range = f"B{byte_start}-{byte_end}" if byte_start and byte_end else byte_start

        if tag_in or dir_in:
            sig_tag = _make_unique_tag(tag_in or f"{mod_tag}_IN", f"INTRA_IN_{io_intra_count:03d}", seen_tags)
            if bus_type == "CONVEYLINX":
                conveylinx_count += 1
            elif bus_type == "IOLINK":
                iolink_count += 1
            signals.append(
                {
                    "tag": sig_tag,
                    "address": _format_plc_addr(dir_in, vendor) if dir_in else mod_tag,
                    "io_type": "DI",
                    "data_type": "WORD",
                    "description": f"Módulo IO INTRA {mod_tag} IN ({st_in or byte_range})".strip(),
                    "cabinet": zona,
                    "module": mod_tag,
                    "channel": byte_range,
                    "wire_number": mod_tag,
                    "normal_state": "NO",
                    "plc_vendor": vendor,
                    "bus_type": bus_type,
                    "bus_master": f"{mod_tag} ({dir_in})" if dir_in else mod_tag,
                    "bus_node_address": byte_range,
                    "bus_port_bit": "IN",
                    "device_model": st_in,
                    "raw_min": 0.0,
                    "raw_max": default_raw_max(vendor),
                    "eng_min": 0.0,
                    "eng_max": 100.0,
                    "eng_unit": "",
                    "check_status": "PENDING",
                }
            )

        if tag_out or dir_out:
            sig_tag = _make_unique_tag(tag_out or f"{mod_tag}_OUT", f"INTRA_OUT_{io_intra_count:03d}", seen_tags)
            if bus_type == "CONVEYLINX":
                conveylinx_count += 1
            elif bus_type == "IOLINK":
                iolink_count += 1
            signals.append(
                {
                    "tag": sig_tag,
                    "address": _format_plc_addr(dir_out, vendor) if dir_out else mod_tag,
                    "io_type": "DO",
                    "data_type": "WORD",
                    "description": f"Módulo IO INTRA {mod_tag} OUT ({st_out or byte_range})".strip(),
                    "cabinet": zona,
                    "module": mod_tag,
                    "channel": byte_range,
                    "wire_number": mod_tag,
                    "normal_state": "NO",
                    "plc_vendor": vendor,
                    "bus_type": bus_type,
                    "bus_master": f"{mod_tag} ({dir_out})" if dir_out else mod_tag,
                    "bus_node_address": byte_range,
                    "bus_port_bit": "OUT",
                    "device_model": st_out,
                    "raw_min": 0.0,
                    "raw_max": default_raw_max(vendor),
                    "eng_min": 0.0,
                    "eng_max": 100.0,
                    "eng_unit": "",
                    "check_status": "PENDING",
                }
            )

    return io_intra_index, signals, io_intra_count, conveylinx_count, iolink_count


def _parse_intralogistics_sheets(
    wb,
    vendor: str,
    iolink_master_tags: set[str],
    io_intra_index: dict[str, dict[str, str]],
    seen_tags: set[str],
    include_intralogistics: bool,
) -> tuple[list[dict[str, Any]], int, int, int, int]:
    """Parse visible PS3 intralogistics DETECTORES (DI) and MOTORES (DO) sheets.

    Returns (signals, det_count, mot_intra_count, iolink_count, conveylinx_count).
    """
    signals: list[dict[str, Any]] = []
    det_count = 0
    mot_intra_count = 0
    iolink_count = 0
    conveylinx_count = 0

    def _classify_ctrl(control: str, tipo_control: str) -> str:
        tc = tipo_control.upper()
        if tc in ("CMT", "CYX"):
            return "CONVEYLINX"
        if tc in ("MS", "ES", "ESA"):
            return "IOLINK"
        if any(k in iolink_master_tags for k in _norm_tag_keys(control)):
            return "IOLINK"
        return "HARDWIRED"

    def _lookup_io_intra(control: str) -> dict[str, str] | None:
        for k in _norm_tag_keys(control):
            if k in io_intra_index:
                return io_intra_index[k]
        return None

    if "DETECTORES" in wb.sheetnames:
        ws = wb["DETECTORES"]
        if getattr(ws, "sheet_state", "visible") == "visible":
            header_idx: int | None = None
            cols: dict[str, int] = {}
            rows = list(ws.iter_rows(min_row=1, max_row=2500, max_col=12, values_only=True))
            for i, r in enumerate(rows[:10]):
                vals = [_norm_cell(c).upper() for c in r]
                if "NOMBRE" in vals and ("CONTROL" in vals or "TIPO CONTROL" in vals):
                    header_idx = i
                    for ci, h in enumerate(vals):
                        if h == "INDICE" or h == "ÍNDICE":
                            cols["indice"] = ci
                        elif h == "NOMBRE":
                            cols["nombre"] = ci
                        elif h == "ZONA":
                            cols["zona"] = ci
                        elif h == "TIPO":
                            cols["tipo"] = ci
                        elif h == "CONTROL":
                            cols["control"] = ci
                        elif h == "TIPO CONTROL":
                            cols["tipo_control"] = ci
                        elif h == "POS CONTROL":
                            cols["pos_control"] = ci
                        elif h == "NIVEL ALTO":
                            cols["nivel_alto"] = ci
                        elif h == "MAPEO DB":
                            cols["mapeo_db"] = ci
                    break
            if header_idx is not None:
                seq = 0
                for r in rows[header_idx + 1 :]:
                    if not r:
                        continue
                    def _c(k: str) -> str:
                        idx = cols.get(k)
                        return _norm_cell(r[idx]) if idx is not None and idx < len(r) else ""

                    nombre = _c("nombre")
                    control = _c("control")
                    if not nombre:
                        continue
                    det_count += 1
                    if not include_intralogistics:
                        continue
                    seq += 1
                    zona = _c("zona")
                    tipo = _c("tipo")
                    tipo_control = _c("tipo_control")
                    pos_control = _c("pos_control")
                    nivel_alto = _c("nivel_alto")
                    mapeo_db = _c("mapeo_db")
                    indice = _c("indice") or nombre

                    m_db = INTRA_MAPEO_RE.search(mapeo_db)
                    if m_db:
                        address = m_db.group(1).strip()
                    elif control and pos_control:
                        address = f"{control}.{pos_control}"
                    else:
                        address = control or nombre

                    tag = _make_unique_tag(nombre, f"DET_{seq:03d}", seen_tags)
                    bus_type = _classify_ctrl(control, tipo_control)
                    if bus_type == "IOLINK":
                        iolink_count += 1
                    elif bus_type == "CONVEYLINX":
                        conveylinx_count += 1
                    intra_info = _lookup_io_intra(control)
                    bus_master = ""
                    if bus_type != "HARDWIRED":
                        if intra_info and intra_info.get("dir_in"):
                            bus_master = f"{control} ({intra_info['dir_in']})"
                        else:
                            bus_master = control
                    device_model = f"ConveyLinx {tipo_control}" if bus_type == "CONVEYLINX" and tipo_control else tipo_control
                    if nivel_alto.upper() in ("FALSE", "0", "NC"):
                        normal_state = "NC"
                    else:
                        normal_state = _infer_normal_state(nombre, tipo, "DI")

                    signals.append(
                        {
                            "tag": tag,
                            "address": address[:120],
                            "io_type": "DI",
                            "data_type": "BOOL",
                            "description": f"{nombre} ({tipo})" if tipo else nombre,
                            "cabinet": zona,
                            "module": control,
                            "channel": pos_control,
                            "wire_number": indice,
                            "normal_state": normal_state,
                            "plc_vendor": vendor,
                            "bus_type": bus_type,
                            "bus_master": bus_master,
                            "bus_node_address": pos_control if bus_type != "HARDWIRED" else "",
                            "bus_port_bit": pos_control if bus_type != "HARDWIRED" else "",
                            "device_model": device_model,
                            "raw_min": 0.0,
                            "raw_max": default_raw_max(vendor),
                            "eng_min": 0.0,
                            "eng_max": 100.0,
                            "eng_unit": "",
                            "check_status": "PENDING",
                        }
                    )

    if "MOTORES" in wb.sheetnames:
        ws = wb["MOTORES"]
        if getattr(ws, "sheet_state", "visible") == "visible":
            header_idx = None
            cols = {}
            rows = list(ws.iter_rows(min_row=1, max_row=2500, max_col=12, values_only=True))
            for i, r in enumerate(rows[:10]):
                vals = [_norm_cell(c).upper() for c in r]
                if "NOMBRE" in vals and ("CONTROL" in vals or "TIPO CONTROL" in vals):
                    header_idx = i
                    for ci, h in enumerate(vals):
                        if h in ("INDICE", "ÍNDICE"):
                            cols["indice"] = ci
                        elif h == "NOMBRE":
                            cols["nombre"] = ci
                        elif h in ("POSICIÓN", "POSICION"):
                            cols["posicion"] = ci
                        elif h == "TIPO":
                            cols["tipo"] = ci
                        elif h == "CONTROL":
                            cols["control"] = ci
                        elif h == "TIPO CONTROL":
                            cols["tipo_control"] = ci
                        elif h == "POS CONTROL":
                            cols["pos_control"] = ci
                        elif h == "TIPO MOTOR":
                            cols["tipo_motor"] = ci
                    break
            if header_idx is not None:
                seq = 0
                for r in rows[header_idx + 1 :]:
                    if not r:
                        continue
                    def _cm(k: str) -> str:
                        idx = cols.get(k)
                        return _norm_cell(r[idx]) if idx is not None and idx < len(r) else ""

                    nombre = _cm("nombre")
                    control = _cm("control")
                    if not nombre:
                        continue
                    mot_intra_count += 1
                    if not include_intralogistics:
                        continue
                    seq += 1
                    posicion = _cm("posicion")
                    tipo = _cm("tipo")
                    tipo_control = _cm("tipo_control")
                    pos_control = _cm("pos_control")
                    tipo_motor = _cm("tipo_motor")
                    indice = _cm("indice") or nombre

                    if control and pos_control:
                        address = f"{control}.{pos_control}"
                    else:
                        address = control or nombre

                    tag = _make_unique_tag(nombre, f"MOT_{seq:03d}", seen_tags)
                    bus_type = _classify_ctrl(control, tipo_control)
                    if bus_type == "IOLINK":
                        iolink_count += 1
                    elif bus_type == "CONVEYLINX":
                        conveylinx_count += 1
                    intra_info = _lookup_io_intra(control)
                    bus_master = ""
                    if bus_type != "HARDWIRED":
                        if intra_info and intra_info.get("dir_out"):
                            bus_master = f"{control} ({intra_info['dir_out']})"
                        else:
                            bus_master = control
                    desc_detail = tipo_motor or tipo
                    device_model = tipo_motor or (f"ConveyLinx {tipo_control}" if bus_type == "CONVEYLINX" and tipo_control else tipo_control)

                    signals.append(
                        {
                            "tag": tag,
                            "address": address[:120],
                            "io_type": "DO",
                            "data_type": "BOOL",
                            "description": f"{nombre} ({desc_detail})" if desc_detail else nombre,
                            "cabinet": posicion,
                            "module": control,
                            "channel": pos_control,
                            "wire_number": indice,
                            "normal_state": "NO",
                            "plc_vendor": vendor,
                            "bus_type": bus_type,
                            "bus_master": bus_master,
                            "bus_node_address": pos_control if bus_type != "HARDWIRED" else "",
                            "bus_port_bit": pos_control if bus_type != "HARDWIRED" else "",
                            "device_model": device_model,
                            "raw_min": 0.0,
                            "raw_max": default_raw_max(vendor),
                            "eng_min": 0.0,
                            "eng_max": 100.0,
                            "eng_unit": "",
                            "check_status": "PENDING",
                        }
                    )

    return signals, det_count, mot_intra_count, iolink_count, conveylinx_count


def _norm_header(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text).strip().upper()


def _merge_element_test(old: bool | None, new: bool | None) -> bool | None:
    """Keep progress marked in the app when the original Excel cell is still blank."""
    if new is True:
        return True
    if old is True:
        return True
    if new is None:
        return old
    return new


def _element_test_flag(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().upper()
    if not text:
        return False
    if text in {"FALSE", "0", "NO", "NOK", "PENDIENTE", "PENDING", "-", "—"}:
        return False
    # TRUE, 1, OK, SI, X, DONE... and any other non-empty annotation count as done.
    return True


def _element_type_for_sheet(sheet_name: str) -> str:
    up = _norm_header(sheet_name)
    if up in {"ZONA", "ROBOT", "MOT", "EV", "PUERTA"}:
        return up
    if up.startswith("PTO"):
        return "PTO"
    if up.startswith("PRODUCTO"):
        return "PRODUCTO"
    if up.startswith("PALLET"):
        return "PALLET"
    return ""


def _parse_element_header(row: tuple[Any, ...]) -> dict[str, int] | None:
    headers = [_norm_header(c) for c in row]
    mapping: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if h in {"NUMERO", "N", "Nº", "N."} or h.startswith("NUMERO"):
            mapping.setdefault("number", idx)
        elif h == "NOMBRE":
            mapping.setdefault("name", idx)
        elif h in {"DESCRIPCION", "DESCRIPCIÓN"}:
            mapping.setdefault("description", idx)
        elif h.startswith("TAG") and "SIEMENS" not in h and "OMRON" not in h:
            mapping.setdefault("tag", idx)
        elif h == "ZONA":
            mapping.setdefault("zone", idx)
        elif h in {"PROG. PLC", "PROG PLC"}:
            mapping.setdefault("program", idx)
        elif h == "TEST I/O":
            mapping.setdefault("test_io", idx)
        elif h in {"TEST PROG.", "TEST PROG"}:
            mapping.setdefault("test_prog", idx)
        elif h == "TEST HMI":
            mapping.setdefault("test_hmi", idx)
    if not all(k in mapping for k in ("number", "name", "description")):
        return None
    if not any(k in mapping for k in ("tag", "test_io", "test_prog", "test_hmi")):
        return None
    return mapping


def _cell_text(row: tuple[Any, ...], idx: int | None) -> str:
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    value = row[idx]
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _parse_element_number(value: str) -> str:
    text = (value or "").strip()
    if re.fullmatch(r"\d+", text):
        return str(int(text))
    return ""


def _parse_element_sheets(wb) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read element inventory sheets (ZONA, ROBOT, MOT, EV, PUERTA, PTO*, PRODUCTO*, PALLET*).

    These sheets contain one or more blocks, each with its own header row. Rows
    with a numeric NÚMERO and a NOMBRE/DESCRIPCIÓN are actual elements; blank
    slots, footer tag rows and bit/alarm tables are ignored.
    """
    elements: dict[tuple[str, str, str], dict[str, Any]] = {}
    for ws in wb.worksheets:
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue
        sheet_name = str(ws.title)
        element_type = _element_type_for_sheet(sheet_name)
        if not element_type:
            continue
        current_map: dict[str, int] | None = None
        for row in ws.iter_rows(values_only=True):
            header_map = _parse_element_header(row)
            if header_map is not None:
                current_map = header_map
                continue
            if current_map is None:
                continue
            number = _parse_element_number(_cell_text(row, current_map.get("number")))
            if not number:
                continue
            name = _cell_text(row, current_map.get("name"))
            description = _cell_text(row, current_map.get("description"))
            if not name and not description:
                continue
            tag = _cell_text(row, current_map.get("tag"))
            group = re.sub(r"[\{\[].*$", "", tag).strip() if tag else ""
            if not group:
                group = element_type
            zone = _cell_text(row, current_map.get("zone"))
            program_ref = _cell_text(row, current_map.get("program"))
            key = (sheet_name, group, number)
            elements[key] = {
                "element_type": element_type,
                "element_group": group,
                "number": number,
                "name": name,
                "description": description,
                "hmi_tag": tag,
                "zone": zone,
                "program_ref": program_ref,
                "source_sheet": sheet_name,
                "test_io": _element_test_flag(row[current_map["test_io"]] if current_map["test_io"] < len(row) else None)
                if "test_io" in current_map
                else None,
                "test_prog": _element_test_flag(
                    row[current_map["test_prog"]] if current_map["test_prog"] < len(row) else None
                )
                if "test_prog" in current_map
                else None,
                "test_hmi": _element_test_flag(row[current_map["test_hmi"]] if current_map["test_hmi"] < len(row) else None)
                if "test_hmi" in current_map
                else None,
            }
    values = list(elements.values())
    by_type: dict[str, int] = {}
    for item in values:
        by_type[item["element_type"]] = by_type.get(item["element_type"], 0) + 1
    return values, {"total": len(values), "by_type": by_type}


def parse_resumen_workbook(
    filename: str,
    content: bytes,
    include_spares: bool = False,
    import_test_status: bool = False,
    include_intralogistics: bool = True,
    include_io_intra: bool = False,
) -> dict[str, Any]:
    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    try:
        net = _parse_red_ethernet(wb)
        vendor = (net["plc"] or {}).get("vendor", "siemens")
        asi_index = _parse_asi_index(wb)

        in_sigs, in_spares, in_asi = _parse_io_sheet(wb, "IN", vendor, asi_index, include_spares, import_test_status)
        out_sigs, out_spares, out_asi = _parse_io_sheet(wb, "OUT", vendor, asi_index, include_spares, import_test_status)

        seen_tags = {s["tag"] for s in in_sigs} | {s["tag"] for s in out_sigs}
        iolink_master_tags: set[str] = set()
        for m in net["iolink_masters"]:
            for k in _norm_tag_keys(m.get("tag", "")):
                iolink_master_tags.add(k)

        io_intra_index, io_intra_sigs, io_intra_count, io_intra_cyx_count, io_intra_iol_count = _parse_io_intra_sheet(
            wb=wb,
            vendor=vendor,
            seen_tags=seen_tags,
            include_io_intra=include_io_intra,
        )

        intra_sigs, det_count, mot_intra_count, intra_iol_count, intra_cyx_count = _parse_intralogistics_sheets(
            wb=wb,
            vendor=vendor,
            iolink_master_tags=iolink_master_tags,
            io_intra_index=io_intra_index,
            seen_tags=seen_tags,
            include_intralogistics=include_intralogistics,
        )

        ev_count, ev_all_items = _count_elements(wb, "EV", max_sample=400)
        ev_items = ev_all_items[:12]
        mot_count, mot_items = _count_elements(wb, "MOT")
        puerta_count, _puerta_items = _count_elements(wb, "PUERTA")
        sheet_drives = _parse_drives_sheets(wb)
        mot_map = _parse_mot_drive_descriptions(wb)
        net_drives = _parse_network_drives(wb, mot_map)
        drives_detected = _merge_drives(sheet_drives, net_drives)
        element_items, element_summary = _parse_element_sheets(wb)
        sheet_names = list(wb.sheetnames)
    finally:
        wb.close()

    all_signals = in_sigs + out_sigs + io_intra_sigs + intra_sigs
    io_iolink_count = sum(1 for s in in_sigs + out_sigs if s.get("bus_type") == "IOLINK")
    return {
        "filename": filename,
        "format": "psxxxx_resumen",
        "sheet_count": len(sheet_names),
        "plc_detected": net["plc"],
        "asi_gateways": net["asi_gateways"],
        "iolink_masters": net["iolink_masters"],
        "in_count": len(in_sigs),
        "out_count": len(out_sigs),
        "total_signals": len(all_signals),
        "spares_skipped": in_spares + out_spares,
        "asi_enriched": in_asi + out_asi,
        "iolink_enriched": io_iolink_count + io_intra_iol_count + intra_iol_count,
        "conveylinx_enriched": io_intra_cyx_count + intra_cyx_count,
        "elements_summary": {
            "ev": ev_count,
            "mot": mot_count,
            "puerta": puerta_count,
            "drives": len(drives_detected),
            "detectores": det_count,
            "motores_intra": mot_intra_count,
            "io_intra": io_intra_count,
            "total": element_summary["total"],
            "by_type": element_summary["by_type"],
        },
        "drives_detected": drives_detected,
        "network_devices_detected": net.get("network_devices", []),
        "ev_sample": ev_items,
        "ev_all": ev_all_items,
        "mot_sample": mot_items,
        "elements": element_items,
        "preview_signals": all_signals[:30],
        "signals": all_signals,
    }


async def commit_resumen_import(
    db: AsyncSession,
    project_id: int,
    filename: str,
    content: bytes,
    include_spares: bool = False,
    import_test_status: bool = False,
    update_plc_connection: bool = True,
    mode: str = "replace",
    include_intralogistics: bool = True,
    include_io_intra: bool = False,
) -> dict[str, Any]:
    parsed = parse_resumen_workbook(
        filename=filename,
        content=content,
        include_spares=include_spares,
        import_test_status=import_test_status,
        include_intralogistics=include_intralogistics,
        include_io_intra=include_io_intra,
    )
    signals_data = parsed["signals"]

    if mode == "replace":
        await db.execute(delete(Signal).where(Signal.project_id == project_id))
        await db.flush()

    existing_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    existing_by_tag = {s.tag: s for s in existing_res.scalars().all()}

    imported = 0
    updated = 0
    skipped = 0
    now = datetime.now(timezone.utc)

    for data in signals_data:
        tag = data["tag"]
        check_status = data.get("check_status", "PENDING")
        payload = {k: v for k, v in data.items() if k != "check_status"}
        existing = existing_by_tag.get(tag)
        if existing is not None:
            for k, v in payload.items():
                setattr(existing, k, v)
            if import_test_status and check_status == "OK":
                existing.check_status = "OK"
                existing.checked_at = now
            updated += 1
        else:
            sig = Signal(
                project_id=project_id,
                check_status=check_status,
                checked_at=now if check_status == "OK" else None,
                **payload,
            )
            db.add(sig)
            existing_by_tag[tag] = sig
            imported += 1

    plc_info = parsed["plc_detected"]
    if update_plc_connection and plc_info:
        conn_res = await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))
        conn = conn_res.scalars().first()
        if conn is not None:
            conn.host = plc_info["host"]
            conn.vendor = plc_info["vendor"]
            conn.port = plc_info["port"]
            conn.name = f"{plc_info['name']} ({plc_info['model']})"[:150]
        else:
            db.add(
                PLCConnection(
                    project_id=project_id,
                    name=f"{plc_info['name']} ({plc_info['model']})"[:150],
                    driver_type="mock",
                    vendor=plc_info["vendor"],
                    host=plc_info["host"],
                    port=plc_info["port"],
                    is_active=True,
                )
            )

    # Import detected Servos / VFDs (and backfill IP address on existing ones)
    drives_imported = 0
    existing_drv_res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id))
    existing_drv_by_tag = {d.tag: d for d in existing_drv_res.scalars().all()}
    for drv in parsed.get("drives_detected", []):
        existing = existing_drv_by_tag.get(drv["tag"])
        if existing is not None:
            if not existing.ip_address and drv.get("ip_address"):
                existing.ip_address = drv["ip_address"]
            if not existing.plc_ref and drv.get("plc_ref"):
                existing.plc_ref = drv["plc_ref"]
            continue
        db.add(DriveAsset(project_id=project_id, **drv))
        existing_drv_by_tag[drv["tag"]] = None  # type: ignore[assignment]
        drives_imported += 1

    # Import/update the element inventory and its PEM test flags.
    elements_imported = 0
    existing_el_res = await db.execute(select(ElementAsset).where(ElementAsset.project_id == project_id))
    existing_el_map = {
        (e.source_sheet, e.element_group, e.number): e for e in existing_el_res.scalars().all()
    }
    seen_el_keys: set[tuple[str, str, str]] = set()
    for item in parsed.get("elements", []):
        key = (item["source_sheet"], item["element_group"], item["number"])
        seen_el_keys.add(key)
        existing_el = existing_el_map.get(key)
        if existing_el is None:
            db.add(ElementAsset(project_id=project_id, **item))
        else:
            existing_el.element_type = item["element_type"]
            existing_el.name = item["name"]
            existing_el.description = item["description"]
            existing_el.hmi_tag = item["hmi_tag"]
            existing_el.zone = item["zone"]
            existing_el.program_ref = item["program_ref"]
            existing_el.test_io = _merge_element_test(existing_el.test_io, item["test_io"])
            existing_el.test_prog = _merge_element_test(existing_el.test_prog, item["test_prog"])
            existing_el.test_hmi = _merge_element_test(existing_el.test_hmi, item["test_hmi"])
    for key, existing_el in existing_el_map.items():
        if key not in seen_el_keys:
            await db.delete(existing_el)
    elements_imported = len(parsed.get("elements", []))

    # Import detected Network Devices (deduplicated by ip_address + tag)
    net_devices_imported = 0
    existing_nd_res = await db.execute(select(NetworkDevice).where(NetworkDevice.project_id == project_id))
    existing_nd_keys = {(d.ip_address.strip(), d.tag.strip().upper()) for d in existing_nd_res.scalars().all()}
    for nd in parsed.get("network_devices_detected", []):
        ip = (nd.get("ip_address") or "").strip()
        tag = (nd.get("tag") or ip).strip()
        key = (ip, tag.upper())
        if not ip or key in existing_nd_keys:
            continue
        db.add(NetworkDevice(project_id=project_id, **nd))
        existing_nd_keys.add(key)
        net_devices_imported += 1

    db.add(
        CheckEvent(
            project_id=project_id,
            signal_id=None,
            event_type="NOTE",
            message=(
                f"Importado libro {filename}: {imported} nuevas, {updated} actualizadas "
                f"({parsed['asi_enriched']} enriquecidas con ASi, {parsed.get('iolink_enriched', 0)} IO-Link, "
                f"{parsed.get('conveylinx_enriched', 0)} ConveyLinx, "
                f"{drives_imported} servos/variadores, {net_devices_imported} dispositivos de red, {elements_imported} elementos, {parsed['spares_skipped']} LIBRE omitidas)."
            ),
        )
    )
    await db.commit()

    # Auto-detect pneumatic actuators / EVs and pair with their end-of-stroke DI sensors
    actuators_added, _ = await sync_actuators_from_project(
        db,
        project_id,
        ev_hints=parsed.get("ev_all") or parsed.get("ev_sample", []),
    )

    total_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    total = len(total_res.scalars().all())

    return {
        "imported": imported,
        "updated": updated,
        "skipped": skipped,
        "spares_skipped": parsed["spares_skipped"],
        "total_project_signals": total,
        "asi_enriched": parsed["asi_enriched"],
        "iolink_enriched": parsed.get("iolink_enriched", 0),
        "conveylinx_enriched": parsed.get("conveylinx_enriched", 0),
        "drives_imported": drives_imported,
        "network_devices_imported": net_devices_imported,
        "actuators_added": actuators_added,
        "plc_detected": plc_info,
        "elements_imported": elements_imported,
        "elements_summary": parsed.get("elements_summary", {}),
    }
