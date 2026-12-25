import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import DriveAsset, DriveFaultIntervention, Project
from app.services.drive_detection import detect_drive_features
from app.services.drive_fault_library import FAULT_DB, get_drive_fault
from app.services.drives import evaluate_drive_sizing, get_drive_playbook, search_drive_faults

router = APIRouter(prefix="/api", tags=["drives"])


class DriveCreate(BaseModel):
    tag: str = Field(..., min_length=1, max_length=120)
    plc_ref: str = Field(default="", max_length=80)
    name: str = ""
    drive_category: Literal["servo", "vfd"] = "vfd"
    vendor: Literal["siemens", "omron", "lenze"] = "siemens"
    model: str = ""
    reference: str = ""
    ip_address: str = ""
    motor_power_kw: float = 0.75
    rated_torque_nm: float = 2.4
    peak_torque_nm: float = 7.2
    rated_rpm: float = 3000.0
    motor_inertia_kgcm2: float = 0.5
    load_inertia_kgcm2: float = 1.5
    gear_ratio: float = 1.0
    load_torque_nm: float = 0.5
    accel_time_sec: float = 0.3
    vertical_axis: bool = False
    notes: str = ""


class DriveUpdate(BaseModel):
    name: str | None = None
    plc_ref: str | None = None
    model: str | None = None
    reference: str | None = None
    ip_address: str | None = None
    motor_power_kw: float | None = None
    rated_torque_nm: float | None = None
    peak_torque_nm: float | None = None
    rated_rpm: float | None = None
    motor_inertia_kgcm2: float | None = None
    load_inertia_kgcm2: float | None = None
    gear_ratio: float | None = None
    load_torque_nm: float | None = None
    accel_time_sec: float | None = None
    vertical_axis: bool | None = None
    commissioning_status: Literal["PENDING", "WIRING_OK", "TUNED", "FAULT"] | None = None
    rated_current_a: float | None = None
    measured_current_a: float | None = None
    rotation_status: Literal["PENDING", "OK", "INVERTED"] | None = None
    brake_ok: bool | None = None
    thermal_ok: bool | None = None
    motor_notes: str | None = None
    checklist: dict[str, bool] | None = None
    notes: str | None = None


class SizingRequest(BaseModel):
    motor_power_kw: float = 0.75
    rated_torque_nm: float = 2.4
    peak_torque_nm: float = 7.2
    rated_rpm: float = 3000.0
    motor_inertia_kgcm2: float = 0.5
    load_inertia_kgcm2: float = 1.5
    gear_ratio: float = 1.0
    load_torque_nm: float = 0.5
    accel_time_sec: float = 0.3
    vertical_axis: bool = False


class DriveInterventionCreate(BaseModel):
    drive_id: int | None = None
    fault_id: str = Field(default="", max_length=120)
    checks: list[str] = Field(default_factory=list)
    resolution: str = ""
    notes: str = ""
    technician: str = Field(default="", max_length=160)
    resolved: bool = True


class DriveInterventionUpdate(BaseModel):
    checks: list[str] | None = None
    resolution: str | None = None
    notes: str | None = None
    technician: str | None = Field(default=None, max_length=160)
    resolved: bool | None = None


def _drive_to_dict(d: DriveAsset) -> dict:
    sizing = evaluate_drive_sizing(
        motor_power_kw=d.motor_power_kw,
        rated_torque_nm=d.rated_torque_nm,
        peak_torque_nm=d.peak_torque_nm,
        rated_rpm=d.rated_rpm,
        motor_inertia_kgcm2=d.motor_inertia_kgcm2,
        load_inertia_kgcm2=d.load_inertia_kgcm2,
        gear_ratio=d.gear_ratio,
        load_torque_nm=d.load_torque_nm,
        accel_time_sec=d.accel_time_sec,
        vertical_axis=d.vertical_axis,
    )
    try:
        checklist = json.loads(d.checklist_json or "{}")
    except json.JSONDecodeError:
        checklist = {}
    return {
        "id": d.id,
        "project_id": d.project_id,
        "tag": d.tag,
        "plc_ref": d.plc_ref or "",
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
        "vertical_axis": d.vertical_axis,
        "commissioning_status": d.commissioning_status,
        "rated_current_a": d.rated_current_a,
        "measured_current_a": d.measured_current_a,
        "rotation_status": d.rotation_status or "PENDING",
        "brake_ok": d.brake_ok,
        "thermal_ok": d.thermal_ok,
        "motor_notes": d.motor_notes or "",
        "checklist": checklist,
        "notes": d.notes,
        "sizing": sizing,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


@router.get("/projects/{project_id}/drives")
async def list_project_drives(project_id: int, db: AsyncSession = Depends(get_db)) -> list[dict]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.drive_category, DriveAsset.tag))
    return [_drive_to_dict(d) for d in res.scalars().all()]


