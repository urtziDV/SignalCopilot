from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.services.updater import update_manager


router = APIRouter(prefix="/api/updates", tags=["updates"])


@router.get("/status")
async def get_update_status() -> dict[str, Any]:
    return update_manager.get_status()


@router.get("/check")
async def check_updates(force: bool = Query(False)) -> dict[str, Any]:
    return await update_manager.check_for_updates(force=force)


@router.post("/download")
async def download_update() -> dict[str, Any]:
    return await update_manager.start_background_download()


@router.post("/apply")
async def apply_update() -> dict[str, Any]:
    try:
        return await update_manager.apply_downloaded_update()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error aplicando actualización: {exc}")
