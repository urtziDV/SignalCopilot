import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.db.models import CheckEvent, Project, Signal
from app.services.drives import get_drive_playbook


STATUS_LABELS = {
    "PENDING": "PENDIENTE",
    "OK": "OK",
    "NOK": "NOK",
    "CROSSED": "CRUCE",
}

STATUS_FILLS = {
    "OK": PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
    "NOK": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
    "CROSSED": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
    "PENDING": PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid"),
}


def _cross_with_address(tag: str | None, address_by_tag: dict[str, str]) -> str:
    if not tag:
        return ""
    address = address_by_tag.get(tag)
    return f"{tag} ({address})" if address else tag


def _drive_wiring_progress(drive: Any) -> tuple[int, int]:
    playbook = get_drive_playbook(
        getattr(drive, "drive_category", "vfd") or "vfd",
        getattr(drive, "vendor", "siemens") or "siemens",
        getattr(drive, "model", "") or "",
    )
    steps = playbook.get("wiring_steps") or []
    try:
        checklist = json.loads(getattr(drive, "checklist_json", "{}") or "{}")
    except (TypeError, ValueError):
        checklist = {}
    if not isinstance(checklist, dict):
        checklist = {}
    done = sum(1 for step in steps if checklist.get(str(step.get("id") or "")))
    return done, len(steps)


def _drive_commissioning_label(drive: Any) -> str:
    status = getattr(drive, "commissioning_status", "PENDING") or "PENDING"
    return {
        "TUNED": "TUNED",
        "WIRING_OK": "WIRING_OK",
        "FAULT": "FALLO",
        "PENDING": "PENDIENTE",
    }.get(status, status)


def compute_project_summary(
    project: Project,
    signals: list[Signal],
    events: list[CheckEvent],
) -> dict[str, Any]:
    total = len(signals)
    address_by_tag = {s.tag: s.address for s in signals}
    ok_count = sum(1 for s in signals if s.check_status == "OK")
    nok_count = sum(1 for s in signals if s.check_status == "NOK")
    crossed_count = sum(1 for s in signals if s.check_status == "CROSSED")
    pending_count = sum(1 for s in signals if s.check_status == "PENDING")
    checked = ok_count + nok_count + crossed_count
    progress_pct = round((checked / total) * 100.0, 1) if total > 0 else 0.0

    by_type: dict[str, dict[str, Any]] = {}
    for io_t in ("DI", "DO", "AI", "AO"):
        sub = [s for s in signals if s.io_type == io_t]
        t_tot = len(sub)
        t_ok = sum(1 for s in sub if s.check_status == "OK")
        t_nok = sum(1 for s in sub if s.check_status == "NOK")
        t_cr = sum(1 for s in sub if s.check_status == "CROSSED")
        t_pen = sum(1 for s in sub if s.check_status == "PENDING")
        t_chk = t_ok + t_nok + t_cr
        by_type[io_t] = {
            "total": t_tot,
            "ok": t_ok,
            "nok": t_nok,
            "crossed": t_cr,
            "pending": t_pen,
            "progress_pct": round((t_chk / t_tot) * 100.0, 1) if t_tot > 0 else 0.0,
        }

    punch_list = [
        {
            "signal_id": s.id,
            "tag": s.tag,
            "address": s.address,
            "io_type": s.io_type,
            "cabinet": s.cabinet,
            "module": s.module,
            "channel": s.channel,
            "wire_number": s.wire_number,
            "check_status": s.check_status,
            "crossed_with_tag": s.crossed_with_tag,
            "crossed_with_address": address_by_tag.get(s.crossed_with_tag) if s.crossed_with_tag else None,
            "notes": s.notes,
            "photo_path": s.photo_path,
            "checked_at": s.checked_at.isoformat() if s.checked_at else None,
        }
        for s in signals
        if s.check_status in ("NOK", "CROSSED")
    ]

    analog_summary = [
        {
            "signal_id": s.id,
            "tag": s.tag,
            "address": s.address,
            "io_type": s.io_type,
            "plc_vendor": s.plc_vendor,
            "raw_range": f"{int(s.raw_min)}-{int(s.raw_max)}",
            "eng_range": f"{s.eng_min}-{s.eng_max} {s.eng_unit}",
            "measured_0": s.measured_0,
            "measured_50": s.measured_50,
            "measured_100": s.measured_100,
            "linearity_max_error_pct": s.linearity_max_error_pct,
            "check_status": s.check_status,
        }
        for s in signals
        if s.io_type in ("AI", "AO")
    ]

    recent_events = [
        {
            "id": e.id,
            "event_type": e.event_type,
            "signal_id": e.signal_id,
            "message": e.message,
            "photo_path": e.photo_path,
            "created_at": e.created_at.isoformat(),
        }
        for e in sorted(events, key=lambda x: x.created_at, reverse=True)[:25]
    ]

    return {
        "project_id": project.id,
        "project_name": project.name,
        "customer": project.customer,
        "machine_code": project.machine_code,
        "total_signals": total,
        "ok_count": ok_count,
        "nok_count": nok_count,
        "crossed_count": crossed_count,
        "pending_count": pending_count,
        "progress_pct": progress_pct,
        "by_type": by_type,
        "punch_list": punch_list,
        "analog_summary": analog_summary,
        "recent_events": recent_events,
    }


def _style_header_row(ws, row_idx: int, col_count: int) -> None:
    fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    font = Font(color="FFFFFF", bold=True, size=10)
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _autosize_columns(ws, max_width: int = 44) -> None:
    for col_idx in range(1, ws.max_column + 1):
        best = 10
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                best = max(best, len(str(val)) + 2)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(best, max_width)