@router.get("/projects/{project_id}/drives/detection")
async def detect_project_drives(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """Auto-detect brake/thermistor from schematic page text and project signals."""
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return await detect_drive_features(db, project_id)


@router.post("/projects/{project_id}/drives", status_code=status.HTTP_201_CREATED)
async def create_project_drive(
    project_id: int,
    payload: DriveCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    drive = DriveAsset(project_id=project_id, **payload.model_dump())
    db.add(drive)
    await db.commit()
    await db.refresh(drive)
    return _drive_to_dict(drive)


@router.patch("/drives/{drive_id}")
async def update_drive(
    drive_id: int,
    payload: DriveUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    drive = await db.get(DriveAsset, drive_id)
    if drive is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if "checklist" in data and data["checklist"] is not None:
        drive.checklist_json = json.dumps(data.pop("checklist"))
    elif "checklist" in data:
        data.pop("checklist")
    for k, v in data.items():
        setattr(drive, k, v)
    await db.commit()
    await db.refresh(drive)
    return _drive_to_dict(drive)


@router.delete("/drives/{drive_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_drive(drive_id: int, db: AsyncSession = Depends(get_db)) -> None:
    drive = await db.get(DriveAsset, drive_id)
    if drive is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")
    await db.delete(drive)
    await db.commit()


@router.post("/drives/sizing/evaluate")
async def evaluate_sizing_endpoint(payload: SizingRequest) -> dict:
    return evaluate_drive_sizing(**payload.model_dump())


@router.get("/drives/playbook")
async def get_playbook_endpoint(
    category: str = Query(default="vfd"),
    vendor: str = Query(default="siemens"),
    model: str = Query(default=""),
) -> dict:
    return get_drive_playbook(category, vendor, model)


@router.get("/drives/faults")
async def get_faults_endpoint(
    q: str = Query(default=""),
    vendor: str = Query(default=""),
    category: str = Query(default=""),
    family: str = Query(default=""),
    event_type: str = Query(default=""),
) -> list[dict]:
    return search_drive_faults(
        query=q,
        vendor=vendor,
        category=category,
        family=family,
        event_type=event_type,
    )


@router.get("/drives/faults/meta")
async def get_faults_meta_endpoint() -> dict:
    families = sorted({family for item in FAULT_DB for family in item.get("families", [])})
    sources = sorted(
        {
            (item.get("source_title", ""), item.get("source_version", ""), item.get("source_kind", ""))
            for item in FAULT_DB
            if item.get("source_title")
        }
    )
    return {
        "total": len(FAULT_DB),
        "vendors": ["siemens", "omron", "lenze"],
        "categories": ["servo", "vfd"],
        "families": families,
        "event_types": ["fault", "warning", "symptom"],
        "sources": [
            {"title": title, "version": version, "kind": kind} for title, version, kind in sources
        ],
        "reviewed_at": max((item.get("reviewed_at", "") for item in FAULT_DB), default=""),
    }


def _resolve_fault(fault_id: str, code: str = "", vendor: str = "", category: str = "") -> dict | None:
    fault = get_drive_fault(fault_id) if fault_id else None
    if fault is not None:
        return fault
    if code:
        matches = search_drive_faults(query=code, vendor=vendor, category=category)
        exact = [item for item in matches if item.get("code", "").lower() == code.strip().lower()]
        if exact:
            return exact[0]
        if matches:
            return matches[0]
    return None


def _intervention_to_dict(
    row: DriveFaultIntervention,
    drive: DriveAsset | None = None,
) -> dict:
    try:
        checks = json.loads(row.checks_json or "[]")
        if not isinstance(checks, list):
            checks = []
    except json.JSONDecodeError:
        checks = []
    return {
        "id": row.id,
        "project_id": row.project_id,
        "drive_id": row.drive_id,
        "drive_tag": drive.tag if drive else "",
        "drive_name": drive.name if drive else "",
        "drive_model": f"{drive.vendor} {drive.model}".strip() if drive else "",
        "fault_id": row.fault_id,
        "fault_code": row.fault_code,
        "fault_title": row.fault_title,
        "fault_vendor": row.fault_vendor,
        "fault_family": row.fault_family,
        "fault_category": row.fault_category,
        "fault_event_type": row.fault_event_type,
        "source_title": row.source_title,
        "source_url": row.source_url,
        "source_version": row.source_version,
        "checks": checks,
        "resolution": row.resolution,
        "notes": row.notes,
        "technician": row.technician,
        "resolved": row.resolved,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
    }


@router.get("/projects/{project_id}/drive-interventions")
async def list_drive_interventions(
    project_id: int,
    drive_id: int | None = Query(default=None),
    fault_id: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    query = select(DriveFaultIntervention).where(DriveFaultIntervention.project_id == project_id)
    if drive_id is not None:
        query = query.where(DriveFaultIntervention.drive_id == drive_id)
    if fault_id:
        query = query.where(DriveFaultIntervention.fault_id == fault_id)
    query = query.order_by(DriveFaultIntervention.created_at.desc()).limit(limit)
    rows = list((await db.execute(query)).scalars().all())
    drive_ids = {row.drive_id for row in rows if row.drive_id is not None}
    drives: dict[int, DriveAsset] = {}
    if drive_ids:
        drive_rows = await db.execute(select(DriveAsset).where(DriveAsset.id.in_(drive_ids)))
        drives = {drive.id: drive for drive in drive_rows.scalars().all()}
    return [_intervention_to_dict(row, drives.get(row.drive_id)) for row in rows]


@router.post("/projects/{project_id}/drive-interventions", status_code=status.HTTP_201_CREATED)
async def create_drive_intervention(
    project_id: int,
    payload: DriveInterventionCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    drive: DriveAsset | None = None
    if payload.drive_id is not None:
        drive = await db.get(DriveAsset, payload.drive_id)
        if drive is None or drive.project_id != project_id:
            raise HTTPException(status_code=404, detail="Equipo no encontrado en el proyecto")
    fault = _resolve_fault(payload.fault_id)
    if fault is None:
        raise HTTPException(status_code=404, detail="Fallo no encontrado en la biblioteca")
    now = datetime.now(timezone.utc)
    row = DriveFaultIntervention(
        project_id=project_id,
        drive_id=drive.id if drive else None,
        fault_id=fault.get("id", ""),
        fault_code=fault.get("code", ""),
        fault_title=fault.get("title", ""),
        fault_vendor=fault.get("vendor", ""),
        fault_family=fault.get("family", ""),
        fault_category=fault.get("category", ""),
        fault_event_type=fault.get("event_type", ""),
        source_title=fault.get("source_title", ""),
        source_url=fault.get("source_url", ""),
        source_version=fault.get("source_version", ""),
        checks_json=json.dumps(payload.checks, ensure_ascii=False),
        resolution=payload.resolution,
        notes=payload.notes,
        technician=payload.technician,
        resolved=payload.resolved,
        resolved_at=now if payload.resolved else None,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _intervention_to_dict(row, drive)


@router.patch("/drive-interventions/{intervention_id}")
async def update_drive_intervention(
    intervention_id: int,
    payload: DriveInterventionUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.get(DriveFaultIntervention, intervention_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Intervención no encontrada")
    data = payload.model_dump(exclude_unset=True)
    if "checks" in data and data["checks"] is not None:
        row.checks_json = json.dumps(data.pop("checks"), ensure_ascii=False)
    elif "checks" in data:
        data.pop("checks")
    if "resolved" in data and data["resolved"] is not None:
        row.resolved_at = datetime.now(timezone.utc) if data["resolved"] else None
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    drive = await db.get(DriveAsset, row.drive_id) if row.drive_id else None
    return _intervention_to_dict(row, drive)


@router.delete("/drive-interventions/{intervention_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_drive_intervention(intervention_id: int, db: AsyncSession = Depends(get_db)) -> None:
    row = await db.get(DriveFaultIntervention, intervention_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Intervención no encontrada")
    await db.delete(row)
    await db.commit()
