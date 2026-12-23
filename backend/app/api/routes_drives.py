import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import DriveAsset, Project
from app.services.drive_detection import detect_drive_features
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
) -> list[dict]:
    return search_drive_faults(query=q, vendor=vendor, category=category)
