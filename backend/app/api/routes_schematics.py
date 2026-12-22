import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import get_db
from app.db.models import Project, SchematicDocument
from app.services.schematic_indexer import index_schematic_pdf, lookup_schematic_matches


router = APIRouter(prefix="/api", tags=["schematics"])


def _doc_to_dict(doc: SchematicDocument) -> dict[str, Any]:
    return {
        "id": doc.id,
        "project_id": doc.project_id,
        "filename": doc.filename,
        "file_size_bytes": doc.file_size_bytes,
        "page_count": doc.page_count,
        "bookmark_count": doc.bookmark_count,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "file_url": f"/api/schematics/{doc.id}/file",
    }


@router.get("/projects/{project_id}/schematics")
async def list_project_schematics(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(SchematicDocument)
        .where(SchematicDocument.project_id == project_id)
        .order_by(SchematicDocument.created_at.desc())
    )
    return [_doc_to_dict(d) for d in res.scalars().all()]


@router.post("/projects/{project_id}/schematics")
async def upload_project_schematic(
    project_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")

    filename = Path(file.filename or "esquema.pdf").name
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="El archivo debe ser un PDF (.pdf)")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo PDF está vacío")

    sch_dir = settings.UPLOADS_DIR / "schematics"
    sch_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"sch_{project_id}_{uuid.uuid4().hex[:8]}.pdf"
    stored_path = sch_dir / stored_name
    stored_path.write_bytes(content)

    try:
        idx = index_schematic_pdf(stored_path)
    except Exception as exc:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"No se pudo indexar el PDF: {exc}")

    doc = SchematicDocument(
        project_id=project_id,
        filename=filename,
        stored_path=str(stored_path),
        file_size_bytes=len(content),
        page_count=idx["page_count"],
        bookmark_count=idx["bookmark_count"],
        bookmarks_json=json.dumps(idx["bookmarks"], ensure_ascii=False),
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return _doc_to_dict(doc)


@router.delete("/schematics/{doc_id}")
async def delete_schematic(
    doc_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    doc = await db.get(SchematicDocument, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Esquema no encontrado")
    p = Path(doc.stored_path)
    if p.exists():
        p.unlink(missing_ok=True)
    await db.delete(doc)
    await db.commit()
    return {"deleted": True, "id": doc_id}


@router.get("/schematics/{doc_id}/bookmarks")
async def list_schematic_bookmarks(
    doc_id: int,
    q: str = Query("", max_length=120),
    limit: int = Query(150, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    doc = await db.get(SchematicDocument, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Esquema no encontrado")
    try:
        bookmarks = json.loads(doc.bookmarks_json or "[]")
    except Exception:
        bookmarks = []

    q_up = q.strip().upper()
    out: list[dict[str, Any]] = []
    for bm in bookmarks:
        title = str(bm.get("title", ""))
        section = str(bm.get("section", ""))
        if q_up and q_up not in title.upper() and q_up not in section.upper():
            continue
        out.append(
            {
                "doc_id": doc.id,
                "filename": doc.filename,
                "title": title,
                "page": int(bm.get("page", 1) or 1),
                "sheet_code": str(bm.get("sheet_code", "")),
                "section": section,
                "match_reason": "",
                "score": 0,
                "file_url": f"/api/schematics/{doc.id}/file",
            }
        )
        if len(out) >= limit:
            break
    return out


@router.get("/projects/{project_id}/schematics/lookup")
async def lookup_project_schematics(
    project_id: int,
    q: str = Query("", max_length=120),
    wire_number: str = Query("", max_length=120),
    bus_type: str = Query("", max_length=32),
    bus_node: str = Query("", max_length=64),
    limit: int = Query(12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(SchematicDocument)
        .where(SchematicDocument.project_id == project_id)
        .order_by(SchematicDocument.created_at.desc())
    )
    docs = list(res.scalars().all())
    if not docs:
        return []
    return lookup_schematic_matches(
        docs=docs,
        query=q,
        wire_number=wire_number,
        bus_type=bus_type,
        bus_node=bus_node,
        limit=limit,
    )


@router.get("/schematics/{doc_id}/file")
async def serve_schematic_pdf(
    doc_id: int,
    db: AsyncSession = Depends(get_db),
):
    doc = await db.get(SchematicDocument, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Esquema no encontrado")
    p = Path(doc.stored_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Archivo PDF no encontrado en disco")
    safe_name = doc.filename.replace('"', "")
    return FileResponse(
        path=str(p),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )
