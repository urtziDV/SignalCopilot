from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import ElementAsset, Project

router = APIRouter(prefix="/api", tags=["elements"])


class ElementUpdate(BaseModel):
    test_io: bool | None = None
    test_prog: bool | None = None
    test_hmi: bool | None = None


def _element_to_dict(element: ElementAsset) -> dict[str, Any]:
    return {
        "id": element.id,
        "project_id": element.project_id,
        "element_type": element.element_type,
        "element_group": element.element_group,
        "number": element.number,
        "name": element.name,
        "description": element.description,
        "hmi_tag": element.hmi_tag,
        "zone": element.zone,
        "program_ref": element.program_ref,
        "source_sheet": element.source_sheet,
        "test_io": element.test_io,
        "test_prog": element.test_prog,
        "test_hmi": element.test_hmi,
        "updated_at": element.updated_at.isoformat() if element.updated_at else None,
    }


def _zone_sort_key(value: str) -> tuple[int, int | str]:
    try:
        return (0, int(value))
    except (TypeError, ValueError):
        return (1, value)


def _progress(items: list[ElementAsset]) -> dict[str, Any]:
    tests_done = 0
    tests_total = 0
    for element in items:
        for value in (element.test_io, element.test_prog, element.test_hmi):
            if value is None:
                continue
            tests_total += 1
            if value:
                tests_done += 1
    pct = round((tests_done / tests_total) * 100, 1) if tests_total else 0.0
    return {
        "elements": len(items),
        "tests_done": tests_done,
        "tests_total": tests_total,
        "pct": pct,
    }


@router.get("/projects/{project_id}/elements")
async def list_project_elements(project_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    rows = list(
        (
            await db.execute(
                select(ElementAsset)
                .where(ElementAsset.project_id == project_id)
                .order_by(ElementAsset.zone, ElementAsset.element_type, ElementAsset.element_group, ElementAsset.number)
            )
        )
        .scalars()
        .all()
    )

    zone_labels: dict[str, str] = {}
    for element in rows:
        if element.element_type == "ZONA":
            label = (element.description or element.name or "").strip()
            if label:
                zone_labels[element.zone or element.number] = label

    groups: dict[str, list[ElementAsset]] = {}
    for element in rows:
        groups.setdefault(element.zone or "", []).append(element)

    zones: list[dict[str, Any]] = []
    for zone, zone_elements in sorted(groups.items(), key=lambda kv: _zone_sort_key(kv[0])):
        by_type: dict[str, int] = {}
        for element in zone_elements:
            by_type[element.element_type] = by_type.get(element.element_type, 0) + 1
        zones.append(
            {
                "zone": zone,
                "label": zone_labels.get(zone) or (f"Zona {zone}" if zone else "Sin zona"),
                "by_type": by_type,
                **_progress(zone_elements),
            }
        )

    elements = []
    for element in rows:
        item = _element_to_dict(element)
        item["zone_label"] = zone_labels.get(element.zone or "") or (
            f"Zona {element.zone}" if element.zone else "Sin zona"
        )
        elements.append(item)

    return {
        "project_id": project_id,
        "elements": elements,
        "zones": zones,
        "summary": _progress(rows),
    }


@router.patch("/elements/{element_id}")
async def update_element(
    element_id: int,
    payload: ElementUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    element = await db.get(ElementAsset, element_id)
    if element is None:
        raise HTTPException(status_code=404, detail="Elemento no encontrado")
    data = payload.model_dump(exclude_unset=True)
    for key in ("test_io", "test_prog", "test_hmi"):
        if key in data:
            setattr(element, key, data[key])
    await db.commit()
    await db.refresh(element)
    return _element_to_dict(element)
