import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    routes_asi,
    routes_audit,
    routes_checklist,
    routes_consistency,
    routes_diagnostics,
    routes_elements,
    routes_drives,
    routes_io_control,
    routes_layout,
    routes_mock,
    routes_network,
    routes_opcua,
    routes_plc_in2,
    routes_projects,
    routes_reports,
    routes_robots,
    routes_schematics,
    routes_signals,
    routes_updates,
    routes_watch,
    ws_live,
)
from app.config import settings
from app.db.database import init_db
from app.drivers.registry import registry
from app.services.updater import update_manager

logger = logging.getLogger(__name__)


async def _normalize_existing_kawasaki_robots() -> None:
    """Backfill Kawasaki GI/GO direction and INT type for previously imported robots."""
    from sqlalchemy import select

    from app.db.database import AsyncSessionLocal
    from app.db.models import RobotAsset
    from app.services.robot_backup_importer import normalize_kawasaki_variables

    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(RobotAsset).where(RobotAsset.brand == "kawasaki"))
            changed = False
            for robot in result.scalars().all():
                try:
                    variables = json.loads(robot.variables_json or "[]")
                except (TypeError, ValueError):
                    continue
                if isinstance(variables, list) and normalize_kawasaki_variables(variables):
                    robot.variables_json = json.dumps(variables, ensure_ascii=False)
                    changed = True
            if changed:
                await db.commit()
                logger.info("Variables de robots Kawasaki normalizadas (señales _b0 → GI/GO)")
    except Exception:
        logger.exception("No se pudieron normalizar las variables Kawasaki existentes")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    await _normalize_existing_kawasaki_robots()
    await registry.watchdog.start()
    update_task = None
    if settings.UPDATE_CHECK_ON_STARTUP:
        update_task = asyncio.create_task(update_manager.check_for_updates(force=False))
    try:
        yield
    finally:
        if update_task and not update_task.done():
            update_task.cancel()
        try:
            from app.services.opcua_access import close_all_opcua_clients
            from app.services.robot_reader import close_all_robot_sessions

            await close_all_opcua_clients()
            await close_all_robot_sessions()
        except Exception:
            pass
        await registry.shutdown_all()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Industrial PLC commissioning, I/O check, diagnostics, and PEM start-up reporting tool.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def no_cache_api(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# API and WebSocket routers
app.include_router(routes_projects.router)
app.include_router(routes_asi.router)
app.include_router(routes_signals.router)
app.include_router(routes_io_control.router)
app.include_router(routes_layout.router)
app.include_router(routes_mock.router)
app.include_router(routes_network.router)
app.include_router(routes_opcua.router)
app.include_router(routes_plc_in2.router)
app.include_router(routes_consistency.router)
app.include_router(routes_elements.router)
app.include_router(routes_diagnostics.router)
app.include_router(routes_drives.router)
app.include_router(routes_audit.router)
app.include_router(routes_reports.router)
app.include_router(routes_robots.router)
app.include_router(routes_checklist.router)
app.include_router(routes_watch.router)
app.include_router(routes_schematics.router)
app.include_router(routes_updates.router)
app.include_router(ws_live.router)

# Static uploads for field photos
settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOADS_DIR)), name="uploads")


# Optional SPA serving when frontend is built
@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str):
    if full_path.startswith(("api/", "ws/", "uploads/")):
        raise HTTPException(status_code=404, detail="Not found")
    dist_dir = settings.FRONTEND_DIST_DIR
    index_file = dist_dir / "index.html"
    if not index_file.exists():
        return {
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "message": "Backend running. Build frontend (npm run build) to serve the web UI here.",
        }
    if full_path:
        candidate = (dist_dir / full_path).resolve()
        if str(candidate).startswith(str(dist_dir.resolve())) and candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(
        index_file,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )
