import socket
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import get_db
from app.db.models import PLCConnection, Project
from app.drivers.network_diag import check_tcp_port, extract_host_port
from app.drivers.registry import registry
from app.drivers.omron_cip_driver import HAS_PYCOMM3
from app.drivers.opcua_driver import HAS_ASYNCUA
from app.drivers.siemens_s7_driver import HAS_SNAP7
from app.services.network_checker import autodetect_plc_protocol, list_network_adapters
from app.schemas.project import (
    NetworkInfo,
    PLCConnectionCreate,
    PLCConnectionRead,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)
from app.services.demo_seed import seed_demo_project
from app.services.project_backup import export_project_zip, import_project_zip

router = APIRouter(prefix="/api", tags=["projects"])


def _project_to_read(project: Project) -> ProjectRead:
    total = len(project.signals)
    checked = sum(1 for s in project.signals if s.check_status != "PENDING")
    return ProjectRead(
        id=project.id,
        name=project.name,
        description=project.description,
        customer=project.customer,
        machine_code=project.machine_code,
        created_at=project.created_at,
        updated_at=project.updated_at,
        connections=[PLCConnectionRead.model_validate(c) for c in project.connections],
        signal_count=total,
        checked_count=checked,
    )


def _local_ipv4_addresses() -> list[str]:
    ips: set[str] = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                ips.add(ip)
    except OSError:
        pass
    if not ips:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.2)
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            if not ip.startswith("127."):
                ips.add(ip)
            sock.close()
        except OSError:
            pass
    ordered = sorted(ips)
    if not ordered:
        ordered = ["127.0.0.1"]
    return ordered


@router.get("/health")
async def health_check() -> dict:
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@router.get("/system/network-info", response_model=NetworkInfo)
async def get_network_info() -> NetworkInfo:
    ips = _local_ipv4_addresses()
    urls = [f"http://{ip}:{settings.PORT}" for ip in ips]
    interfaces: list[dict[str, Any]] = []
    seen_ips: set[str] = set()
    try:
        adapters = await list_network_adapters()
    except Exception:
        adapters = []
    for adapter in adapters:
        ip = str(adapter.get("ip") or "").strip()
        if not ip or ip.startswith("127.") or ip.startswith("169.254."):
            continue
        if ip in seen_ips:
            continue
        seen_ips.add(ip)
        name = str(adapter.get("name") or adapter.get("description") or f"Interfaz {ip}").strip()
        interfaces.append(
            {
                "name": name,
                "description": str(adapter.get("description") or "").strip(),
                "ip": ip,
                "url": f"http://{ip}:{settings.PORT}",
                "status": str(adapter.get("status") or "").strip(),
                "label": str(adapter.get("label") or "").strip(),
            }
        )
    # Include any address found by the socket fallback even if the adapter name
    # could not be resolved, so the QR modal never loses a reachable URL.
    for ip in ips:
        if ip in seen_ips or ip.startswith("127."):
            continue
        seen_ips.add(ip)
        interfaces.append(
            {
                "name": f"Interfaz {ip}",
                "description": "",
                "ip": ip,
                "url": f"http://{ip}:{settings.PORT}",
                "status": "",
                "label": f"Interfaz · {ip}",
            }
        )
    if interfaces:
        urls = [i["url"] for i in interfaces]
        ips = [i["ip"] for i in interfaces]
    return NetworkInfo(
        hostname=socket.gethostname(),
        port=settings.PORT,
        addresses=ips,
        urls=urls,
        interfaces=interfaces,
    )


class AutodetectPlcRequest(BaseModel):
    host: str = Field(..., min_length=1, max_length=255)
    vendor_hint: str = Field(default="", max_length=32)
    source_ip: str | None = Field(default=None, max_length=64)
    timeout_ms: int = Field(default=1200, ge=200, le=5000)
    preferred_driver: str = Field(default="", max_length=32)


@router.get("/system/network-adapters")
async def get_network_adapters() -> dict:
    adapters = await list_network_adapters()
    return {"adapters": adapters}


@router.post("/system/autodetect-plc")
async def autodetect_plc_endpoint(payload: AutodetectPlcRequest) -> dict:
    return await autodetect_plc_protocol(
        host=payload.host,
        vendor_hint=payload.vendor_hint,
        source_ip=payload.source_ip,
        timeout_ms=payload.timeout_ms,
        preferred_driver=payload.preferred_driver,
    )


@router.get("/projects", response_model=list[ProjectRead])
async def list_projects(db: AsyncSession = Depends(get_db)) -> list[ProjectRead]:
    result = await db.execute(select(Project).order_by(Project.updated_at.desc()))
    projects = result.scalars().all()
    return [_project_to_read(p) for p in projects]


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreate, db: AsyncSession = Depends(get_db)) -> ProjectRead:
    project = Project(
        name=payload.name.strip(),
        description=payload.description,
        customer=payload.customer,
        machine_code=payload.machine_code,
    )
    db.add(project)
    await db.flush()

    conn_data = payload.connection or PLCConnectionCreate()
    conn = PLCConnection(
        project_id=project.id,
        **conn_data.model_dump(),
    )
    db.add(conn)
    await db.commit()
    await db.refresh(project)
    await registry.ensure_runtime(project.id, db)
    return _project_to_read(project)