def _robot_variables(robot: Any) -> list[dict[str, Any]]:
    try:
        data = json.loads(getattr(robot, "variables_json", "[]") or "[]")
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _append_robots_sheets(wb: Workbook, robots: list | None) -> None:
    if not robots:
        return
    ws = wb.create_sheet("Robots")
    headers = ["Tag", "Nombre", "Marca", "Modelo", "Controlador", "Protocolo", "Host", "Ref. PLC", "Variables", "Notas"]
    ws.append(headers)
    _style_header_row(ws, 1, len(headers))
    for r in robots:
        ws.append(
            [
                r.tag,
                r.name,
                (r.brand or "").upper(),
                r.model,
                r.controller,
                r.protocol,
                r.host,
                r.plc_ref or "",
                len(_robot_variables(r)),
                r.notes or "",
            ]
        )
    ws.freeze_panes = "A2"
    _autosize_columns(ws)

    ws_v = wb.create_sheet("Robots Variables")
    v_headers = ["Robot", "Variable", "Rol", "Tipo E/S", "Dirección / NodeId / Tag", "Tipo dato", "Descripción"]
    ws_v.append(v_headers)
    _style_header_row(ws_v, 1, len(v_headers))
    for r in robots:
        for v in _robot_variables(r):
            ws_v.append(
                [
                    r.tag,
                    v.get("name", ""),
                    v.get("role", ""),
                    v.get("io_direction", ""),
                    v.get("address", ""),
                    v.get("data_type", ""),
                    v.get("description", ""),
                ]
            )
    ws_v.freeze_panes = "A2"
    _autosize_columns(ws_v)


def _append_topology_sheet(wb: Workbook, topology: dict[str, Any] | None) -> None:
    if not topology:
        return
    ws = wb.create_sheet("Topología")
    ws.append(["TOPOLOGÍA DE RED — LLDP / SNMP"])
    ws["A1"].font = Font(size=13, bold=True, color="0F172A")
    ws.append([])
    ws.append(["Captura", topology.get("scanned_at") or "-"])
    ws.append(["Simulada", "SÍ" if topology.get("simulated") else "NO"])
    ws.append(["Interfaz", topology.get("interface") or "-"])
    ws.append(["Origen", topology.get("source_ip") or "-"])
    ws.append(["Nodos", len(topology.get("nodes") or [])])
    ws.append(["Enlaces", len(topology.get("links") or [])])
    ws.append(["En proyecto", topology.get("matched_count", 0)])
    ws.append(["No registrados", topology.get("unexpected_count", 0)])
    ws.append(["No visibles por LLDP/SNMP", topology.get("missing_count", 0)])
    changes = topology.get("changes") or {}
    ws.append([])
    ws.append(["Cambios vs referencia", "Cantidad"])
    _style_header_row(ws, ws.max_row, 2)
    ws.append(["Nodos añadidos", len(changes.get("added_nodes") or [])])
    ws.append(["Nodos eliminados", len(changes.get("removed_nodes") or [])])
    ws.append(["Enlaces añadidos", len(changes.get("added_links") or [])])
    ws.append(["Enlaces eliminados", len(changes.get("removed_links") or [])])
    ws.append([])
    ws.append(["Nodo", "Nombre", "IP", "MAC", "Tipo", "Categoría", "En proyecto", "Vía"])
    _style_header_row(ws, ws.max_row, 8)
    for n in topology.get("nodes") or []:
        ws.append(
            [
                n.get("id", ""),
                n.get("name", ""),
                n.get("ip", ""),
                n.get("mac", ""),
                n.get("kind", ""),
                n.get("category", ""),
                "SÍ" if n.get("in_project") else "NO",
                n.get("source", ""),
            ]
        )
    ws.append([])
    ws.append(["Puerto local", "Descripción", "Vecino", "Puerto remoto", "Desc. remota", "Vía"])
    _style_header_row(ws, ws.max_row, 6)
    node_names = {n.get("id"): n.get("name") or n.get("ip") or n.get("id") for n in (topology.get("nodes") or [])}
    for l in topology.get("links") or []:
        ws.append(
            [
                f"{node_names.get(l.get('local_node'), l.get('local_node'))} / {l.get('local_port', '')}",
                l.get("local_port_desc", ""),
                node_names.get(l.get("remote_node"), l.get("remote_node")),
                l.get("remote_port", ""),
                l.get("remote_port_desc", ""),
                l.get("discovered_by", ""),
            ]
        )
    _autosize_columns(ws)


