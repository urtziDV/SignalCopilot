"""ASi backup analyzer API."""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.services.asi_analyzer import analyze_asi_files

router = APIRouter(prefix="/api", tags=["asi-analyzer"])

MAX_FILES = 12
MAX_FILE_BYTES = 120 * 1024 * 1024
MAX_TOTAL_BYTES = 250 * 1024 * 1024


@router.post("/asi/analyzer")
async def analyze_asi_backup(files: list[UploadFile] = File(...)) -> dict:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sube al menos un archivo ASCFZ o Excel.")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Máximo {MAX_FILES} archivos por análisis.")
    payload: list[tuple[str, bytes]] = []
    total = 0
    for upload in files:
        raw = await upload.read()
        if len(raw) > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"{upload.filename or 'El archivo'} supera el límite de 120 MB.",
            )
        total += len(raw)
        if total > MAX_TOTAL_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="El análisis supera el límite de 250 MB.")
        payload.append((upload.filename or "archivo", raw))
    return analyze_asi_files(payload)
