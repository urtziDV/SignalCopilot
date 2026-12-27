import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import (
    Actuator,
    ChatteringAlert,
    DriveAsset,
    HardwareModuleDesignation,
    InterlockTree,
    NetworkDevice,
    PLCConnection,
    Project,
    Signal,
)
from app.drivers.registry import registry
from app.services.actuator_sync import sync_actuators_from_project
from app.services.chattering_alerts import sync_and_list_chattering_alerts
from app.services.plc_refs import infer_signal_plc_ref
from app.services.diagnostics import (
    build_auto_interlock_tree,
    evaluate_interlock_tree,
    get_chattering_diagnostics,
    get_fieldbus_diagnostics,
    get_hardware_config,
    run_cylinder_cycle,
    run_nc_rest_check,
)

router = APIRouter(prefix="/api/projects/{project_id}/diagnostics", tags=["diagnostics"])


class HardwareDesignationRequest(BaseModel):
    module_key: str = Field(..., min_length=1, max_length=255)
    designation: str = Field(default="", max_length=80)


class ActuatorCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    plc_ref: str = Field(default="", max_length=80)
    actuator_type: Literal["cylinder_single", "cylinder_double"] = "cylinder_single"
    do_extend_id: int
    do_retract_id: int | None = None
    di_retracted_id: int | None = None
    di_extended_id: int | None = None
    timeout_sec: float = Field(default=5.0, ge=0.5, le=60.0)


class ActuatorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    plc_ref: str | None = Field(default=None, max_length=80)
    timeout_sec: float | None = Field(default=None, ge=0.5, le=60.0)


class InterlockCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    tree: dict


class InterlockUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    tree: dict | None = None


def _actuator_to_dict(a: Actuator, signals_by_id: dict[int, Signal]) -> dict:
    def _tag(sid: int | None) -> str | None:
        if sid is None:
            return None
        s = signals_by_id.get(sid)
        return s.tag if s else None

    def _addr(sid: int | None) -> str | None:
        if sid is None:
            return None
        s = signals_by_id.get(sid)
        return s.address if s else None

    def _desc(sid: int | None) -> str | None:
        if sid is None:
            return None
        s = signals_by_id.get(sid)
        return s.description if s else None

    def _plc_ref(sid: int | None) -> str:
        if sid is None:
            return ""
        s = signals_by_id.get(sid)
        return infer_signal_plc_ref(s.tag, s.plc_ref) if s else ""

    do_ext_sig = signals_by_id.get(a.do_extend_id)
    return {
        "id": a.id,
        "project_id": a.project_id,
        "name": a.name,
        "plc_ref": a.plc_ref or "",
        "actuator_type": a.actuator_type,
        "do_extend_id": a.do_extend_id,
        "do_extend_tag": _tag(a.do_extend_id),
        "do_extend_address": _addr(a.do_extend_id),
        "do_extend_desc": _desc(a.do_extend_id),
        "do_extend_plc_ref": _plc_ref(a.do_extend_id),
        "do_extend_wire": do_ext_sig.wire_number if do_ext_sig else "",
        "do_retract_id": a.do_retract_id,
        "do_retract_tag": _tag(a.do_retract_id),
        "do_retract_address": _addr(a.do_retract_id),
        "do_retract_desc": _desc(a.do_retract_id),
        "do_retract_plc_ref": _plc_ref(a.do_retract_id),
        "di_retracted_id": a.di_retracted_id,
        "di_retracted_tag": _tag(a.di_retracted_id),
        "di_retracted_address": _addr(a.di_retracted_id),
        "di_retracted_desc": _desc(a.di_retracted_id),
        "di_retracted_plc_ref": _plc_ref(a.di_retracted_id),
        "di_extended_id": a.di_extended_id,
        "di_extended_tag": _tag(a.di_extended_id),
        "di_extended_address": _addr(a.di_extended_id),
        "di_extended_desc": _desc(a.di_extended_id),
        "di_extended_plc_ref": _plc_ref(a.di_extended_id),
        "timeout_sec": a.timeout_sec,
        "last_extend_ms": a.last_extend_ms,
        "last_retract_ms": a.last_retract_ms,
        "last_result": a.last_result,
        "last_message": a.last_message,
        "last_tested_at": a.last_tested_at.isoformat() if a.last_tested_at else None,
    }


async def _load_signals(db: AsyncSession, project_id: int) -> list[Signal]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    res = await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.io_type, Signal.address, Signal.tag))
    return list(res.scalars().all())


@router.get("/nc-rest")
async def nc_rest_check(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    signals = await _load_signals(db, project_id)
    rt = await registry.ensure_runtime(project_id, db)
    readings, _ = await rt.polling.poll_once()
    return run_nc_rest_check(signals, readings)


@router.get("/chattering")
async def chattering_check(
    project_id: int,
    window_sec: float = Query(default=5.0, ge=1.0, le=10.0),
    min_toggles: int = Query(default=4, ge=2, le=50),
    db: AsyncSession = Depends(get_db),
) -> dict:
    signals = await _load_signals(db, project_id)
    rt = await registry.ensure_runtime(project_id, db)
    report = get_chattering_diagnostics(signals, rt.polling, window_sec=window_sec, min_toggles=min_toggles)
    alerts = await sync_and_list_chattering_alerts(db, project_id, signals, report["items"])
    report["alerts"] = alerts
    report["active_count"] = sum(1 for alert in alerts if alert["active"])
    return report


@router.delete("/chattering/alerts/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_chattering_alert(
    project_id: int,
    alert_id: int,
    db: AsyncSession = Depends(get_db),
) -> None:
    alert = await db.get(ChatteringAlert, alert_id)
    if alert is None or alert.project_id != project_id:
        raise HTTPException(status_code=404, detail="Aviso de rebote no encontrado")
    signals = await _load_signals(db, project_id)
    rt = await registry.ensure_runtime(project_id, db)
    report = get_chattering_diagnostics(signals, rt.polling)
    if any(item["signal_id"] == alert.signal_id for item in report["items"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El rebote sigue activo. Espera a que pare para confirmarlo.",
        )
    await db.delete(alert)
    await db.commit()


@router.get("/fieldbus")
async def fieldbus_diagnostics(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    signals = await _load_signals(db, project_id)
    rt = await registry.ensure_runtime(project_id, db)
    readings, _ = await rt.polling.poll_once()
    return get_fieldbus_diagnostics(signals, readings, rt.driver)


CARD_DESIGNATION_RE = re.compile(r"\b(\d{2,4}[A-Z][A-Z0-9]{0,4})\b")


def _inferred_designation(module: dict, net_devices: list[NetworkDevice]) -> str:
    """Best-effort electrical nomenclature from imported network/device labels.

    Explicit user designations always win; this only fills the empty badge so
    CPU (e.g. 550A1) and fieldbus/drive tags are visible without manual entry.
    """
    module_type = str(module.get("module_type") or "").upper()
    label = str(module.get("label") or "").strip()
    if module_type == "CPU":
        ip = str(module.get("ip_address") or "").strip()
        for dev in net_devices:
            tag = str(dev.tag or "").strip().upper()
            if ip and str(dev.ip_address or "").strip() == ip and CARD_DESIGNATION_RE.fullmatch(tag):
                return tag
    match = CARD_DESIGNATION_RE.search(label)
    if match:
        return match.group(1)
    if label:
        # Last resort: show the module's own tag so every card has a visible label.
        return label.split(" (")[0].strip()[:32]
    return ""


@router.get("/hardware")
async def hardware_config(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    conn_res = await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))
    conn = conn_res.scalars().first()
    sig_res = await db.execute(
        select(Signal).where(Signal.project_id == project_id).order_by(Signal.io_type, Signal.address, Signal.tag)
    )
    signals = list(sig_res.scalars().all())
    drv_res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.tag))
    drives = list(drv_res.scalars().all())
    nd_res = await db.execute(select(NetworkDevice).where(NetworkDevice.project_id == project_id))
    net_devices = list(nd_res.scalars().all())
    rt = await registry.ensure_runtime(project_id, db)
    readings, _ = await rt.polling.poll_once()
    health = rt.driver.health() if rt.driver is not None else None
    plc_connected = bool(health.connected) if health is not None else False
    plc_error = health.last_error if health is not None else None
    config = get_hardware_config(
        project=project,
        conn=conn,
        signals=signals,
        drives=drives,
        net_devices=net_devices,
        readings=readings,
        driver=rt.driver,
        plc_connected=plc_connected,
        plc_error=plc_error,
    )
    designation_rows = (
        await db.execute(
            select(HardwareModuleDesignation).where(HardwareModuleDesignation.project_id == project_id)
        )
    ).scalars().all()
    designation_map = {row.module_key: row.designation for row in designation_rows}
    for rack in config.get("racks", []):
        for module in rack.get("modules", []):
            module_key = module.get("module_key", "")
            explicit = designation_map.get(module_key, "").strip()
            module["designation"] = explicit or _inferred_designation(module, net_devices)
    return config


