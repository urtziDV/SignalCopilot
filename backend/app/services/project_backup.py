"""Export and import full SignalCopilot project backups as portable .zip archives."""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import (
    Actuator,
    ChecklistItem,
    DriveAsset,
    ElementAsset,
    HardwareModuleDesignation,
    InterlockTree,
    NetworkDevice,
    PLCConnection,
    Project,
    RobotAsset,
    SchematicDocument,
    Signal,
    WatchItem,
)

BACKUP_FORMAT_VERSION = 1


def _safe_slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "project").strip()).strip("_") or "project"


def _remap_interlock_tree(node: dict[str, Any], id_map: dict[int, int]) -> dict[str, Any]:
    out = dict(node)
    if "signal_id" in out and isinstance(out["signal_id"], int):
        out["signal_id"] = id_map.get(out["signal_id"], out["signal_id"])
    if isinstance(out.get("children"), list):
        out["children"] = [
            _remap_interlock_tree(c, id_map) if isinstance(c, dict) else c
            for c in out["children"]
        ]
    return out


async def export_project_zip(db: AsyncSession, project_id: int) -> tuple[str, bytes]:
    """Serialize an entire project (signals, actuators, drives, network devices, watch, checklist, photos, PDFs) to zip bytes."""
    proj = await db.get(Project, project_id)
    if proj is None:
        raise ValueError("Proyecto no encontrado")

    conns = list((await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))).scalars().all())
    signals = list((await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.id))).scalars().all())
    drives = list((await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.id))).scalars().all())
    actuators = list((await db.execute(select(Actuator).where(Actuator.project_id == project_id).order_by(Actuator.id))).scalars().all())
    net_devs = list((await db.execute(select(NetworkDevice).where(NetworkDevice.project_id == project_id).order_by(NetworkDevice.id))).scalars().all())
    interlocks = list((await db.execute(select(InterlockTree).where(InterlockTree.project_id == project_id).order_by(InterlockTree.id))).scalars().all())
    watch_items = list((await db.execute(select(WatchItem).where(WatchItem.project_id == project_id).order_by(WatchItem.id))).scalars().all())
    checklist = list((await db.execute(select(ChecklistItem).where(ChecklistItem.project_id == project_id).order_by(ChecklistItem.sort_order, ChecklistItem.id))).scalars().all())
    schematics = list((await db.execute(select(SchematicDocument).where(SchematicDocument.project_id == project_id).order_by(SchematicDocument.id))).scalars().all())
    robots = list((await db.execute(select(RobotAsset).where(RobotAsset.project_id == project_id).order_by(RobotAsset.id))).scalars().all())
    hw_designations = list(
        (
            await db.execute(
                select(HardwareModuleDesignation)
                .where(HardwareModuleDesignation.project_id == project_id)
                .order_by(HardwareModuleDesignation.id)
            )
        )
        .scalars()
        .all()
    )
    element_assets = list(
        (
            await db.execute(
                select(ElementAsset)
                .where(ElementAsset.project_id == project_id)
                .order_by(ElementAsset.source_sheet, ElementAsset.element_group, ElementAsset.number)
            )
        )
        .scalars()
        .all()
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        sig_payload: list[dict[str, Any]] = []
        packed_uploads: set[str] = set()
        for s in signals:
            photo_arc = ""
            if s.photo_path:
                fname = Path(s.photo_path).name
                disk_file = settings.UPLOADS_DIR / fname
                if disk_file.is_file():
                    photo_arc = f"uploads/{fname}"
                    if photo_arc not in packed_uploads:
                        zf.write(disk_file, arcname=photo_arc)
                        packed_uploads.add(photo_arc)
            sig_payload.append(
                {
                    "old_id": s.id,
                    "tag": s.tag,
                    "address": s.address,
                    "io_type": s.io_type,
                    "data_type": s.data_type,
                    "description": s.description,
                    "cabinet": s.cabinet,
                    "module": s.module,
                    "channel": s.channel,
                    "wire_number": s.wire_number,
                    "plc_ref": s.plc_ref,
                    "normal_state": s.normal_state,
                    "is_safety": bool(s.is_safety),
                    "plc_vendor": s.plc_vendor,
                    "bus_type": s.bus_type,
                    "bus_master": s.bus_master,
                    "bus_node_address": s.bus_node_address,
                    "bus_port_bit": s.bus_port_bit,
                    "device_model": s.device_model,
                    "raw_min": s.raw_min,
                    "raw_max": s.raw_max,
                    "eng_min": s.eng_min,
                    "eng_max": s.eng_max,
                    "eng_unit": s.eng_unit,
                    "wire_break_ma": s.wire_break_ma,
                    "check_status": s.check_status,
                    "crossed_with_tag": s.crossed_with_tag,
                    "notes": s.notes,
                    "photo_arc": photo_arc,
                    "measured_0": s.measured_0,
                    "measured_50": s.measured_50,
                    "measured_100": s.measured_100,
                    "linearity_max_error_pct": s.linearity_max_error_pct,
                    "checked_at": s.checked_at.isoformat() if s.checked_at else None,
                    "checked_by": s.checked_by,
                }
            )

        schem_payload: list[dict[str, Any]] = []
        for idx, doc in enumerate(schematics):
            pdf_path = Path(doc.stored_path)
            arc_name = ""
            if pdf_path.is_file():
                arc_name = f"schematics/{idx}_{_safe_slug(Path(doc.filename).stem)}.pdf"
                zf.write(pdf_path, arcname=arc_name)
            schem_payload.append(
                {
                    "filename": doc.filename,
                    "arc_name": arc_name,
                    "file_size_bytes": doc.file_size_bytes,
                    "page_count": doc.page_count,
                    "bookmark_count": doc.bookmark_count,
                    "bookmarks_json": doc.bookmarks_json,
                }
            )

        manifest: dict[str, Any] = {
            "format_version": BACKUP_FORMAT_VERSION,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "credentials_omitted": True,
            "project": {
                "name": proj.name,
                "description": proj.description,
                "customer": proj.customer,
                "machine_code": proj.machine_code,
            },
            "connections": [
                {
                    "name": c.name,
                    "driver_type": c.driver_type,
                    "vendor": c.vendor,
                    "host": c.host,
                    "port": c.port,
                    "rack": c.rack,
                    "slot": c.slot,
                    "endpoint_url": c.endpoint_url,
                    # Credentials are intentionally not exported in project backups.
                    "is_active": bool(c.is_active),
                    "config_json": c.config_json,
                }
                for c in conns
            ],
            "signals": sig_payload,
            "drives": [
                {
                    "tag": d.tag,
                    "plc_ref": d.plc_ref,
                    "name": d.name,
                    "drive_category": d.drive_category,
                    "vendor": d.vendor,
                    "model": d.model,
                    "reference": d.reference,
                    "ip_address": d.ip_address,
                    "motor_power_kw": d.motor_power_kw,
                    "rated_torque_nm": d.rated_torque_nm,
                    "peak_torque_nm": d.peak_torque_nm,
                    "rated_rpm": d.rated_rpm,
                    "motor_inertia_kgcm2": d.motor_inertia_kgcm2,
                    "load_inertia_kgcm2": d.load_inertia_kgcm2,
                    "gear_ratio": d.gear_ratio,
                    "load_torque_nm": d.load_torque_nm,
                    "accel_time_sec": d.accel_time_sec,
                    "vertical_axis": bool(d.vertical_axis),
                    "commissioning_status": d.commissioning_status,
                    "rated_current_a": d.rated_current_a,
                    "measured_current_a": d.measured_current_a,
                    "rotation_status": d.rotation_status or "PENDING",
                    "brake_ok": d.brake_ok,
                    "thermal_ok": d.thermal_ok,
                    "motor_notes": d.motor_notes or "",
                    "checklist_json": d.checklist_json,
                    "notes": d.notes,
                }
                for d in drives
            ],
            "actuators": [
                {
                    "name": a.name,
                    "plc_ref": a.plc_ref,
                    "actuator_type": a.actuator_type,
                    "do_extend_id": a.do_extend_id,
                    "do_retract_id": a.do_retract_id,
                    "di_retracted_id": a.di_retracted_id,
                    "di_extended_id": a.di_extended_id,
                    "timeout_sec": a.timeout_sec,
                    "last_extend_ms": a.last_extend_ms,
                    "last_retract_ms": a.last_retract_ms,
                    "last_result": a.last_result,
                    "last_message": a.last_message,
                }
                for a in actuators
            ],
            "network_devices": [
                {
                    "tag": n.tag,
                    "name": n.name,
                    "category": n.category,
                    "vendor": n.vendor,
                    "model": n.model,
                    "ip_address": n.ip_address,
                    "tcp_port": n.tcp_port,
                    "source": n.source,
                    "notes": n.notes,
                }
                for n in net_devs
            ],
            "interlocks": [
                {"name": t.name, "description": t.description, "tree_json": t.tree_json}
                for t in interlocks
            ],
            "watch_items": [
                {
                    "signal_id": w.signal_id,
                    "label": w.label,
                    "address": w.address,
                    "data_type": w.data_type,
                    "plc_ref": w.plc_ref,
                    "notes": w.notes,
                }
                for w in watch_items
            ],
            "checklist_items": [
                {
                    "section": ci.section,
                    "title": ci.title,
                    "status": ci.status,
                    "notes": ci.notes,
                    "checked_by": ci.checked_by,
                    "sort_order": ci.sort_order,
                }
                for ci in checklist
            ],
            "robots": [
                {
                    "tag": r.tag,
                    "name": r.name,
                    "brand": r.brand,
                    "model": r.model,
                    "controller": r.controller,
                    "protocol": r.protocol,
                    "host": r.host,
                    "port": r.port,
                    "endpoint_url": r.endpoint_url,
                    # Credentials are intentionally not exported in project backups.
                    "plc_ref": r.plc_ref,
                    "notes": r.notes,
                    "variables_json": r.variables_json,
                }
                for r in robots
            ],
            "hardware_designations": [
                {"module_key": h.module_key, "designation": h.designation}
                for h in hw_designations
            ],
            "elements": [
                {
                    "element_type": e.element_type,
                    "element_group": e.element_group,
                    "number": e.number,
                    "name": e.name,
                    "description": e.description,
                    "hmi_tag": e.hmi_tag,
                    "zone": e.zone,
                    "program_ref": e.program_ref,
                    "source_sheet": e.source_sheet,
                    "test_io": e.test_io,
                    "test_prog": e.test_prog,
                    "test_hmi": e.test_hmi,
                }
                for e in element_assets
            ],
            "schematics": schem_payload,
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    fname = f"SignalCopilot_Backup_{_safe_slug(proj.name)}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.zip"
    return fname, buf.getvalue()


async def import_project_zip(db: AsyncSession, content: bytes) -> Project:
    """Restore a project from a SignalCopilot backup .zip into a new Project row."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError("El archivo no es un ZIP válido.") from exc

    with zf:
        if "manifest.json" not in zf.namelist():
            raise ValueError("El backup ZIP no contiene manifest.json válido.")
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        proj_meta = manifest.get("project") or {}
        base_name = (proj_meta.get("name") or "Proyecto Restaurado").strip()

        existing_names = {
            r for r in (await db.execute(select(Project.name))).scalars().all()
        }
        final_name = base_name
        if final_name in existing_names:
            idx = 1
            while f"{base_name} (Backup {idx})" in existing_names:
                idx += 1
            final_name = f"{base_name} (Backup {idx})"

        proj = Project(
            name=final_name,
            description=proj_meta.get("description") or "",
            customer=proj_meta.get("customer") or "",
            machine_code=proj_meta.get("machine_code") or "",
        )
        db.add(proj)
        await db.flush()

        for c in manifest.get("connections") or []:
            db.add(PLCConnection(project_id=proj.id, **c))

        # Restore signals & build old_id -> new_id map
        settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        id_map: dict[int, int] = {}
        for s in manifest.get("signals") or []:
            old_id = s.get("old_id")
            photo_arc = s.get("photo_arc") or ""
            new_photo_path: str | None = None
            if photo_arc and photo_arc.startswith("uploads/") and photo_arc in zf.namelist():
                ext = Path(photo_arc).suffix.lower() or ".jpg"
                safe_fname = f"{uuid.uuid4().hex}{ext}"
                (settings.UPLOADS_DIR / safe_fname).write_bytes(zf.read(photo_arc))
                new_photo_path = f"/uploads/{safe_fname}"
            checked_at_raw = s.get("checked_at")
            checked_at = datetime.fromisoformat(checked_at_raw) if checked_at_raw else None
            sig = Signal(
                project_id=proj.id,
                tag=s["tag"],
                address=s.get("address", ""),
                io_type=s.get("io_type", "DI"),
                data_type=s.get("data_type", "BOOL"),
                description=s.get("description", ""),
                cabinet=s.get("cabinet", ""),
                module=s.get("module", ""),
                channel=s.get("channel", ""),
                wire_number=s.get("wire_number", ""),
                plc_ref=s.get("plc_ref", ""),
                normal_state=s.get("normal_state", "NO"),
                is_safety=bool(s.get("is_safety", False)),
                plc_vendor=s.get("plc_vendor", "siemens"),
                bus_type=s.get("bus_type", "HARDWIRED"),
                bus_master=s.get("bus_master", ""),
                bus_node_address=s.get("bus_node_address", ""),
                bus_port_bit=s.get("bus_port_bit", ""),
                device_model=s.get("device_model", ""),
                raw_min=float(s.get("raw_min", 0.0)),
                raw_max=float(s.get("raw_max", 27648.0)),
                eng_min=float(s.get("eng_min", 0.0)),
                eng_max=float(s.get("eng_max", 100.0)),
                eng_unit=s.get("eng_unit", "%"),
                wire_break_ma=float(s.get("wire_break_ma", 3.6)),
                check_status=s.get("check_status", "PENDING"),
                crossed_with_tag=s.get("crossed_with_tag"),
                notes=s.get("notes", ""),
                photo_path=new_photo_path,
                measured_0=s.get("measured_0"),
                measured_50=s.get("measured_50"),
                measured_100=s.get("measured_100"),
                linearity_max_error_pct=s.get("linearity_max_error_pct"),
                checked_at=checked_at,
                checked_by=s.get("checked_by", ""),
            )
            db.add(sig)
            await db.flush()
            if isinstance(old_id, int):
                id_map[old_id] = sig.id

        for d in manifest.get("drives") or []:
            db.add(DriveAsset(project_id=proj.id, **d))

        for a in manifest.get("actuators") or []:
            ext_new = id_map.get(a.get("do_extend_id"))
            if not ext_new:
                continue
            db.add(
                Actuator(
                    project_id=proj.id,
                    name=a["name"],
                    plc_ref=a.get("plc_ref", ""),
                    actuator_type=a.get("actuator_type", "cylinder_single"),
                    do_extend_id=ext_new,
                    do_retract_id=id_map.get(a.get("do_retract_id")),
                    di_retracted_id=id_map.get(a.get("di_retracted_id")),
                    di_extended_id=id_map.get(a.get("di_extended_id")),
                    timeout_sec=float(a.get("timeout_sec", 5.0)),
                    last_extend_ms=a.get("last_extend_ms"),
                    last_retract_ms=a.get("last_retract_ms"),
                    last_result=a.get("last_result", "UNTESTED"),
                    last_message=a.get("last_message", ""),
                )
            )

        for n in manifest.get("network_devices") or []:
            db.add(NetworkDevice(project_id=proj.id, **n))

        for r in manifest.get("robots") or []:
            db.add(
                RobotAsset(
                    project_id=proj.id,
                    tag=r.get("tag") or "ROB",
                    name=r.get("name", ""),
                    brand=r.get("brand", "generic"),
                    model=r.get("model", ""),
                    controller=r.get("controller", ""),
                    protocol=r.get("protocol", "opcua"),
                    host=r.get("host", ""),
                    port=int(r.get("port") or 4840),
                    endpoint_url=r.get("endpoint_url", ""),
                    username=r.get("username", ""),
                    password=r.get("password", ""),
                    plc_ref=r.get("plc_ref", ""),
                    notes=r.get("notes", ""),
                    variables_json=r.get("variables_json", "[]"),
                )
            )

        for hd in manifest.get("hardware_designations") or []:
            module_key = str(hd.get("module_key") or "").strip()
            designation = str(hd.get("designation") or "").strip()
            if module_key and designation:
                db.add(
                    HardwareModuleDesignation(
                        project_id=proj.id,
                        module_key=module_key,
                        designation=designation,
                    )
                )

        for e in manifest.get("elements") or []:
            source_sheet = str(e.get("source_sheet") or "")
            number = str(e.get("number") or "")
            if not source_sheet or not number:
                continue
            db.add(
                ElementAsset(
                    project_id=proj.id,
                    element_type=str(e.get("element_type") or ""),
                    element_group=str(e.get("element_group") or ""),
                    number=number,
                    name=str(e.get("name") or ""),
                    description=str(e.get("description") or ""),
                    hmi_tag=str(e.get("hmi_tag") or ""),
                    zone=str(e.get("zone") or ""),
                    program_ref=str(e.get("program_ref") or ""),
                    source_sheet=source_sheet,
                    test_io=e.get("test_io"),
                    test_prog=e.get("test_prog"),
                    test_hmi=e.get("test_hmi"),
                )
            )

        for t in manifest.get("interlocks") or []:
            try:
                parsed_tree = json.loads(t.get("tree_json") or "{}")
                remapped = _remap_interlock_tree(parsed_tree, id_map)
            except json.JSONDecodeError:
                remapped = {}
            db.add(
                InterlockTree(
                    project_id=proj.id,
                    name=t["name"],
                    description=t.get("description", ""),
                    tree_json=json.dumps(remapped),
                )
            )

        for w in manifest.get("watch_items") or []:
            db.add(
                WatchItem(
                    project_id=proj.id,
                    signal_id=id_map.get(w.get("signal_id")),
                    label=w["label"],
                    address=w.get("address", ""),
                    data_type=w.get("data_type", "BOOL"),
                    plc_ref=w.get("plc_ref", ""),
                    notes=w.get("notes", ""),
                )
            )

        for ci in manifest.get("checklist_items") or []:
            db.add(
                ChecklistItem(
                    project_id=proj.id,
                    section=ci.get("section", "General"),
                    title=ci["title"],
                    status=ci.get("status", "PENDING"),
                    notes=ci.get("notes", ""),
                    checked_by=ci.get("checked_by", ""),
                    sort_order=int(ci.get("sort_order", 0)),
                )
            )

        schem_dir = settings.DATA_DIR / "schematics"
        schem_dir.mkdir(parents=True, exist_ok=True)
        for doc in manifest.get("schematics") or []:
            arc_name = doc.get("arc_name") or ""
            if arc_name and arc_name.startswith("schematics/") and arc_name in zf.namelist():
                safe_pdf = f"{uuid.uuid4().hex}.pdf"
                dest = schem_dir / safe_pdf
                dest.write_bytes(zf.read(arc_name))
                db.add(
                    SchematicDocument(
                        project_id=proj.id,
                        filename=doc.get("filename") or safe_pdf,
                        stored_path=str(dest),
                        file_size_bytes=int(doc.get("file_size_bytes") or dest.stat().st_size),
                        page_count=int(doc.get("page_count") or 0),
                        bookmark_count=int(doc.get("bookmark_count") or 0),
                        bookmarks_json=doc.get("bookmarks_json") or "[]",
                    )
                )

        await db.commit()
        await db.refresh(proj)
        return proj
