"""Project 3D layout: nodes, positions and extraction from schematic layout pages."""

from __future__ import annotations

import json
import math
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import (
    DriveAsset,
    ElementAsset,
    LayoutPosition,
    Project,
    RobotAsset,
    SchematicDocument,
    Signal,
)
from app.services.layout_extractor import (
    clean_variant,
    extract_layout_positions,
    layout_page_candidates,
)

router = APIRouter(prefix="/api", tags=["layout"])


class LayoutPositionInput(BaseModel):
    node_key: str = Field(..., min_length=1, max_length=80)
    x: float
    y: float
    z: float = 0.0


class LayoutSaveRequest(BaseModel):
    positions: list[LayoutPositionInput] = Field(default_factory=list)


class LayoutImportRequest(BaseModel):
    doc_id: int | None = None
    pages: list[int] | None = None


def _signal_node(s: Signal) -> dict[str, Any]:
    return {
        "node_key": f"signal:{s.id}",
        "kind": "signal",
        "subtype": s.io_type,
        "tag": s.tag,
        "name": s.tag,
        "description": s.description,
        "zone": s.cabinet or s.bus_master or s.module or "General",
        "signal_id": s.id,
        "io_type": s.io_type,
        "address": s.address,
        "plc_ref": s.plc_ref,
        "data_type": s.data_type,
        "normal_state": s.normal_state,
        "is_safety": s.is_safety,
        "bus_type": s.bus_type,
        "bus_master": s.bus_master,
        "bus_node_address": s.bus_node_address,
        "wire_number": s.wire_number,
        "module": s.module,
        "channel": s.channel,
        "check_status": s.check_status,
    }


def _element_node(e: ElementAsset) -> dict[str, Any]:
    return {
        "node_key": f"element:{e.id}",
        "kind": "element",
        "subtype": e.element_type,
        "tag": e.number or e.hmi_tag or e.name,
        "name": e.name or e.description,
        "description": e.description,
        "zone": e.zone or "General",
        "element_id": e.id,
        "element_type": e.element_type,
        "element_group": e.element_group,
        "number": e.number,
        "hmi_tag": e.hmi_tag,
        "program_ref": e.program_ref,
        "source_sheet": e.source_sheet,
        "test_io": e.test_io,
        "test_prog": e.test_prog,
        "test_hmi": e.test_hmi,
    }


def _drive_node(d: DriveAsset) -> dict[str, Any]:
    return {
        "node_key": f"drive:{d.id}",
        "kind": "drive",
        "subtype": d.drive_category,
        "tag": d.tag,
        "name": d.name or d.tag,
        "description": d.name,
        "zone": "Accionamientos",
        "drive_id": d.id,
        "drive_category": d.drive_category,
        "vendor": d.vendor,
        "model": d.model,
        "plc_ref": d.plc_ref,
    }


def _robot_node(r: RobotAsset) -> dict[str, Any]:
    return {
        "node_key": f"robot:{r.id}",
        "kind": "robot",
        "subtype": r.brand or "robot",
        "tag": r.tag,
        "name": r.name or r.tag,
        "description": f"{r.brand.upper()} · {r.protocol.upper()}",
        "zone": "Robots",
        "robot_id": r.id,
        "brand": r.brand,
        "protocol": r.protocol,
        "host": r.host,
        "port": r.port,
    }


async def _load_nodes(db: AsyncSession, project_id: int) -> list[dict[str, Any]]:
    signals = (await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.id))).scalars().all()
    elements = (await db.execute(select(ElementAsset).where(ElementAsset.project_id == project_id).order_by(ElementAsset.id))).scalars().all()
    drives = (await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.id))).scalars().all()
    robots = (await db.execute(select(RobotAsset).where(RobotAsset.project_id == project_id).order_by(RobotAsset.id))).scalars().all()
    nodes: list[dict[str, Any]] = []
    nodes.extend(_signal_node(s) for s in signals)
    nodes.extend(_element_node(e) for e in elements)
    nodes.extend(_drive_node(d) for d in drives)
    nodes.extend(_robot_node(r) for r in robots)
    return nodes


