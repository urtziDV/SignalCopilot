import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import get_db
from app.db.models import CheckEvent, Project, Signal
from app.drivers.registry import registry
from app.schemas.signal import (
    ImportCommitResponse,
    ImportPreviewResponse,
    SignalCheckRequest,
    SignalCreate,
    SignalRead,
    SignalUpdate,
)
from app.services.importer import commit_import, preview_import
from app.services.plc_refs import infer_signal_plc_ref
from app.services.resumen_importer import commit_resumen_import, parse_resumen_workbook

router = APIRouter(prefix="/api", tags=["signals"])


def _to_signal_read(s: Signal) -> SignalRead:
    out = SignalRead.model_validate(s)
    out.plc_ref = infer_signal_plc_ref(s.tag, s.plc_ref)
    return out


@router.get("/projects/{project_id}/signals", response_model=list[SignalRead])
async def list_signals(
    project_id: int,
    io_type: str | None = Query(default=None),
    check_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[SignalRead]:
    stmt = select(Signal).where(Signal.project_id == project_id)
    if io_type and io_type.upper() in ("DI", "DO", "AI", "AO"):
        stmt = stmt.where(Signal.io_type == io_type.upper())
    if check_status and check_status.upper() in ("PENDING", "OK", "NOK", "CROSSED"):
        stmt = stmt.where(Signal.check_status == check_status.upper())
    stmt = stmt.order_by(Signal.io_type, Signal.address, Signal.tag)
    res = await db.execute(stmt)
    signals = list(res.scalars().all())
    if search:
        q = search.strip().lower()
        signals = [
            s
            for s in signals
            if q in s.tag.lower()
            or q in s.address.lower()
            or q in s.description.lower()
            or q in s.cabinet.lower()
            or q in s.wire_number.lower()
            or q in infer_signal_plc_ref(s.tag, s.plc_ref).lower()
        ]
    return [_to_signal_read(s) for s in signals]


@router.post("/projects/{project_id}/signals", response_model=SignalRead, status_code=status.HTTP_201_CREATED)
async def create_signal(
    project_id: int,
    payload: SignalCreate,
    db: AsyncSession = Depends(get_db),
) -> SignalRead:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    sig = Signal(project_id=project_id, **payload.model_dump())
    db.add(sig)
    await db.commit()
    await db.refresh(sig)
    await registry.sync_project_signals(project_id, db)
    await registry.broadcast_signals_changed(project_id)
    return _to_signal_read(sig)


@router.patch("/signals/{signal_id}", response_model=SignalRead)
async def update_signal(
    signal_id: int,
    payload: SignalUpdate,
    db: AsyncSession = Depends(get_db),
) -> SignalRead:
    sig = await db.get(Signal, signal_id)
    if sig is None:
        raise HTTPException(status_code=404, detail="Señal no encontrada")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(sig, k, v)
    await db.commit()
    await db.refresh(sig)
    await registry.sync_project_signals(sig.project_id, db)
    read_obj = SignalRead.model_validate(sig)
    await registry.broadcast_signal_updated(sig.project_id, read_obj.model_dump(mode="json"))
    return read_obj


@router.delete("/signals/{signal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_signal(signal_id: int, db: AsyncSession = Depends(get_db)) -> None:
    sig = await db.get(Signal, signal_id)
    if sig is None:
        raise HTTPException(status_code=404, detail="Señal no encontrada")
    pid = sig.project_id
    await db.delete(sig)
    await db.commit()
    await registry.sync_project_signals(pid, db)
    await registry.broadcast_signals_changed(pid, deleted_signal_id=signal_id)


@router.patch("/signals/{signal_id}/check", response_model=SignalRead)
async def check_signal(
    signal_id: int,
    payload: SignalCheckRequest,
    db: AsyncSession = Depends(get_db),
) -> SignalRead:
    sig = await db.get(Signal, signal_id)
    if sig is None:
        raise HTTPException(status_code=404, detail="Señal no encontrada")

    now = datetime.now(timezone.utc)
    sig.check_status = payload.check_status
    if payload.notes is not None:
        sig.notes = payload.notes
    if payload.check_status == "CROSSED":
        sig.crossed_with_tag = payload.crossed_with_tag or sig.crossed_with_tag
    elif payload.check_status in ("OK", "PENDING"):
        sig.crossed_with_tag = None
    sig.checked_at = None if payload.check_status == "PENDING" else now
    if payload.check_status == "PENDING":
        # A signal returned to pending is unchecked: clear who checked it.
        sig.checked_by = ""
    elif payload.checked_by:
        sig.checked_by = payload.checked_by

    ev_type_map = {
        "OK": "CHECK_OK",
        "NOK": "CHECK_NOK",
        "CROSSED": "CROSS_WIRE",
        "PENDING": "NOTE",
    }
    msg = f"{sig.tag} ({sig.address}) marcada como {payload.check_status}"
    if payload.crossed_with_tag and payload.check_status == "CROSSED":
        msg = f"CRUCE detectado: {sig.tag} ↔ {payload.crossed_with_tag}"
    if payload.notes:
        msg = f"{msg} — {payload.notes}"

    db.add(
        CheckEvent(
            project_id=sig.project_id,
            signal_id=sig.id,
            event_type=ev_type_map.get(payload.check_status, "NOTE"),
            message=msg,
            details_json=json.dumps({"crossed_with_tag": sig.crossed_with_tag}),
        )
    )

    other_updated = None
    if payload.also_mark_other_id and payload.check_status == "CROSSED":
        other = await db.get(Signal, payload.also_mark_other_id)
        if other is not None and other.project_id == sig.project_id:
            other.check_status = "CROSSED"
            other.crossed_with_tag = sig.tag
            other.checked_at = now
            if payload.notes:
                other.notes = payload.notes
            db.add(
                CheckEvent(
                    project_id=other.project_id,
                    signal_id=other.id,
                    event_type="CROSS_WIRE",
                    message=f"CRUCE detectado: {other.tag} ↔ {sig.tag}",
                    details_json=json.dumps({"crossed_with_tag": sig.tag}),
                )
            )
            other_updated = other

    await db.commit()
    await db.refresh(sig)
    read_obj = SignalRead.model_validate(sig)
    await registry.broadcast_signal_updated(sig.project_id, read_obj.model_dump(mode="json"))
    if other_updated is not None:
        await db.refresh(other_updated)
        other_read = SignalRead.model_validate(other_updated)
        await registry.broadcast_signal_updated(other_updated.project_id, other_read.model_dump(mode="json"))
    return read_obj


@router.post("/signals/{signal_id}/photo", response_model=SignalRead)
async def upload_signal_photo(
    signal_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> SignalRead:
    sig = await db.get(Signal, signal_id)
    if sig is None:
        raise HTTPException(status_code=404, detail="Señal no encontrada")

    ext = Path(file.filename or "photo.jpg").suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        ext = ".jpg"
    fname = f"sig_{sig.id}_{uuid.uuid4().hex[:10]}{ext}"
    settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    dest = settings.UPLOADS_DIR / fname
    content = await file.read()
    dest.write_bytes(content)

    rel_url = f"/uploads/{fname}"
    sig.photo_path = rel_url
    db.add(
        CheckEvent(
            project_id=sig.project_id,
            signal_id=sig.id,
            event_type="NOTE",
            message=f"Foto adjuntada a {sig.tag}",
            photo_path=rel_url,
        )
    )
    await db.commit()
    await db.refresh(sig)
    read_obj = SignalRead.model_validate(sig)
    await registry.broadcast_signal_updated(sig.project_id, read_obj.model_dump(mode="json"))
    return read_obj


@router.post("/projects/{project_id}/import/preview", response_model=ImportPreviewResponse)
async def import_preview_endpoint(
    project_id: int,
    file: UploadFile = File(...),
    sheet_name: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
) -> ImportPreviewResponse:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    try:
        preview = preview_import(file.filename or "signals.csv", content, sheet_name=sheet_name or None)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo analizar el archivo: {exc}")
    return ImportPreviewResponse(**preview)


@router.post("/projects/{project_id}/import/commit", response_model=ImportCommitResponse)
async def import_commit_endpoint(
    project_id: int,
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
    vendor: str = Form("siemens"),
    mode: str = Form("merge"),
    sheet_name: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
) -> ImportCommitResponse:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    try:
        mapping = json.loads(mapping_json)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="mapping_json inválido")
    if not mapping.get("tag"):
        raise HTTPException(status_code=400, detail="Debes mapear al menos la columna 'tag'")

    content = await file.read()
    vendor_norm = vendor.lower()
    if vendor_norm not in ("siemens", "omron", "rockwell"):
        vendor_norm = "siemens"
    result = await commit_import(
        db=db,
        project_id=project_id,
        filename=file.filename or "signals.csv",
        content=content,
        mapping=mapping,
        vendor=vendor_norm,
        mode="replace" if mode == "replace" else "merge",
        sheet_name=sheet_name or None,
    )
    await registry.ensure_runtime(project_id, db)
    await registry.broadcast_signals_changed(project_id)
    return ImportCommitResponse(**result)


@router.post("/projects/{project_id}/import/resumen/preview")
async def import_resumen_preview_endpoint(
    project_id: int,
    file: UploadFile = File(...),
    include_spares: bool = Form(False),
    include_intralogistics: bool = Form(True),
    include_io_intra: bool = Form(False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    try:
        parsed = parse_resumen_workbook(
            file.filename or "RESUMEN.xlsm",
            content,
            include_spares=include_spares,
            include_intralogistics=include_intralogistics,
            include_io_intra=include_io_intra,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el libro RESUMEN: {exc}")
    # Do not send full signals list in preview response.
    return {k: v for k, v in parsed.items() if k not in ("signals", "elements")}


@router.post("/projects/{project_id}/import/resumen/commit")
async def import_resumen_commit_endpoint(
    project_id: int,
    file: UploadFile = File(...),
    include_spares: bool = Form(False),
    import_test_status: bool = Form(False),
    update_plc_connection: bool = Form(True),
    mode: str = Form("replace"),
    include_intralogistics: bool = Form(True),
    include_io_intra: bool = Form(False),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo está vacío")
    try:
        result = await commit_resumen_import(
            db=db,
            project_id=project_id,
            filename=file.filename or "RESUMEN.xlsm",
            content=content,
            include_spares=include_spares,
            import_test_status=import_test_status,
            update_plc_connection=update_plc_connection,
            mode="replace" if mode == "replace" else "merge",
            include_intralogistics=include_intralogistics,
            include_io_intra=include_io_intra,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error importando libro RESUMEN: {exc}")
    await registry.ensure_runtime(project_id, db)
    await registry.broadcast_signals_changed(project_id)
    return result


@router.get("/import/samples")
async def list_sample_files() -> list[dict]:
    files = []
    descriptions = {
        "tia_portal_tags_example.csv": ("TIA Portal (Siemens)", "Exportación CSV de tabla de variables PLC S7-1200/1500"),
        "sysmac_studio_io_example.csv": ("Sysmac Studio (Omron)", "Exportación CSV de variables globales NJ/NX"),
        "rockwell_studio5000_example.csv": ("Studio 5000 (Rockwell)", "Exportación CSV de tags CompactLogix / ControlLogix"),
        "eplan_signals_example.xlsx": ("Eplan Eléctrico", "Listado Excel con Armario, Módulo, Canal, Hilo, NO/NC y Rango"),
        "see_electrical_io_example.csv": ("SEE Electrical (IGE+XAO)", "Exportación CSV con Mnemónico, Tarjeta PLC, Borna PLC y Equipotencial"),
    }
    if settings.SAMPLES_DIR.exists():
        for p in sorted(settings.SAMPLES_DIR.iterdir()):
            if p.is_file() and p.suffix.lower() in (".csv", ".xlsx"):
                label, desc = descriptions.get(p.name, (p.name, "Plantilla de ejemplo"))
                files.append({"filename": p.name, "label": label, "description": desc, "size": p.stat().st_size})
    return files


@router.get("/import/samples/{filename}")
async def download_sample_file(filename: str):
    safe_name = Path(filename).name
    target = settings.SAMPLES_DIR / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Plantilla no encontrada")
    return FileResponse(path=target, filename=safe_name)
