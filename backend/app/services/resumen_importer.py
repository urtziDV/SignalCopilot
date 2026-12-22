import io
import re
from datetime import datetime, timezone
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CheckEvent, DriveAsset, PLCConnection, Signal
from app.services.analog_scaling import default_raw_max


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
    markers = {"RED ETHERNET", "IO PLC", "IO ASI-3", "IO ASI-5", "EV", "MOT"}
    return bool(name_set & markers)


def _parse_red_ethernet(wb) -> dict[str, Any]:
    if "Red Ethernet" not in wb.sheetnames:
        return {"plc": None, "asi_gateways": [], "devices": []}
    ws = wb["Red Ethernet"]
    devices: list[dict[str, Any]] = []
    plc_info: dict[str, Any] | None = None
    asi_gateways: list[dict[str, Any]] = []

    for row in ws.iter_rows(min_row=2, max_row=120, max_col=12, values_only=True):
        vals = [_norm_cell(c) for c in row]
        if not any(vals[:9]):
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
        devices.append(dev)

        eq_up = equipo.upper()
        fab_up = fabricante.upper()
        if plc_info is None and ip and ("PLC" in eq_up or "CPU" in eq_up):
            if any(k in fab_up or k in eq_up for k in ("ROCKWELL", "ALLEN-BRADLEY", "ALLEN BRADLEY", "COMPACTLOGIX", "CONTROLLOGIX")) or fab_up == "AB":
                vendor = "rockwell"
            elif "OMRON" in fab_up:
                vendor = "omron"
            else:
                vendor = "siemens"
            plc_info = {
                "host": ip,
                "vendor": vendor,
                "model": referencia or equipo,
                "name": equipo,
                "tag": tag,
                "port": 102 if vendor == "siemens" else 44818,
            }
        if "ASI" in eq_up or "AS-I" in eq_up:
            asi_gateways.append(dev)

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

    return {
        "plc": plc_info,
        "asi_gateways": asi_gateways,
        "devices": devices[:40],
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
            items.append({"num": num, "name": nombre, "description": desc, "tag": tag})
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
                "normal_state": normal_state,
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


def parse_resumen_workbook(
    filename: str,
    content: bytes,
    include_spares: bool = False,
    import_test_status: bool = False,
) -> dict[str, Any]:
    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    try:
        net = _parse_red_ethernet(wb)
        vendor = (net["plc"] or {}).get("vendor", "siemens")
        asi_index = _parse_asi_index(wb)

        in_sigs, in_spares, in_asi = _parse_io_sheet(wb, "IN", vendor, asi_index, include_spares, import_test_status)
        out_sigs, out_spares, out_asi = _parse_io_sheet(wb, "OUT", vendor, asi_index, include_spares, import_test_status)

        ev_count, ev_items = _count_elements(wb, "EV")
        mot_count, mot_items = _count_elements(wb, "MOT")
        puerta_count, _puerta_items = _count_elements(wb, "PUERTA")
        drives_detected = _parse_drives_sheets(wb)
        sheet_names = list(wb.sheetnames)
    finally:
        wb.close()

    all_signals = in_sigs + out_sigs
    return {
        "filename": filename,
        "format": "psxxxx_resumen",
        "sheet_count": len(sheet_names),
        "plc_detected": net["plc"],
        "asi_gateways": net["asi_gateways"],
        "in_count": len(in_sigs),
        "out_count": len(out_sigs),
        "total_signals": len(all_signals),
        "spares_skipped": in_spares + out_spares,
        "asi_enriched": in_asi + out_asi,
        "elements_summary": {
            "ev": ev_count,
            "mot": mot_count,
            "puerta": puerta_count,
            "drives": len(drives_detected),
        },
        "drives_detected": drives_detected,
        "ev_sample": ev_items,
        "mot_sample": mot_items,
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
) -> dict[str, Any]:
    parsed = parse_resumen_workbook(
        filename=filename,
        content=content,
        include_spares=include_spares,
        import_test_status=import_test_status,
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

    # Import detected Servos / VFDs if not already present by tag
    drives_imported = 0
    existing_drv_res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id))
    existing_drv_tags = {d.tag for d in existing_drv_res.scalars().all()}
    for drv in parsed.get("drives_detected", []):
        if drv["tag"] in existing_drv_tags:
            continue
        db.add(DriveAsset(project_id=project_id, **drv))
        existing_drv_tags.add(drv["tag"])
        drives_imported += 1

    db.add(
        CheckEvent(
            project_id=project_id,
            signal_id=None,
            event_type="NOTE",
            message=(
                f"Importado libro {filename}: {imported} nuevas, {updated} actualizadas "
                f"({parsed['asi_enriched']} enriquecidas con ASi, {drives_imported} servos/variadores, "
                f"{parsed['spares_skipped']} LIBRE omitidas)."
            ),
        )
    )
    await db.commit()

    total_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    total = len(total_res.scalars().all())

    return {
        "imported": imported,
        "updated": updated,
        "skipped": skipped,
        "spares_skipped": parsed["spares_skipped"],
        "total_project_signals": total,
        "asi_enriched": parsed["asi_enriched"],
        "drives_imported": drives_imported,
        "plc_detected": plc_info,
        "elements_summary": parsed["elements_summary"],
    }
