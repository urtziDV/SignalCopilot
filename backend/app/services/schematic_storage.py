"""Store and index project schematic PDFs shared by upload and audit flows."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.db.models import SchematicDocument
from app.services.schematic_indexer import index_schematic_pdf


async def ensure_project_schematic(
    db: AsyncSession,
    project_id: int,
    filename: str,
    content: bytes,
) -> tuple[SchematicDocument, bool]:
    """Return an existing matching schematic or store and index a new one.

    The boolean is True when a new document was created.  Existing documents
    are matched by project, filename, size and exact bytes so auditing the same
    PDF twice does not create duplicate entries.
    """
    safe_name = Path(filename or "esquema.pdf").name
    if not safe_name.lower().endswith(".pdf"):
        raise ValueError("El archivo debe ser un PDF (.pdf).")
    if not content:
        raise ValueError("El archivo PDF está vacío.")

    result = await db.execute(
        select(SchematicDocument)
        .where(
            SchematicDocument.project_id == project_id,
            SchematicDocument.filename == safe_name,
        )
        .order_by(SchematicDocument.created_at.desc())
    )
    for doc in result.scalars().all():
        if doc.file_size_bytes != len(content):
            continue
        path = Path(doc.stored_path)
        try:
            if path.exists() and path.read_bytes() == content:
                return doc, False
        except OSError:
            continue

    schematic_dir = settings.UPLOADS_DIR / "schematics"
    schematic_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"sch_{project_id}_{uuid.uuid4().hex[:8]}.pdf"
    stored_path = schematic_dir / stored_name
    stored_path.write_bytes(content)

    try:
        indexed = await run_in_threadpool(index_schematic_pdf, stored_path)
    except Exception:
        stored_path.unlink(missing_ok=True)
        raise

    doc = SchematicDocument(
        project_id=project_id,
        filename=safe_name,
        stored_path=str(stored_path),
        file_size_bytes=len(content),
        page_count=indexed["page_count"],
        bookmark_count=indexed["bookmark_count"],
        bookmarks_json=json.dumps(indexed["bookmarks"], ensure_ascii=False),
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc, True
