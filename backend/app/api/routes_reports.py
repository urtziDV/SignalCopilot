import json
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes_checklist import ensure_checklist_template
from app.config import settings
from app.db.database import get_db
from app.db.models import (
    Actuator,
    CheckEvent,
    ChecklistItem,
    DriveAsset,
    DriveFaultIntervention,
    ElementAsset,
    NetworkDevice,
    Project,
    RobotAsset,
    SchematicDocument,
    Signal,
    TopologySnapshot,
)
from app.schemas.control import ProjectSummaryResponse
from app.schemas.readiness import PemReadinessResponse
from app.services.pem_readiness import compute_pem_readiness
from app.services.report_generator import (
    compute_project_summary,
    generate_as_built_excel,
    generate_fat_excel,
    generate_fat_pdf,
)

router = APIRouter(prefix="/api/projects/{project_id}", tags=["reports"])


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_")
    return cleaned or "SignalCopilot_PEM"


async def _load_project_bundle(db: AsyncSession, project_id: int) -> tuple[Project, list[Signal], list[CheckEvent]]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    sig_res = await db.execute(
        select(Signal).where(Signal.project_id == project_id).order_by(Signal.io_type, Signal.address, Signal.tag)
    )
    ev_res = await db.execute(
        select(CheckEvent).where(CheckEvent.project_id == project_id).order_by(CheckEvent.created_at.desc())
    )
    return project, list(sig_res.scalars().all()), list(ev_res.scalars().all())


async def _load_checklist(db: AsyncSession, project_id: int) -> list[ChecklistItem]:
    return await ensure_checklist_template(db, project_id, auto_seed=True)


@router.get("/summary", response_model=ProjectSummaryResponse)
async def get_project_summary(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> ProjectSummaryResponse:
    project, signals, events = await _load_project_bundle(db, project_id)
    summary = compute_project_summary(project, signals, events)
    return ProjectSummaryResponse(**summary)


@router.get("/readiness", response_model=PemReadinessResponse)
async def get_pem_readiness(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> PemReadinessResponse:
    project, signals, _events = await _load_project_bundle(db, project_id)
    checklist = await _load_checklist(db, project_id)
    drives = await _load_drives(db, project_id)
    actuators = await _load_actuators(db, project_id)
    robots = await _load_robots(db, project_id)
    devices = await _load_network_devices(db, project_id)
    topology = await _load_topology(db, project_id)
    schematics = await _load_schematics(db, project_id)
    elements = await _load_elements(db, project_id)
    data = compute_pem_readiness(
        project=project,
        signals=signals,
        checklist=checklist,
        drives=drives,
        actuators=actuators,
        robots=robots,
        devices=devices,
        topology=topology,
        schematics=schematics,
        elements=elements,
    )
    return PemReadinessResponse(**data)


async def _load_drives(db: AsyncSession, project_id: int) -> list[DriveAsset]:
    res = await db.execute(
        select(DriveAsset)
        .where(DriveAsset.project_id == project_id)
        .order_by(DriveAsset.drive_category, DriveAsset.tag)
    )
    return list(res.scalars().all())


async def _load_drive_interventions(db: AsyncSession, project_id: int) -> list[DriveFaultIntervention]:
    res = await db.execute(
        select(DriveFaultIntervention)
        .where(DriveFaultIntervention.project_id == project_id)
        .order_by(DriveFaultIntervention.created_at.desc())
    )
    return list(res.scalars().all())


async def _load_actuators(db: AsyncSession, project_id: int) -> list[Actuator]:
    res = await db.execute(
        select(Actuator).where(Actuator.project_id == project_id).order_by(Actuator.id)
    )
    return list(res.scalars().all())


async def _load_robots(db: AsyncSession, project_id: int) -> list[RobotAsset]:
    res = await db.execute(
        select(RobotAsset).where(RobotAsset.project_id == project_id).order_by(RobotAsset.tag)
    )
    return list(res.scalars().all())


async def _load_network_devices(db: AsyncSession, project_id: int) -> list[NetworkDevice]:
    res = await db.execute(
        select(NetworkDevice)
        .where(NetworkDevice.project_id == project_id)
        .order_by(NetworkDevice.category, NetworkDevice.ip_address, NetworkDevice.id)
    )
    return list(res.scalars().all())


async def _load_schematics(db: AsyncSession, project_id: int) -> list[SchematicDocument]:
    res = await db.execute(
        select(SchematicDocument)
        .where(SchematicDocument.project_id == project_id)
        .order_by(SchematicDocument.created_at, SchematicDocument.id)
    )
    return list(res.scalars().all())


async def _load_elements(db: AsyncSession, project_id: int) -> list[ElementAsset]:
    res = await db.execute(
        select(ElementAsset)
        .where(ElementAsset.project_id == project_id)
        .order_by(ElementAsset.zone, ElementAsset.element_type, ElementAsset.element_group, ElementAsset.number)
    )
    return list(res.scalars().all())


async def _load_topology(db: AsyncSession, project_id: int) -> dict | None:
    res = await db.execute(
        select(TopologySnapshot)
        .where(TopologySnapshot.project_id == project_id)
        .order_by(TopologySnapshot.created_at.desc())
        .limit(1)
    )
    row = res.scalars().first()
    if row is None:
        return None
    try:
        data = json.loads(row.data_json or "{}")
        if isinstance(data, dict):
            data.setdefault("scanned_at", row.created_at.isoformat() if row.created_at else None)
            return data
    except Exception:
        pass
    return None


@router.get("/reports/excel")
async def download_excel_report(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    project, signals, events = await _load_project_bundle(db, project_id)
    checklist = await _load_checklist(db, project_id)
    drives = await _load_drives(db, project_id)
    robots = await _load_robots(db, project_id)
    topology = await _load_topology(db, project_id)
    interventions = await _load_drive_interventions(db, project_id)
    data = generate_fat_excel(
        project,
        signals,
        events,
        checklist=checklist,
        drives=drives,
        robots=robots,
        topology=topology,
        interventions=interventions,
    )
    fname = f"PEM_{_safe_filename(project.name)}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/reports/as-built-excel")
async def download_as_built_excel(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    project, signals, _events = await _load_project_bundle(db, project_id)
    checklist = await _load_checklist(db, project_id)
    drives = await _load_drives(db, project_id)
    actuators = await _load_actuators(db, project_id)
    robots = await _load_robots(db, project_id)
    topology = await _load_topology(db, project_id)
    data = generate_as_built_excel(
        project, signals, actuators, drives, checklist, robots=robots, topology=topology
    )
    fname = f"AsBuilt_{_safe_filename(project.name)}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/reports/pdf")
async def download_pdf_report(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> Response:
    project, signals, events = await _load_project_bundle(db, project_id)
    checklist = await _load_checklist(db, project_id)
    drives = await _load_drives(db, project_id)
    robots = await _load_robots(db, project_id)
    topology = await _load_topology(db, project_id)
    interventions = await _load_drive_interventions(db, project_id)
    data = generate_fat_pdf(
        project,
        signals,
        events,
        settings.UPLOADS_DIR,
        checklist=checklist,
        drives=drives,
        robots=robots,
        topology=topology,
        interventions=interventions,
    )
    fname = f"PEM_{_safe_filename(project.name)}.pdf"
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
