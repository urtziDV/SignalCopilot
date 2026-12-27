from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import ChecklistItem, Project

router = APIRouter(prefix="/api/projects/{project_id}/checklist", tags=["checklist"])

ChecklistStatus = Literal["PENDING", "OK", "NOK", "NA"]

DEFAULT_CHECKLIST_TEMPLATE: list[tuple[str, str]] = [
    ("Seguridad", "Setas de emergencia probadas una a una (corte efectivo y rearme correcto)"),
    ("Seguridad", "Puertas, microrruptores y barreras de seguridad verificados (parada inmediata)"),
    ("Seguridad", "Relés de seguridad / PLC F-Safety sin fallos activos y canales EDM OK"),
    ("Seguridad", "Rearme de seguridad requiere flanco positivo y zona despejada"),
    ("Eléctrico & Neumática", "Tensiones de alimentación verificadas (400 VAC / 230 VAC / 24 VDC)"),
    ("Eléctrico & Neumática", "Protecciones térmicas, magnetotérmicos y fusibles ajustados a placa"),
    ("Eléctrico & Neumática", "Presión de aire principal estable y presostato NC sano (1)"),
    ("Eléctrico & Neumática", "Fugas de aire descartadas y reguladores de escape ajustados"),
    ("Motores & Ejes", "Sentido de giro comprobado en todos los motores (PLC.MOT[X])"),
    ("Motores & Ejes", "Fines de carrera, referencias/homing y límites software de servos OK"),
    ("Motores & Ejes", "Frenos de ejes verticales y autotune de servos verificados"),
    ("Comunicaciones", "Sin IPs ni NameOfStation duplicados en PROFINET / Ethernet"),
    ("Comunicaciones", "Red ASi sin esclavos en Dirección 0 y sin fallos periféricos"),
    ("Comunicaciones", "IO-Link / EtherCAT sin errores RX/CRC ni dispositivos ausentes"),
]

SAFETY_COMMISSIONING_SECTION = "Puesta en marcha segura"
SAFETY_COMMISSIONING_TEMPLATE: list[tuple[str, str]] = [
    (SAFETY_COMMISSIONING_SECTION, "¿Están todas las funciones de safety validadas?"),
    (SAFETY_COMMISSIONING_SECTION, "¿Se ha probado cada acceso?"),
    (SAFETY_COMMISSIONING_SECTION, "¿Se ha probado cada seta de emergencia?"),
    (SAFETY_COMMISSIONING_SECTION, "¿Se ha probado el reset?"),
    (SAFETY_COMMISSIONING_SECTION, "¿Se ha probado con carga y sin carga?"),
    (SAFETY_COMMISSIONING_SECTION, "¿Está registrado y firmado?"),
]
DEFAULT_CHECKLIST_TEMPLATE += SAFETY_COMMISSIONING_TEMPLATE


class ChecklistCreate(BaseModel):
    section: str = Field(default="General", min_length=1, max_length=100)
    title: str = Field(..., min_length=1, max_length=300)
    notes: str = Field(default="", max_length=1000)


class ChecklistUpdate(BaseModel):
    section: str | None = Field(default=None, min_length=1, max_length=100)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    status: ChecklistStatus | None = None
    notes: str | None = Field(default=None, max_length=1000)
    checked_by: str | None = Field(default=None, max_length=120)


def _item_to_dict(c: ChecklistItem) -> dict[str, Any]:
    return {
        "id": c.id,
        "project_id": c.project_id,
        "section": c.section,
        "title": c.title,
        "status": c.status,
        "notes": c.notes,
        "checked_by": c.checked_by,
        "checked_at": c.checked_at.isoformat() if c.checked_at else None,
        "sort_order": c.sort_order,
    }