def _apply_auto_layout(nodes: list[dict[str, Any]]) -> None:
    groups: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        groups.setdefault(str(node.get("zone") or "General"), []).append(node)
    zones = sorted(groups, key=lambda z: z.casefold())
    if not zones:
        return
    zone_cols = max(1, math.ceil(math.sqrt(len(zones))))
    zone_rows = math.ceil(len(zones) / zone_cols)
    cell_w = 1000.0 / zone_cols
    cell_h = 1000.0 / zone_rows
    for zi, zone in enumerate(zones):
        items = groups[zone]
        zx = (zi % zone_cols) * cell_w
        zy = (zi // zone_cols) * cell_h
        inner_cols = max(1, math.ceil(math.sqrt(len(items))))
        inner_rows = math.ceil(len(items) / inner_cols)
        step_x = cell_w / max(inner_cols, 1)
        step_y = cell_h / max(inner_rows, 1)
        for idx, node in enumerate(items):
            col = idx % inner_cols
            row = idx // inner_cols
            node["x"] = round(zx + step_x * (col + 0.5), 1)
            node["y"] = round(zy + step_y * (row + 0.5), 1)


def _collect_layout_pages(docs: list[SchematicDocument]) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    for doc in docs:
        try:
            bookmarks = json.loads(doc.bookmarks_json or "[]")
        except (TypeError, ValueError):
            bookmarks = []
        for candidate in layout_page_candidates(bookmarks):
            pages.append(
                {
                    "doc_id": doc.id,
                    "filename": doc.filename,
                    "page": candidate["page"],
                    "title": candidate["title"],
                    "section": candidate["section"],
                }
            )
    return pages


def _node_variants(nodes: list[dict[str, Any]]) -> dict[str, list[str]]:
    variants: dict[str, list[str]] = {}
    for node in nodes:
        values = [str(node.get("tag") or ""), str(node.get("name") or "")]
        if node["kind"] == "signal":
            values.extend(
                [
                    str(node.get("wire_number") or ""),
                    str(node.get("module") or ""),
                    str(node.get("plc_ref") or ""),
                ]
            )
            tag = str(node.get("tag") or "")
            if "_" in tag:
                values.append(tag.split("_", 1)[1])
        elif node["kind"] == "element":
            values.extend(
                [
                    str(node.get("number") or ""),
                    str(node.get("hmi_tag") or ""),
                    str(node.get("element_group") or ""),
                ]
            )
        variants[node["node_key"]] = [v for v in values if len(clean_variant(v)) >= 3]
    return variants


async def _layout_payload(db: AsyncSession, project_id: int) -> dict[str, Any]:
    nodes = await _load_nodes(db, project_id)
    _apply_auto_layout(nodes)
    stored_rows = (
        await db.execute(select(LayoutPosition).where(LayoutPosition.project_id == project_id))
    ).scalars().all()
    stored = {row.node_key: row for row in stored_rows}
    positioned = 0
    for node in nodes:
        row = stored.get(node["node_key"])
        if row is not None:
            node["x"] = round(row.x, 1)
            node["y"] = round(row.y, 1)
            node["z"] = round(row.z, 1)
            node["page"] = row.page
            node["doc_id"] = row.doc_id
            node["source"] = row.source
            if row.source != "auto":
                positioned += 1
        else:
            node["z"] = 0.0
            node["page"] = None
            node["doc_id"] = None
            node["source"] = "auto"
    docs = (await db.execute(select(SchematicDocument).where(SchematicDocument.project_id == project_id))).scalars().all()
    pages = _collect_layout_pages(list(docs))
    summary = {
        "total": len(nodes),
        "signals": sum(1 for n in nodes if n["kind"] == "signal"),
        "elements": sum(1 for n in nodes if n["kind"] == "element"),
        "drives": sum(1 for n in nodes if n["kind"] == "drive"),
        "robots": sum(1 for n in nodes if n["kind"] == "robot"),
        "positioned": positioned,
    }
    return {
        "nodes": nodes,
        "pages": pages,
        "summary": summary,
        "has_schematic_pages": bool(pages),
    }


@router.get("/projects/{project_id}/layout")
async def get_layout(project_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return await _layout_payload(db, project_id)


@router.put("/projects/{project_id}/layout/positions")
async def save_layout_positions(
    project_id: int, payload: LayoutSaveRequest, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    existing_rows = (
        await db.execute(select(LayoutPosition).where(LayoutPosition.project_id == project_id))
    ).scalars().all()
    existing = {row.node_key: row for row in existing_rows}
    saved = 0
    for item in payload.positions:
        row = existing.get(item.node_key)
        if row is None:
            row = LayoutPosition(project_id=project_id, node_key=item.node_key)
            db.add(row)
            existing[item.node_key] = row
        row.x = float(item.x)
        row.y = float(item.y)
        row.z = float(item.z)
        row.source = "manual"
        saved += 1
    await db.commit()
    return {"status": "ok", "saved": saved}


@router.delete("/projects/{project_id}/layout/positions")
async def reset_layout_positions(project_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    res = await db.execute(delete(LayoutPosition).where(LayoutPosition.project_id == project_id))
    await db.commit()
    return {"status": "ok", "deleted": int(res.rowcount or 0)}


@router.post("/projects/{project_id}/layout/import-pdf")
async def import_layout_from_pdf(
    project_id: int, payload: LayoutImportRequest, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    docs_query = select(SchematicDocument).where(SchematicDocument.project_id == project_id)
    if payload.doc_id is not None:
        docs_query = docs_query.where(SchematicDocument.id == payload.doc_id)
    docs = list((await db.execute(docs_query)).scalars().all())
    if not docs:
        raise HTTPException(status_code=400, detail="El proyecto no tiene esquemas PDF")
    candidates = _collect_layout_pages(docs)
    if payload.pages is not None:
        wanted = {int(p) for p in payload.pages}
        candidates = [c for c in candidates if c["page"] in wanted]
    if not candidates:
        return {
            "matched": 0,
            "positions_saved": 0,
            "pages_scanned": 0,
            "page_stats": [],
            "message": "No se han encontrado hojas de layout de instalación en los esquemas.",
        }
    by_doc = {doc.id: doc for doc in docs}
    pdf_pages = [
        {
            "doc_id": page["doc_id"],
            "path": by_doc[page["doc_id"]].stored_path,
            "page": page["page"],
            "title": page["title"],
        }
        for page in candidates
        if page["doc_id"] in by_doc
    ]
    nodes = await _load_nodes(db, project_id)
    variants = _node_variants(nodes)
    positions, page_stats = extract_layout_positions(pdf_pages, variants)

    existing_rows = (
        await db.execute(select(LayoutPosition).where(LayoutPosition.project_id == project_id))
    ).scalars().all()
    existing = {row.node_key: row for row in existing_rows}
    for node_key, pos in positions.items():
        row = existing.get(node_key)
        if row is None:
            row = LayoutPosition(project_id=project_id, node_key=node_key)
            db.add(row)
        row.x = float(pos["x"])
        row.y = float(pos["y"])
        row.z = 0.0
        row.page = int(pos["page"])
        row.doc_id = int(pos["doc_id"])
        row.source = "schematic"
    await db.commit()
    return {
        "matched": len(positions),
        "positions_saved": len(positions),
        "pages_scanned": len(pdf_pages),
        "page_stats": page_stats,
        "message": (
            f"{len(positions)} elementos colocados desde {len(pdf_pages)} hoja(s) de layout."
            if positions
            else "No se han encontrado nomenclaturas del proyecto en las hojas de layout."
        ),
    }