@router.put("/hardware/designation")
async def set_hardware_module_designation(
    project_id: int,
    payload: HardwareDesignationRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Save the electrical module number/designator (e.g. 550A1) for a hardware module."""
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    module_key = payload.module_key.strip()
    designation = payload.designation.strip()
    row = (
        await db.execute(
            select(HardwareModuleDesignation).where(
                HardwareModuleDesignation.project_id == project_id,
                HardwareModuleDesignation.module_key == module_key,
            )
        )
    ).scalars().first()
    if designation:
        if row is None:
            db.add(
                HardwareModuleDesignation(
                    project_id=project_id,
                    module_key=module_key,
                    designation=designation,
                )
            )
        else:
            row.designation = designation
    elif row is not None:
        await db.delete(row)
    await db.commit()
    return {"module_key": module_key, "designation": designation}


@router.get("/actuators")
async def list_actuators(project_id: int, db: AsyncSession = Depends(get_db)) -> list[dict]:
    signals = await _load_signals(db, project_id)
    by_id = {s.id: s for s in signals}
    res = await db.execute(select(Actuator).where(Actuator.project_id == project_id).order_by(Actuator.id))
    return [_actuator_to_dict(a, by_id) for a in res.scalars().all()]


@router.post("/actuators/sync")
async def sync_actuators(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    signals = await _load_signals(db, project_id)
    by_id = {s.id: s for s in signals}
    added, all_acts = await sync_actuators_from_project(db, project_id)
    return {
        "added": added,
        "total": len(all_acts),
        "actuators": [_actuator_to_dict(a, by_id) for a in all_acts],
    }


@router.post("/actuators", status_code=status.HTTP_201_CREATED)
async def create_actuator(
    project_id: int,
    payload: ActuatorCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    signals = await _load_signals(db, project_id)
    by_id = {s.id: s for s in signals}
    if payload.do_extend_id not in by_id:
        raise HTTPException(status_code=400, detail="do_extend_id no existe en este proyecto")
    act = Actuator(project_id=project_id, **payload.model_dump())
    db.add(act)
    await db.commit()
    await db.refresh(act)
    return _actuator_to_dict(act, by_id)


@router.patch("/actuators/{actuator_id}")
async def update_actuator(
    project_id: int,
    actuator_id: int,
    payload: ActuatorUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    signals = await _load_signals(db, project_id)
    by_id = {s.id: s for s in signals}
    act = await db.get(Actuator, actuator_id)
    if act is None or act.project_id != project_id:
        raise HTTPException(status_code=404, detail="Actuador no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        act.name = data["name"].strip()
    if "plc_ref" in data and data["plc_ref"] is not None:
        act.plc_ref = data["plc_ref"].strip()
    if "timeout_sec" in data and data["timeout_sec"] is not None:
        act.timeout_sec = float(data["timeout_sec"])
    await db.commit()
    await db.refresh(act)
    return _actuator_to_dict(act, by_id)


@router.delete("/actuators/{actuator_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_actuator(project_id: int, actuator_id: int, db: AsyncSession = Depends(get_db)) -> None:
    act = await db.get(Actuator, actuator_id)
    if act is None or act.project_id != project_id:
        raise HTTPException(status_code=404, detail="Actuador no encontrado")
    await db.delete(act)
    await db.commit()


@router.post("/actuators/{actuator_id}/test")
async def test_actuator(project_id: int, actuator_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    signals = await _load_signals(db, project_id)
    by_id = {s.id: s for s in signals}
    act = await db.get(Actuator, actuator_id)
    if act is None or act.project_id != project_id:
        raise HTTPException(status_code=404, detail="Actuador no encontrado")
    rt = await registry.ensure_runtime(project_id, db)
    if not rt.driver.is_connected():
        raise HTTPException(status_code=503, detail="PLC no conectado")
    updated = await run_cylinder_cycle(db, project_id, act, rt.driver, registry.watchdog)
    return _actuator_to_dict(updated, by_id)


@router.get("/interlocks")
async def list_interlocks(project_id: int, db: AsyncSession = Depends(get_db)) -> list[dict]:
    await _load_signals(db, project_id)
    res = await db.execute(select(InterlockTree).where(InterlockTree.project_id == project_id).order_by(InterlockTree.id))
    return [
        {
            "id": t.id,
            "project_id": t.project_id,
            "name": t.name,
            "description": t.description,
            "tree": json.loads(t.tree_json),
        }
        for t in res.scalars().all()
    ]


@router.post("/interlocks", status_code=status.HTTP_201_CREATED)
async def create_interlock(
    project_id: int,
    payload: InterlockCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _load_signals(db, project_id)
    tree = InterlockTree(
        project_id=project_id,
        name=payload.name.strip(),
        description=payload.description,
        tree_json=json.dumps(payload.tree),
    )
    db.add(tree)
    await db.commit()
    await db.refresh(tree)
    return {
        "id": tree.id,
        "project_id": tree.project_id,
        "name": tree.name,
        "description": tree.description,
        "tree": json.loads(tree.tree_json),
    }


@router.post("/interlocks/auto-generate")
async def auto_generate_interlock(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    signals = await _load_signals(db, project_id)
    tree_dict, total_conditions = build_auto_interlock_tree(signals)
    if total_conditions == 0:
        raise HTTPException(
            status_code=400,
            detail="No se detectaron entradas de seguridad, neumática ni NC para autogenerar permisivos.",
        )
    auto_name = "Permisivos de arranque (Auto)"
    res = await db.execute(
        select(InterlockTree).where(
            InterlockTree.project_id == project_id,
            InterlockTree.name == auto_name,
        )
    )
    existing = res.scalar_one_or_none()
    desc = f"Árbol autogenerado a partir de {total_conditions} entradas del proyecto (Seguridad, Accesos, Neumática/Eléctrico y Estados OK)."
    if existing is not None:
        existing.description = desc
        existing.tree_json = json.dumps(tree_dict)
        tree = existing
    else:
        tree = InterlockTree(
            project_id=project_id,
            name=auto_name,
            description=desc,
            tree_json=json.dumps(tree_dict),
        )
        db.add(tree)
    await db.commit()
    await db.refresh(tree)
    return {
        "id": tree.id,
        "project_id": tree.project_id,
        "name": tree.name,
        "description": tree.description,
        "tree": json.loads(tree.tree_json),
        "condition_count": total_conditions,
    }


@router.patch("/interlocks/{tree_id}")
async def update_interlock(
    project_id: int,
    tree_id: int,
    payload: InterlockUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    tree = await db.get(InterlockTree, tree_id)
    if tree is None or tree.project_id != project_id:
        raise HTTPException(status_code=404, detail="Árbol de enclavamientos no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        tree.name = data["name"].strip()
    if "description" in data and data["description"] is not None:
        tree.description = data["description"]
    if "tree" in data and data["tree"] is not None:
        tree.tree_json = json.dumps(data["tree"])
    await db.commit()
    await db.refresh(tree)
    return {
        "id": tree.id,
        "project_id": tree.project_id,
        "name": tree.name,
        "description": tree.description,
        "tree": json.loads(tree.tree_json),
    }


@router.delete("/interlocks/{tree_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_interlock(project_id: int, tree_id: int, db: AsyncSession = Depends(get_db)) -> None:
    tree = await db.get(InterlockTree, tree_id)
    if tree is None or tree.project_id != project_id:
        raise HTTPException(status_code=404, detail="Árbol de enclavamientos no encontrado")
    await db.delete(tree)
    await db.commit()


@router.get("/interlocks/{tree_id}/evaluate")
async def evaluate_interlock(project_id: int, tree_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    signals = await _load_signals(db, project_id)
    by_id = {s.id: s for s in signals}
    tree = await db.get(InterlockTree, tree_id)
    if tree is None or tree.project_id != project_id:
        raise HTTPException(status_code=404, detail="Árbol de enclavamientos no encontrado")
    rt = await registry.ensure_runtime(project_id, db)
    readings, _ = await rt.polling.poll_once()
    result = evaluate_interlock_tree(json.loads(tree.tree_json), by_id, readings)
    return {
        "id": tree.id,
        "name": tree.name,
        "description": tree.description,
        **result,
    }