@router.post("/projects/demo", response_model=ProjectRead)
async def create_or_load_demo_project(
    force_new: bool = False,
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    project = await seed_demo_project(db, force_new=force_new)
    await db.refresh(project)
    return _project_to_read(project)


@router.get("/projects/{project_id}/export-zip")
async def export_project_backup_zip(project_id: int, db: AsyncSession = Depends(get_db)):
    try:
        fname, data = await export_project_zip(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/projects/import-zip", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def import_project_backup_zip(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    content = await file.read()
    try:
        proj = await import_project_zip(db, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.refresh(proj)
    return _project_to_read(proj)


@router.get("/projects/{project_id}", response_model=ProjectRead)
async def get_project(project_id: int, db: AsyncSession = Depends(get_db)) -> ProjectRead:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return _project_to_read(project)


@router.patch("/projects/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: int,
    payload: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
) -> ProjectRead:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(project, field, value)
    await db.commit()
    await db.refresh(project)
    return _project_to_read(project)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: int, db: AsyncSession = Depends(get_db)) -> None:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    await registry.stop_project(project_id)
    await db.delete(project)
    await db.commit()


@router.post("/projects/{project_id}/connections", response_model=PLCConnectionRead)
async def upsert_connection(
    project_id: int,
    payload: PLCConnectionCreate,
    db: AsyncSession = Depends(get_db),
) -> PLCConnectionRead:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    res = await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))
    existing = res.scalars().first()
    if existing is not None:
        for k, v in payload.model_dump().items():
            setattr(existing, k, v)
        conn = existing
    else:
        conn = PLCConnection(project_id=project_id, **payload.model_dump())
        db.add(conn)
    await db.commit()
    await db.refresh(conn)
    await registry.restart_project(project_id, db)
    return PLCConnectionRead.model_validate(conn)


@router.get("/projects/{project_id}/driver-health")
async def get_driver_health(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    rt = await registry.ensure_runtime(project_id, db)
    h = rt.driver.health()
    caps = rt.driver.capabilities()
    return {
        "driver_type": h.driver_type,
        "connected": h.connected,
        "latency_ms": h.latency_ms,
        "last_error": h.last_error,
        "last_read_at": h.last_read_at.isoformat() if h.last_read_at else None,
        "extra": h.extra,
        "capabilities": {
            "can_write_do": caps.can_write_do,
            "can_write_ao": caps.can_write_ao,
            "can_simulate": caps.can_simulate,
            "supports_symbolic_tags": caps.supports_symbolic_tags,
        },
    }


def _driver_lib_available(driver_type: str) -> bool:
    if driver_type == "mock":
        return True
    if driver_type == "opcua":
        return HAS_ASYNCUA
    if driver_type == "siemens_s7":
        return HAS_SNAP7
    if driver_type in ("omron_cip", "rockwell_logix"):
        return HAS_PYCOMM3
    return False


class ConnectionTestRequest(BaseModel):
    driver_type: str | None = None
    vendor: str | None = None
    host: str | None = None
    port: int | None = None
    rack: int | None = None
    slot: int | None = None
    endpoint_url: str | None = None
    username: str | None = None
    password: str | None = None


@router.post("/projects/{project_id}/connection/test")
async def test_project_connection(
    project_id: int,
    payload: ConnectionTestRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    res = await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))
    conn = res.scalars().first()
    # Test the values currently shown in the connection form (fall back to the saved connection).
    driver_type = (payload.driver_type if payload and payload.driver_type else (conn.driver_type if conn else "mock")) or "mock"
    vendor = (payload.vendor if payload and payload.vendor else (conn.vendor if conn else "siemens")) or "siemens"
    host = (payload.host if payload and payload.host is not None else (conn.host if conn else "127.0.0.1")) or ""
    port = payload.port if payload and payload.port is not None else (conn.port if conn else 102)
    rack = payload.rack if payload and payload.rack is not None else (conn.rack if conn else 0)
    slot = payload.slot if payload and payload.slot is not None else (conn.slot if conn else 1)
    endpoint_url = payload.endpoint_url if payload and payload.endpoint_url is not None else (conn.endpoint_url if conn else "")
    username = payload.username if payload and payload.username is not None else (conn.username if conn else "")
    password = payload.password if payload and payload.password is not None else (conn.password if conn else "")
    lib_ok = _driver_lib_available(driver_type)

    if driver_type == "mock":
        tcp = {"reachable": True, "host": "127.0.0.1", "port": 0, "latency_ms": 0.5, "error": None}
    else:
        host, port = extract_host_port(host, port, endpoint_url or "", driver_type)
        tcp = await check_tcp_port(host, port, timeout_sec=2.0)

    h = await registry.probe_connection(
        project_id,
        {
            "driver_type": driver_type,
            "vendor": vendor,
            "host": host,
            "port": port,
            "rack": rack,
            "slot": slot,
            "endpoint_url": endpoint_url,
            "username": username,
            "password": password,
        },
    )
    return {
        "driver_type": driver_type,
        "vendor": vendor,
        "library_available": lib_ok,
        "tcp": tcp,
        "driver_health": {
            "driver_type": h.driver_type,
            "connected": h.connected,
            "latency_ms": h.latency_ms,
            "last_error": h.last_error,
            "extra": h.extra,
        },
    }


@router.post("/projects/{project_id}/connection/reconnect")
async def reconnect_project_driver(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    rt = await registry.restart_project(project_id, db)
    h = rt.driver.health()
    return {
        "driver_type": h.driver_type,
        "connected": h.connected,
        "latency_ms": h.latency_ms,
        "last_error": h.last_error,
        "last_read_at": h.last_read_at.isoformat() if h.last_read_at else None,
        "extra": h.extra,
    }


@router.post("/projects/{project_id}/connection/mode")
async def set_project_connection_mode(
    project_id: int,
    payload: dict,
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    mode = str(payload.get("mode") or "").strip().lower()
    if mode not in ("simulator", "plc", "disconnect", "disconnected"):
        raise HTTPException(status_code=400, detail="Modo inválido. Usa: simulator, plc o disconnect.")
    return await registry.set_connection_mode(project_id, mode, db)
