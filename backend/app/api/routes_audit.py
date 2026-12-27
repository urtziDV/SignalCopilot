import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.db.database import get_db
from app.db.models import AuditRun, Project, SchematicDocument, Signal
from app.services.offline_auditor import audit_plc_xml, compare_with_eplan
from app.services.schematic_storage import ensure_project_schematic
from app.services.see_pdf_auditor import audit_see_electrical_pdf

router = APIRouter(prefix="/api", tags=["audit"])


@router.get("/audit/samples")
async def list_audit_samples() -> list[dict]:
    meta = {
        "tia_portal_program_sample.xml": ("TIA Portal XML", "Programa Openness con doble bobina y tag no declarado"),
        "sysmac_plcopen_sample.xml": ("Sysmac PLCopen XML", "Bloque ST/LD Omron con doble escritura"),
        "rockwell_sample.L5X": ("Studio 5000 (.L5X)", "Programa Rockwell RLL con doble OTE y tag no declarado"),
        "eplan_signals_example.xlsx": ("Eplan Eléctrico (.xlsx)", "Listado eléctrico para cruzar contra el proyecto"),
        "see_electrical_io_example.csv": ("SEE Electrical (.csv)", "Exportación IGE+XAO SEE Electrical para cruzar contra el PLC"),
    }
    out = []
    if settings.SAMPLES_DIR.exists():
        for p in sorted(settings.SAMPLES_DIR.iterdir()):
            if p.name in meta and p.is_file():
                label, desc = meta[p.name]
                out.append({"filename": p.name, "label": label, "description": desc, "size": p.stat().st_size})
    return out


@router.get("/audit/samples/{filename}")
async def download_audit_sample(filename: str):
    safe = Path(filename).name
    target = settings.SAMPLES_DIR / safe
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Archivo de ejemplo no encontrado")
    return FileResponse(path=target, filename=safe)


@router.post("/projects/{project_id}/audit/xml")
async def run_xml_audit(
    project_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    sig_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    signals = list(sig_res.scalars().all())
    content = await file.read()
    try:
        report = audit_plc_xml(file.filename or "program.xml", content, signals)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo analizar el XML: {exc}")

    run = AuditRun(
        project_id=project_id,
        source_type=report["source_type"],
        filename=report["filename"],
        summary_json=json.dumps(report["summary"]),
        findings_json=json.dumps(report["findings"]),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return {"id": run.id, "created_at": run.created_at.isoformat(), **report}


@router.post("/projects/{project_id}/audit/eplan")
async def run_eplan_compare(
    project_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    sig_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    signals = list(sig_res.scalars().all())
    content = await file.read()
    try:
        report = compare_with_eplan(file.filename or "eplan.xlsx", content, signals)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo comparar con Eplan: {exc}")

    run = AuditRun(
        project_id=project_id,
        source_type=report["source_type"],
        filename=report["filename"],
        summary_json=json.dumps(report["summary"]),
        findings_json=json.dumps(report["findings"]),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return {"id": run.id, "created_at": run.created_at.isoformat(), **report}


@router.post("/projects/{project_id}/audit/see-pdf")
async def run_see_pdf_audit(
    project_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    filename = file.filename or "esquema.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="El archivo debe ser un PDF de SEE Electrical.")
    content = await file.read()
    if len(content) > 250 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El PDF supera el límite de 250 MB.")
    try:
        report = await run_in_threadpool(audit_see_electrical_pdf, filename, content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo analizar el PDF SEE Electrical: {exc}")

    # Store/index the audited PDF as a project schematic so every page finding
    # can be opened at its exact page in the existing schematic viewer.
    try:
        schematic, _created = await ensure_project_schematic(db, project_id, filename, content)
    except Exception as exc:
        schematic = None
        report["findings"].append(
            {
                "severity": "WARNING",
                "category": "AUDITORIA_PDF",
                "tag": "-",
                "address": "-",
                "page": 0,
                "locations": ["PDF"],
                "message": f"No se pudo indexar el PDF para el visor de esquemas: {exc}",
            }
        )
        report["summary"]["total_findings"] = len(report["findings"])
        report["summary"]["warning"] = sum(
            1 for item in report["findings"] if item.get("severity") == "WARNING"
        )
        report["summary"]["critical"] = sum(
            1 for item in report["findings"] if item.get("severity") == "CRITICAL"
        )
        report["summary"]["info"] = sum(
            1 for item in report["findings"] if item.get("severity") == "INFO"
        )
        report["summary"]["by_category"] = {}
        for item in report["findings"]:
            category = item.get("category", "SIN_CATEGORIA")
            report["summary"]["by_category"][category] = (
                report["summary"]["by_category"].get(category, 0) + 1
            )

    if schematic is not None:
        for finding in report["findings"]:
            if finding.get("page", 0) > 0:
                finding["doc_id"] = schematic.id
        report["schematic_doc_id"] = schematic.id

    run = AuditRun(
        project_id=project_id,
        source_type=report["source_type"],
        filename=report["filename"],
        summary_json=json.dumps(report["summary"]),
        findings_json=json.dumps(report["findings"]),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return {"id": run.id, "created_at": run.created_at.isoformat(), **report}


@router.post("/projects/{project_id}/audit/see-pdf/existing")
async def run_see_pdf_audit_existing(
    project_id: int,
    doc_id: int = Query(..., ge=1),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    doc = await db.get(SchematicDocument, doc_id)
    if doc is None or doc.project_id != project_id:
        raise HTTPException(status_code=404, detail="Esquema del proyecto no encontrado")
    path = Path(doc.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="No se encontró el archivo PDF del esquema en disco")
    try:
        content = await run_in_threadpool(path.read_bytes)
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el PDF del esquema: {exc}")
    try:
        report = await run_in_threadpool(audit_see_electrical_pdf, doc.filename, content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo analizar el PDF SEE Electrical: {exc}")

    for finding in report["findings"]:
        if finding.get("page", 0) > 0:
            finding["doc_id"] = doc.id
    report["schematic_doc_id"] = doc.id

    run = AuditRun(
        project_id=project_id,
        source_type=report["source_type"],
        filename=report["filename"],
        summary_json=json.dumps(report["summary"]),
        findings_json=json.dumps(report["findings"]),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return {"id": run.id, "created_at": run.created_at.isoformat(), **report}


@router.get("/projects/{project_id}/audit/history")
async def list_audit_history(project_id: int, db: AsyncSession = Depends(get_db)) -> list[dict]:
    res = await db.execute(
        select(AuditRun).where(AuditRun.project_id == project_id).order_by(AuditRun.created_at.desc()).limit(25)
    )
    return [
        {
            "id": r.id,
            "source_type": r.source_type,
            "filename": r.filename,
            "summary": json.loads(r.summary_json),
            "findings": json.loads(r.findings_json),
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]