def _build_checklist_summary(items: list[ChecklistItem]) -> dict[str, Any]:
    total = len(items)
    ok = sum(1 for i in items if i.status == "OK")
    nok = sum(1 for i in items if i.status == "NOK")
    na = sum(1 for i in items if i.status == "NA")
    pending = sum(1 for i in items if i.status == "PENDING")
    denom = max(1, total - na)
    pct = round(((ok) / denom) * 100.0, 1) if total > 0 else 0.0
    return {
        "total": total,
        "ok": ok,
        "nok": nok,
        "na": na,
        "pending": pending,
        "progress_pct": pct,
    }


async def _ensure_project(db: AsyncSession, project_id: int) -> None:
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")


async def ensure_checklist_template(
    db: AsyncSession,
    project_id: int,
    auto_seed: bool = True,
) -> list[ChecklistItem]:
    """Ensure the standard checklist and the safety commissioning section exist."""
    res = await db.execute(
        select(ChecklistItem)
        .where(ChecklistItem.project_id == project_id)
        .order_by(ChecklistItem.sort_order, ChecklistItem.id)
    )
    items = list(res.scalars().all())
    if not auto_seed:
        return items

    additions: list[tuple[int, tuple[str, str]]] = []
    if not items:
        additions = [(idx, entry) for idx, entry in enumerate(DEFAULT_CHECKLIST_TEMPLATE)]
    elif not any(item.section == SAFETY_COMMISSIONING_SECTION for item in items):
        next_order = max(item.sort_order for item in items) + 1
        additions = [(next_order + idx, entry) for idx, entry in enumerate(SAFETY_COMMISSIONING_TEMPLATE)]

    if not additions:
        return items

    for order, (section, title) in additions:
        db.add(ChecklistItem(project_id=project_id, section=section, title=title, sort_order=order))
    await db.commit()
    res = await db.execute(
        select(ChecklistItem)
        .where(ChecklistItem.project_id == project_id)
        .order_by(ChecklistItem.sort_order, ChecklistItem.id)
    )
    return list(res.scalars().all())


@router.get("")
async def list_checklist(
    project_id: int,
    auto_seed: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _ensure_project(db, project_id)
    items = await ensure_checklist_template(db, project_id, auto_seed)
    return {
        "items": [_item_to_dict(i) for i in items],
        "summary": _build_checklist_summary(items),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_checklist_item(
    project_id: int,
    payload: ChecklistCreate,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _ensure_project(db, project_id)
    res = await db.execute(
        select(ChecklistItem.sort_order).where(ChecklistItem.project_id == project_id)
    )
    existing_orders = list(res.scalars().all())
    next_order = (max(existing_orders) + 1) if existing_orders else 0
    item = ChecklistItem(
        project_id=project_id,
        section=payload.section.strip(),
        title=payload.title.strip(),
        notes=payload.notes.strip(),
        sort_order=next_order,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return _item_to_dict(item)


@router.patch("/{item_id}")
async def update_checklist_item(
    project_id: int,
    item_id: int,
    payload: ChecklistUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    item = await db.get(ChecklistItem, item_id)
    if item is None or item.project_id != project_id:
        raise HTTPException(status_code=404, detail="Punto de checklist no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if "section" in data and data["section"] is not None:
        item.section = data["section"].strip()
    if "title" in data and data["title"] is not None:
        item.title = data["title"].strip()
    if "notes" in data and data["notes"] is not None:
        item.notes = data["notes"].strip()
    if "checked_by" in data and data["checked_by"] is not None:
        item.checked_by = data["checked_by"].strip()
    if "status" in data and data["status"] is not None:
        item.status = data["status"]
        item.checked_at = datetime.now(timezone.utc) if data["status"] != "PENDING" else None
    await db.commit()
    await db.refresh(item)
    return _item_to_dict(item)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_checklist_item(
    project_id: int,
    item_id: int,
    db: AsyncSession = Depends(get_db),
) -> None:
    item = await db.get(ChecklistItem, item_id)
    if item is None or item.project_id != project_id:
        raise HTTPException(status_code=404, detail="Punto de checklist no encontrado")
    await db.delete(item)
    await db.commit()