def generate_fat_excel(
    project: Project,
    signals: list[Signal],
    events: list[CheckEvent],
    checklist: list | None = None,
    drives: list | None = None,
    robots: list | None = None,
    topology: dict[str, Any] | None = None,
    interventions: list | None = None,
) -> bytes:
    summary = compute_project_summary(project, signals, events)
    address_by_tag = {s.tag: s.address for s in signals}
    wb = Workbook()

    # Sheet 1: Resumen PEM
    ws = wb.active
    ws.title = "Resumen PEM"
    ws.append(["INFORME DE PRUEBAS DE INICIO PEM — SignalCopilot"])
    ws["A1"].font = Font(size=14, bold=True, color="0F172A")
    ws.append([])
    ws.append(["Proyecto", project.name])
    ws.append(["Cliente", project.customer or "-"])
    ws.append(["Código máquina", project.machine_code or "-"])
    ws.append(["Fecha emisión (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")])
    ws.append([])
    ws.append(["Indicador", "Valor"])
    _style_header_row(ws, 8, 2)
    kpis = [
        ("Total señales", summary["total_signals"]),
        ("OK", summary["ok_count"]),
        ("NOK", summary["nok_count"]),
        ("Cruces detectados", summary["crossed_count"]),
        ("Pendientes", summary["pending_count"]),
        ("Progreso verificado (%)", f'{summary["progress_pct"]}%'),
    ]
    for label, val in kpis:
        ws.append([label, val])
    ws.append([])
    ws.append(["Tipo", "Total", "OK", "NOK", "Cruce", "Pendiente", "% Progreso"])
    _style_header_row(ws, ws.max_row, 7)
    for io_t in ("DI", "DO", "AI", "AO"):
        st = summary["by_type"][io_t]
        ws.append([io_t, st["total"], st["ok"], st["nok"], st["crossed"], st["pending"], f'{st["progress_pct"]}%'])
    _autosize_columns(ws)

    # Sheet 2: Listado IO
    ws_io = wb.create_sheet("Listado IO")
    io_headers = [
        "Tag",
        "Dirección",
        "Tipo",
        "Dato",
        "Lógica",
        "Red / Nodo",
        "Descripción",
        "Armario",
        "Módulo",
        "Canal",
        "Hilo",
        "Estado",
        "Cruce con",
        "Notas",
        "Verificado (UTC)",
    ]
    ws_io.append(io_headers)
    _style_header_row(ws_io, 1, len(io_headers))
    for s in signals:
        row_idx = ws_io.max_row + 1
        bus_label = (
            f"ASi {s.bus_node_address}".strip()
            if s.bus_type == "ASI"
            else f"IO-Link {s.bus_node_address}".strip()
            if s.bus_type == "IOLINK"
            else f"ConveyLinx {s.bus_node_address}".strip()
            if s.bus_type == "CONVEYLINX"
            else "Cableado"
        )
        ws_io.append(
            [
                s.tag,
                s.address,
                s.io_type,
                s.data_type,
                s.normal_state,
                bus_label,
                s.description,
                s.cabinet,
                s.module,
                s.channel,
                s.wire_number,
                STATUS_LABELS.get(s.check_status, s.check_status),
                _cross_with_address(s.crossed_with_tag, address_by_tag),
                s.notes,
                s.checked_at.strftime("%Y-%m-%d %H:%M") if s.checked_at else "",
            ]
        )
        fill = STATUS_FILLS.get(s.check_status)
        if fill:
            ws_io.cell(row=row_idx, column=12).fill = fill
    ws_io.freeze_panes = "A2"
    _autosize_columns(ws_io)

    # Sheet 3: Analógicas
    ws_ai = wb.create_sheet("Analógicas")
    ai_headers = [
        "Tag",
        "Dirección",
        "Tipo",
        "Fabricante",
        "Rango crudo",
        "Rango ing.",
        "Med. 0%",
        "Med. 50%",
        "Med. 100%",
        "Error máx. (%FS)",
        "Estado",
        "Notas",
    ]
    ws_ai.append(ai_headers)
    _style_header_row(ws_ai, 1, len(ai_headers))
    for s in [sig for sig in signals if sig.io_type in ("AI", "AO")]:
        ws_ai.append(
            [
                s.tag,
                s.address,
                s.io_type,
                s.plc_vendor,
                f"{int(s.raw_min)}..{int(s.raw_max)}",
                f"{s.eng_min}..{s.eng_max} {s.eng_unit}",
                s.measured_0 if s.measured_0 is not None else "",
                s.measured_50 if s.measured_50 is not None else "",
                s.measured_100 if s.measured_100 is not None else "",
                s.linearity_max_error_pct if s.linearity_max_error_pct is not None else "",
                STATUS_LABELS.get(s.check_status, s.check_status),
                s.notes,
            ]
        )
    ws_ai.freeze_panes = "A2"
    _autosize_columns(ws_ai)

    # Sheet 4: Incidencias
    ws_pl = wb.create_sheet("Incidencias")
    pl_headers = ["Tag", "Dirección", "Tipo", "Armario", "Módulo", "Canal", "Hilo", "Estado", "Cruce con", "Descripción incidencia"]
    ws_pl.append(pl_headers)
    _style_header_row(ws_pl, 1, len(pl_headers))
    for item in summary["punch_list"]:
        ws_pl.append(
            [
                item["tag"],
                item["address"],
                item["io_type"],
                item["cabinet"],
                item["module"],
                item["channel"],
                item["wire_number"],
                STATUS_LABELS.get(item["check_status"], item["check_status"]),
                item["crossed_with_tag"]
                    + (f" ({item['crossed_with_address']})" if item.get("crossed_with_address") else "")
                if item["crossed_with_tag"]
                else "",
                item["notes"],
            ]
        )
    ws_pl.freeze_panes = "A2"
    _autosize_columns(ws_pl)

    # Sheet 5: Checklist Pre-Arranque
    if checklist:
        ws_ck = wb.create_sheet("Checklist Pre-Arranque")
        ck_headers = ["Sección", "Punto de verificación", "Estado", "Notas", "Técnico", "Verificado (UTC)"]
        ws_ck.append(ck_headers)
        _style_header_row(ws_ck, 1, len(ck_headers))
        for ci in checklist:
            r_idx = ws_ck.max_row + 1
            ws_ck.append(
                [
                    ci.section,
                    ci.title,
                    ci.status,
                    ci.notes,
                    getattr(ci, "checked_by", "") or "",
                    ci.checked_at.strftime("%Y-%m-%d %H:%M") if ci.checked_at else "",
                ]
            )
            fill = STATUS_FILLS.get(ci.status)
            if fill:
                ws_ck.cell(row=r_idx, column=3).fill = fill
        ref_row = ws_ck.max_row + 2
        ws_ck.cell(
            row=ref_row,
            column=1,
            value=(
                "Referencias orientativas (ISO): ISO 12100, ISO 13849-2, ISO 13850, ISO 14118, ISO 14119, "
                "ISO 10218-1/-2, IEC 62046 e ISO 4414. La aplicación concreta debe salir del análisis de riesgos."
            ),
        )
        ws_ck.merge_cells(start_row=ref_row, start_column=1, end_row=ref_row, end_column=6)
        ws_ck.cell(row=ref_row, column=1).font = Font(italic=True, color="475569")
        ws_ck.cell(row=ref_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws_ck.row_dimensions[ref_row].height = 32
        ws_ck.freeze_panes = "A2"
        _autosize_columns(ws_ck)

    # Sheet 6: Motores y Cintas
    if drives:
        ws_mot = wb.create_sheet("Motores y Cintas")
        mot_headers = [
            "Tag",
            "Ref. PLC",
            "Descripción",
            "Categoría",
            "Fabricante / Modelo",
            "Sentido de giro",
            "In placa (A)",
            "I medida (A)",
            "Freno OK",
            "Térmico OK",
            "Conexionado",
            "Autotune",
            "Notas motor",
        ]
        ws_mot.append(mot_headers)
        _style_header_row(ws_mot, 1, len(mot_headers))
        for d in drives:
            r_idx = ws_mot.max_row + 1
            rot = getattr(d, "rotation_status", "PENDING") or "PENDING"
            rot_lbl = "OK" if rot == "OK" else "INVERTIDO" if rot == "INVERTED" else "PENDIENTE"
            brake = getattr(d, "brake_ok", None)
            thermal = getattr(d, "thermal_ok", None)
            wiring_done, wiring_total = _drive_wiring_progress(d)
            ws_mot.append(
                [
                    d.tag,
                    getattr(d, "plc_ref", "") or "",
                    d.name,
                    "SERVO" if d.drive_category == "servo" else "VFD",
                    f"{d.vendor.upper()} {d.model}".strip(),
                    rot_lbl,
                    getattr(d, "rated_current_a", None) if getattr(d, "rated_current_a", None) is not None else "",
                    getattr(d, "measured_current_a", None) if getattr(d, "measured_current_a", None) is not None else "",
                    "SÍ" if brake is True else "NO" if brake is False else "-",
                    "SÍ" if thermal is True else "NO" if thermal is False else "-",
                    f"{wiring_done}/{wiring_total}" if wiring_total else "-",
                    _drive_commissioning_label(d),
                    getattr(d, "motor_notes", "") or "",
                ]
            )
            if rot == "OK":
                ws_mot.cell(row=r_idx, column=6).fill = STATUS_FILLS["OK"]
            elif rot == "INVERTED":
                ws_mot.cell(row=r_idx, column=6).fill = STATUS_FILLS["NOK"]
        ws_mot.freeze_panes = "A2"
        _autosize_columns(ws_mot)

    if interventions:
        ws_diag = wb.create_sheet("Diagnóstico accionamientos")
        diag_headers = [
            "Fecha",
            "Equipo",
            "Código",
            "Título",
            "Fabricante / Familia",
            "Comprobaciones",
            "Resolución",
            "Notas",
            "Técnico",
            "Estado",
            "Fuente",
        ]
        ws_diag.append(diag_headers)
        _style_header_row(ws_diag, 1, len(diag_headers))
        drive_tags = {getattr(d, "id", None): getattr(d, "tag", "") for d in (drives or [])}
        for item in interventions:
            try:
                checks = json.loads(getattr(item, "checks_json", "[]") or "[]")
                if not isinstance(checks, list):
                    checks = []
            except json.JSONDecodeError:
                checks = []
            source = f"{getattr(item, 'source_title', '') or ''} {getattr(item, 'source_version', '') or ''}".strip()
            source_url = getattr(item, "source_url", "") or ""
            if source_url:
                source = f"{source} · {source_url}".strip(" ·")
            ws_diag.append(
                [
                    item.created_at.strftime("%Y-%m-%d %H:%M") if getattr(item, "created_at", None) else "",
                    drive_tags.get(getattr(item, "drive_id", None), "-"),
                    getattr(item, "fault_code", "") or "",
                    getattr(item, "fault_title", "") or "",
                    f"{getattr(item, 'fault_vendor', '')} / {getattr(item, 'fault_family', '')}".strip(" /"),
                    " | ".join(str(check) for check in checks),
                    getattr(item, "resolution", "") or "",
                    getattr(item, "notes", "") or "",
                    getattr(item, "technician", "") or "",
                    "RESUELTO" if getattr(item, "resolved", False) else "ABIERTO",
                    source,
                ]
            )
        ws_diag.freeze_panes = "A2"
        _autosize_columns(ws_diag)

    _append_robots_sheets(wb, robots)
    _append_topology_sheet(wb, topology)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_as_built_excel(
    project: Project,
    signals: list[Signal],
    actuators: list,
    drives: list,
    checklist: list,
    robots: list | None = None,
    topology: dict[str, Any] | None = None,
) -> bytes:
    """Export a clean As-Built / Field Modifications workbook for EPLAN / SEE Electrical."""
    address_by_tag = {s.tag: s.address for s in signals}
    wb = Workbook()

    crossed_or_nok = [s for s in signals if s.check_status in ("CROSSED", "NOK") or s.crossed_with_tag or (s.notes or "").strip()]
    inv_or_fault_motors = [
        d
        for d in drives
        if (getattr(d, "rotation_status", "PENDING") == "INVERTED")
        or (getattr(d, "brake_ok", None) is False)
        or (getattr(d, "thermal_ok", None) is False)
        or (
            getattr(d, "rated_current_a", None) is not None
            and getattr(d, "measured_current_a", None) is not None
            and d.measured_current_a > d.rated_current_a * 1.05
        )
        or (getattr(d, "motor_notes", "") or "").strip()
    ]
    bad_actuators = [a for a in actuators if a.last_result not in ("OK", "UNTESTED") or (a.last_message or "").strip()]
    nok_checklist = [c for c in checklist if c.status == "NOK" or (c.notes or "").strip()]

    # Sheet 1: Resumen As-Built
    ws = wb.active
    ws.title = "Resumen As-Built"
    ws.append(["HOJA DE MODIFICACIONES AS-BUILT — SignalCopilot"])
    ws["A1"].font = Font(size=14, bold=True, color="0F172A")
    ws.append([])
    ws.append(["Proyecto", project.name])
    ws.append(["Cliente", project.customer or "-"])
    ws.append(["Código máquina", project.machine_code or "-"])
    ws.append(["Fecha emisión (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")])
    ws.append([])
    ws.append(["Categoría de cambio", "Cantidad"])
    _style_header_row(ws, 8, 2)
    ws.append(["Cruces / Incidencias / Notas E/S", len(crossed_or_nok)])
    ws.append(["Actuadores con anomalía / nota", len(bad_actuators)])
    ws.append(["Motores invertidos / sobrecorriente / nota", len(inv_or_fault_motors)])
    ws.append(["Puntos Checklist NOK / con nota", len(nok_checklist)])
    _autosize_columns(ws)

    # Sheet 2: Cruces y Cambios E-S
    ws_es = wb.create_sheet("Cruces y Cambios E-S")
    es_hdr = ["Tag", "Ref. PLC", "Dirección", "Tipo", "Armario", "Módulo", "Canal", "Hilo", "Estado", "Cruce con", "Notas / Cambio en campo", "Técnico"]
    ws_es.append(es_hdr)
    _style_header_row(ws_es, 1, len(es_hdr))
    for s in crossed_or_nok:
        r_idx = ws_es.max_row + 1
        ws_es.append(
            [
                s.tag,
                getattr(s, "plc_ref", "") or "",
                s.address,
                s.io_type,
                s.cabinet,
                s.module,
                s.channel,
                s.wire_number,
                STATUS_LABELS.get(s.check_status, s.check_status),
                _cross_with_address(s.crossed_with_tag, address_by_tag),
                s.notes,
                s.checked_by or "",
            ]
        )
        fill = STATUS_FILLS.get(s.check_status)
        if fill:
            ws_es.cell(row=r_idx, column=9).fill = fill
    ws_es.freeze_panes = "A2"
    _autosize_columns(ws_es)

    # Sheet 3: Actuadores y Motores
    ws_am = wb.create_sheet("Actuadores y Motores")
    am_hdr = ["Tipo", "Tag / Nombre", "Ref. PLC", "Incidencia / Estado", "Detalle técnico", "Notas"]
    ws_am.append(am_hdr)
    _style_header_row(ws_am, 1, len(am_hdr))
    for a in bad_actuators:
        ws_am.append(
            [
                "Actuador / EV",
                a.name,
                getattr(a, "plc_ref", "") or "",
                a.last_result,
                f"Avance: {a.last_extend_ms or '-'} ms / Retroceso: {a.last_retract_ms or '-'} ms",
                a.last_message or "",
            ]
        )
    for d in inv_or_fault_motors:
        rot = getattr(d, "rotation_status", "PENDING") or "PENDING"
        rc = getattr(d, "rated_current_a", None)
        mc = getattr(d, "measured_current_a", None)
        details = []
        if rot == "INVERTED":
            details.append("Giro INVERTIDO")
        if rc is not None or mc is not None:
            details.append(f"I={mc if mc is not None else '-'}A / In={rc if rc is not None else '-'}A")
        if getattr(d, "brake_ok", None) is False:
            details.append("Freno NOK")
        if getattr(d, "thermal_ok", None) is False:
            details.append("Térmico NOK")
        ws_am.append(
            [
                "SERVO" if d.drive_category == "servo" else "Motor / VFD",
                d.tag,
                getattr(d, "plc_ref", "") or "",
                rot,
                " · ".join(details) or "-",
                getattr(d, "motor_notes", "") or "",
            ]
        )
    ws_am.freeze_panes = "A2"
    _autosize_columns(ws_am)

    # Sheet 4: Checklist Incidencias
    ws_ci = wb.create_sheet("Checklist Incidencias")
    ci_hdr = ["Sección", "Punto", "Estado", "Notas / Acción oficina técnica", "Técnico"]
    ws_ci.append(ci_hdr)
    _style_header_row(ws_ci, 1, len(ci_hdr))
    for c in nok_checklist:
        ws_ci.append([c.section, c.title, c.status, c.notes, getattr(c, "checked_by", "") or ""])
    ws_ci.freeze_panes = "A2"
    _autosize_columns(ws_ci)

    _append_robots_sheets(wb, robots)
    _append_topology_sheet(wb, topology)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _load_thumbnail(photo_path: str | None, uploads_dir: Path, max_size: tuple[int, int] = (120, 90)) -> RLImage | None:
    if not photo_path:
        return None
    filename = Path(photo_path).name
    full_path = uploads_dir / filename
    if not full_path.exists():
        return None
    try:
        img = PILImage.open(full_path)
        img.thumbnail(max_size)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        buf.seek(0)
        return RLImage(buf, width=img.width * 0.35 * mm, height=img.height * 0.35 * mm)
    except Exception:
        return None


def generate_fat_pdf(
    project: Project,
    signals: list[Signal],
    events: list[CheckEvent],
    uploads_dir: Path,
    checklist: list | None = None,
    drives: list | None = None,
    robots: list | None = None,
    topology: dict[str, Any] | None = None,
    interventions: list | None = None,
) -> bytes:
    summary = compute_project_summary(project, signals, events)
    address_by_tag = {s.tag: s.address for s in signals}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"Informe PEM - {project.name}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleInd",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "SubInd",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "SecInd",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=9,
    )

    story: list[Any] = []
    story.append(Paragraph(f"SignalCopilot — Informe de pruebas de inicio PEM", title_style))
    story.append(
        Paragraph(
            f"<b>Proyecto:</b> {project.name} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Cliente:</b> {project.customer or '-'} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Máquina:</b> {project.machine_code or '-'} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Emitido (UTC):</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
            subtitle_style,
        )
    )

    # KPI bar
    kpi_data = [
        ["TOTAL SEÑALES", "OK", "NOK", "CRUCES", "PENDIENTES", "PROGRESO"],
        [
            str(summary["total_signals"]),
            str(summary["ok_count"]),
            str(summary["nok_count"]),
            str(summary["crossed_count"]),
            str(summary["pending_count"]),
            f'{summary["progress_pct"]}%',
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[45 * mm] * 6)
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 13),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (1, 1), (1, 1), colors.HexColor("#DCFCE7")),
                ("BACKGROUND", (2, 1), (2, 1), colors.HexColor("#FEE2E2")),
                ("BACKGROUND", (3, 1), (3, 1), colors.HexColor("#FEF3C7")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(kpi_table)

    # I/O Table
    story.append(Paragraph("1. Listado completo de señales I/O", section_style))
    io_rows = [["Tag", "Dirección", "Tipo", "NO/NC", "Red/Nodo", "Arm./Mód./CH", "Hilo", "Descripción", "Estado", "Notas / Cruce"]]
    io_styles: list[tuple] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.0),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
    ]
    for idx, s in enumerate(signals, start=1):
        note_text = s.notes
        if s.crossed_with_tag:
            note_text = f"Cruce con {_cross_with_address(s.crossed_with_tag, address_by_tag)}. {note_text}".strip()
        loc = "/".join(p for p in (s.cabinet, s.module, s.channel) if p)
        bus_label = (
            f"ASi {s.bus_node_address}".strip()
            if s.bus_type == "ASI"
            else f"IOL {s.bus_node_address}".strip()
            if s.bus_type == "IOLINK"
            else f"ConveyLinx {s.bus_node_address}".strip()
            if s.bus_type == "CONVEYLINX"
            else "Cable"
        )
        io_rows.append(
            [
                Paragraph(s.tag, cell_style),
                s.address,
                s.io_type,
                s.normal_state,
                bus_label,
                Paragraph(loc, cell_style),
                s.wire_number,
                Paragraph(s.description, cell_style),
                STATUS_LABELS.get(s.check_status, s.check_status),
                Paragraph(note_text, cell_style),
            ]
        )
        if s.check_status == "OK":
            io_styles.append(("BACKGROUND", (8, idx), (8, idx), colors.HexColor("#DCFCE7")))
        elif s.check_status == "NOK":
            io_styles.append(("BACKGROUND", (8, idx), (8, idx), colors.HexColor("#FEE2E2")))
        elif s.check_status == "CROSSED":
            io_styles.append(("BACKGROUND", (8, idx), (8, idx), colors.HexColor("#FEF3C7")))

    io_table = Table(
        io_rows,
        colWidths=[35 * mm, 21 * mm, 11 * mm, 12 * mm, 18 * mm, 35 * mm, 12 * mm, 59 * mm, 19 * mm, 49 * mm],
        repeatRows=1,
    )
    io_table.setStyle(TableStyle(io_styles))
    story.append(io_table)

    # Analog Linearity Table
    analogs = [s for s in signals if s.io_type in ("AI", "AO")]
    if analogs:
        story.append(Paragraph("2. Verificación de señales analógicas (linealidad 0 / 50 / 100%)", section_style))
        an_rows = [["Tag", "Dirección", "Fabricante", "Crudo", "Rango Ing.", "0%", "50%", "100%", "Error máx %FS", "Estado"]]
        for s in analogs:
            an_rows.append(
                [
                    s.tag,
                    s.address,
                    s.plc_vendor,
                    f"{int(s.raw_min)}-{int(s.raw_max)}",
                    f"{s.eng_min}-{s.eng_max} {s.eng_unit}",
                    f"{s.measured_0:.2f}" if s.measured_0 is not None else "-",
                    f"{s.measured_50:.2f}" if s.measured_50 is not None else "-",
                    f"{s.measured_100:.2f}" if s.measured_100 is not None else "-",
                    f"{s.linearity_max_error_pct:.2f}%" if s.linearity_max_error_pct is not None else "-",
                    STATUS_LABELS.get(s.check_status, s.check_status),
                ]
            )
        an_table = Table(
            an_rows,
            colWidths=[42 * mm, 24 * mm, 22 * mm, 28 * mm, 32 * mm, 22 * mm, 22 * mm, 22 * mm, 28 * mm, 24 * mm],
            repeatRows=1,
        )
        an_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("ALIGN", (5, 1), (-1, -1), "CENTER"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(an_table)

    # Incidencias
    punch_signals = [s for s in signals if s.check_status in ("NOK", "CROSSED")]
    story.append(Paragraph(f"3. Incidencias ({len(punch_signals)})", section_style))
    if not punch_signals:
        story.append(Paragraph("Sin incidencias registradas (NOK / CRUCE).", styles["Normal"]))
    else:
        pl_rows = [["Tag", "Dirección", "Estado", "Ubicación / Hilo", "Detalle / Cruce", "Evidencia"]]
        for s in punch_signals:
            thumb = _load_thumbnail(s.photo_path, uploads_dir)
            detail = s.notes
            if s.crossed_with_tag:
                detail = f"Cruce detectado con: {_cross_with_address(s.crossed_with_tag, address_by_tag)}. {detail}".strip()
            loc = f"{s.cabinet}/{s.module}/{s.channel} (Hilo {s.wire_number or '-'})"
            pl_rows.append(
                [
                    Paragraph(s.tag, cell_style),
                    s.address,
                    STATUS_LABELS.get(s.check_status, s.check_status),
                    Paragraph(loc, cell_style),
                    Paragraph(detail or "-", cell_style),
                    thumb if thumb is not None else "-",
                ]
            )
        pl_table = Table(
            pl_rows,
            colWidths=[42 * mm, 24 * mm, 22 * mm, 50 * mm, 88 * mm, 45 * mm],
            repeatRows=1,
        )
        pl_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#991B1B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (5, 1), (5, -1), "CENTER"),
                ]
            )
        )
        story.append(pl_table)

    # Checklist Pre-Arranque
    if checklist:
        story.append(Paragraph(f"4. Checklist de seguridad y pre-arranque ({len(checklist)})", section_style))
        ck_rows = [["Sección", "Punto de verificación", "Estado", "Notas", "Responsable", "Fecha"]]
        for ci in checklist:
            ck_rows.append(
                [
                    Paragraph(ci.section, cell_style),
                    Paragraph(ci.title, cell_style),
                    ci.status,
                    Paragraph(ci.notes or "-", cell_style),
                    Paragraph(getattr(ci, "checked_by", "") or "-", cell_style),
                    ci.checked_at.strftime("%Y-%m-%d %H:%M") if ci.checked_at else "-",
                ]
            )
        ck_table = Table(
            ck_rows,
            colWidths=[36 * mm, 104 * mm, 18 * mm, 55 * mm, 28 * mm, 30 * mm],
            repeatRows=1,
        )
        ck_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("ALIGN", (2, 1), (2, -1), "CENTER"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(ck_table)
        story.append(
            Paragraph(
                "Referencias orientativas: ISO 12100, ISO 13849-2, ISO 13850, ISO 14118, ISO 14119, "
                "ISO 10218-1/-2, IEC 62046 e ISO 4414. La aplicación concreta debe salir del análisis de riesgos.",
                cell_style,
            )
        )

    # Motores y Cintas
    if drives:
        story.append(Paragraph(f"5. Verificación de motores y cintas ({len(drives)})", section_style))
        m_rows = [
            [
                "Tag",
                "Descripción",
                "Tipo",
                "Giro",
                "In / I med (A)",
                "Freno",
                "Térmico",
                "Conex.",
                "Autotune",
            ]
        ]
        for d in drives:
            rot = getattr(d, "rotation_status", "PENDING") or "PENDING"
            rot_lbl = "OK" if rot == "OK" else "INVERTIDO" if rot == "INVERTED" else "PEND."
            rc = getattr(d, "rated_current_a", None)
            mc = getattr(d, "measured_current_a", None)
            brake = getattr(d, "brake_ok", None)
            thermal = getattr(d, "thermal_ok", None)
            wiring_done, wiring_total = _drive_wiring_progress(d)
            motor_data = []
            if getattr(d, "motor_power_kw", None):
                motor_data.append(f"{d.motor_power_kw:g} kW")
            if getattr(d, "rated_rpm", None):
                motor_data.append(f"{d.rated_rpm:g} rpm")
            if getattr(d, "rated_torque_nm", None):
                motor_data.append(f"{d.rated_torque_nm:g} Nm")
            description = d.name or "-"
            if motor_data:
                description = f"{description}<br/><font size='6' color='#475569'>{' · '.join(motor_data)}</font>"
            m_rows.append(
                [
                    d.tag,
                    Paragraph(description, cell_style),
                    "SERVO" if d.drive_category == "servo" else "VFD",
                    rot_lbl,
                    f"{rc if rc is not None else '-'} / {mc if mc is not None else '-'}",
                    "SÍ" if brake is True else "NO" if brake is False else "-",
                    "SÍ" if thermal is True else "NO" if thermal is False else "-",
                    f"{wiring_done}/{wiring_total}" if wiring_total else "-",
                    _drive_commissioning_label(d),
                ]
            )
        m_table = Table(
            m_rows,
            colWidths=[24 * mm, 78 * mm, 17 * mm, 24 * mm, 39 * mm, 18 * mm, 22 * mm, 24 * mm, 23 * mm],
            repeatRows=1,
        )
        m_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("ALIGN", (2, 1), (-1, -1), "CENTER"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(m_table)

    # Robots
    if robots:
        story.append(Paragraph(f"6. Robots ({len(robots)})", section_style))
        r_rows = [["Tag", "Marca / Modelo", "Protocolo", "Ref. PLC", "Variables", "Notas"]]
        for r in robots:
            r_rows.append(
                [
                    r.tag,
                    Paragraph(f"{(r.brand or '').upper()} {r.model or ''}".strip() or "-", cell_style),
                    r.protocol or "-",
                    getattr(r, "plc_ref", "") or "-",
                    str(len(_robot_variables(r))),
                    Paragraph((r.notes or "-") or "-", cell_style),
                ]
            )
        r_table = Table(
            r_rows,
            colWidths=[28 * mm, 65 * mm, 28 * mm, 35 * mm, 20 * mm, 95 * mm],
            repeatRows=1,
        )
        r_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(r_table)

    # Topología de red
    if topology:
        story.append(Paragraph("7. Topología de red (LLDP / SNMP)", section_style))
        t_changes = topology.get("changes") or {}
        t_summary = (
            f"Captura: {topology.get('scanned_at') or '-'} &nbsp;|&nbsp; "
            f"Interfaz: {topology.get('interface') or '-'} &nbsp;|&nbsp; "
            f"Nodos: {len(topology.get('nodes') or [])} &nbsp;|&nbsp; "
            f"Enlaces: {len(topology.get('links') or [])} &nbsp;|&nbsp; "
            f"No registrados: {topology.get('unexpected_count', 0)} &nbsp;|&nbsp; "
            f"No visibles: {topology.get('missing_count', 0)}"
        )
        story.append(Paragraph(t_summary, subtitle_style))
        if topology.get("simulated"):
            story.append(Paragraph("<b>Captura simulada</b>", subtitle_style))
        if t_changes.get("baseline_available"):
            story.append(
                Paragraph(
                    f"Cambios vs referencia: +{len(t_changes.get('added_nodes') or [])} nodos, "
                    f"-{len(t_changes.get('removed_nodes') or [])} nodos, "
                    f"+{len(t_changes.get('added_links') or [])} enlaces, "
                    f"-{len(t_changes.get('removed_links') or [])} enlaces",
                    subtitle_style,
                )
            )
        t_node_names = {
            n.get("id"): n.get("name") or n.get("ip") or n.get("id") for n in (topology.get("nodes") or [])
        }
        t_rows = [["Origen", "Puerto local", "Vecino", "Puerto remoto", "Vía"]]
        for l in (topology.get("links") or [])[:80]:
            t_rows.append(
                [
                    Paragraph(str(t_node_names.get(l.get("local_node"), l.get("local_node") or "-")), cell_style),
                    Paragraph(str(l.get("local_port") or "-"), cell_style),
                    Paragraph(str(t_node_names.get(l.get("remote_node"), l.get("remote_node") or "-")), cell_style),
                    Paragraph(str(l.get("remote_port") or "-"), cell_style),
                    str(l.get("discovered_by") or "-"),
                ]
            )
        if len(t_rows) == 1:
            t_rows.append(["-", "-", "-", "-", "-"])
        t_table = Table(
            t_rows,
            colWidths=[70 * mm, 35 * mm, 80 * mm, 40 * mm, 28 * mm],
            repeatRows=1,
        )
        t_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(t_table)

    if interventions:
        story.append(Paragraph(f"8. Diagnóstico de accionamientos ({len(interventions)})", section_style))
        d_rows = [["Fecha", "Equipo", "Código", "Título", "Comprobaciones", "Resolución", "Técnico", "Estado"]]
        drive_tags = {getattr(d, "id", None): getattr(d, "tag", "") for d in (drives or [])}
        for item in interventions:
            try:
                checks = json.loads(getattr(item, "checks_json", "[]") or "[]")
                if not isinstance(checks, list):
                    checks = []
            except json.JSONDecodeError:
                checks = []
            d_rows.append(
                [
                    Paragraph(
                        item.created_at.strftime("%Y-%m-%d %H:%M") if getattr(item, "created_at", None) else "-",
                        cell_style,
                    ),
                    Paragraph(drive_tags.get(getattr(item, "drive_id", None), "-") or "-", cell_style),
                    Paragraph(str(getattr(item, "fault_code", "") or "-"), cell_style),
                    Paragraph(str(getattr(item, "fault_title", "") or "-"), cell_style),
                    Paragraph(" · ".join(str(check) for check in checks) or "-", cell_style),
                    Paragraph(str(getattr(item, "resolution", "") or "-"), cell_style),
                    Paragraph(str(getattr(item, "technician", "") or "-"), cell_style),
                    "RESUELTO" if getattr(item, "resolved", False) else "ABIERTO",
                ]
            )
        d_table = Table(
            d_rows,
            colWidths=[22 * mm, 20 * mm, 22 * mm, 45 * mm, 60 * mm, 55 * mm, 25 * mm, 18 * mm],
            repeatRows=1,
        )
        d_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        story.append(d_table)

    story.append(Spacer(1, 8 * mm))
    sig_table = Table(
        [
            ["Firma Técnico Puesta en Marcha", "Firma Responsable Eléctrico", "Firma Cliente / PEM"],
            ["", "", ""],
        ],
        colWidths=[90 * mm, 90 * mm, 90 * mm],
        rowHeights=[7 * mm, 18 * mm],
    )
    sig_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
            ]
        )
    )
    story.append(sig_table)

    doc.build(story)
    return buf.getvalue()
