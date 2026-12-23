import json
import time
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import NetworkDevice, Project, TopologySnapshot
from app.services.network_topology import scan_network_topology
from app.services.industrial_scanners import (
    flash_profinet_led,
    get_scanner_capabilities,
    scan_ethercat_bus,
    scan_ip_subnet,
    scan_profinet_dcp,
    set_profinet_ip,
    set_profinet_name,
)
from app.services.network_checker import (
    build_summary,
    check_devices_concurrent,
    device_to_dict,
    is_valid_host,
    sync_devices_from_project,
)

router = APIRouter(prefix="/api/projects/{project_id}/network", tags=["network-devices"])

DeviceCategory = Literal[
    "plc",
    "servo",
    "vfd",
    "gateway",
    "iolink_master",
    "io_module",
    "conveylinx",
    "hmi",
    "switch",
    "robot",
    "other",
]


class NetworkDeviceCreate(BaseModel):
    tag: str = Field(default="", max_length=120)
    name: str = Field(default="", max_length=200)
    category: DeviceCategory = "other"
    vendor: str = Field(default="", max_length=80)
    model: str = Field(default="", max_length=160)
    ip_address: str = Field(..., min_length=1, max_length=64)
    tcp_port: int | None = Field(default=None, ge=1, le=65535)
    notes: str = Field(default="", max_length=1000)


class NetworkDeviceUpdate(BaseModel):
    tag: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=200)
    category: DeviceCategory | None = None
    vendor: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=160)
    ip_address: str | None = Field(default=None, min_length=1, max_length=64)
    tcp_port: int | None = Field(default=None, ge=1, le=65535)
    notes: str | None = Field(default=None, max_length=1000)


class NetworkCheckRequest(BaseModel):
    device_ids: list[int] | None = None
    timeout_ms: int = Field(default=1200, ge=200, le=5000)
    simulate: bool = False
    source_ip: str | None = Field(default=None, max_length=64)


class IpScanRequest(BaseModel):
    target: str = Field(..., min_length=1, max_length=64)
    source_ip: str | None = Field(default=None, max_length=64)
    timeout_ms: int = Field(default=800, ge=200, le=3000)
    simulate: bool = False


class ProfinetScanRequest(BaseModel):
    source_ip: str | None = Field(default=None, max_length=64)
    listen_sec: float = Field(default=1.5, ge=0.3, le=5.0)
    simulate: bool = False


class ProfinetFlashRequest(BaseModel):
    mac: str = Field(..., min_length=12, max_length=24)
    source_ip: str | None = Field(default=None, max_length=64)
    simulate: bool = False


class ProfinetSetIpRequest(BaseModel):
    mac: str = Field(..., min_length=12, max_length=24)
    ip: str = Field(..., min_length=7, max_length=15)
    netmask: str = Field(default="255.255.255.0", min_length=7, max_length=15)
    gateway: str = Field(default="0.0.0.0", min_length=7, max_length=15)
    permanent: bool = True
    source_ip: str | None = Field(default=None, max_length=64)
    simulate: bool = False


class ProfinetSetNameRequest(BaseModel):
    mac: str = Field(..., min_length=12, max_length=24)
    name_of_station: str = Field(..., min_length=1, max_length=240)
    permanent: bool = True
    source_ip: str | None = Field(default=None, max_length=64)
    simulate: bool = False


class EthercatScanRequest(BaseModel):
    source_ip: str | None = Field(default=None, max_length=64)
    simulate: bool = False


class TopologyScanRequest(BaseModel):
    source_ip: str | None = Field(default=None, max_length=64)
    community: str = Field(default="public", max_length=64)
    listen_sec: float = Field(default=2.0, ge=0.5, le=6.0)
    simulate: bool = False
    snmp_targets: list[str] = Field(default_factory=list)
    snmp_version: str = Field(default="2c", max_length=8)
    snmp_username: str = Field(default="", max_length=120)
    snmp_auth_protocol: str = Field(default="sha", max_length=16)
    snmp_auth_password: str = Field(default="", max_length=256)
    snmp_priv_protocol: str = Field(default="none", max_length=16)
    snmp_priv_password: str = Field(default="", max_length=256)


class TopologyBaselineRequest(BaseModel):
    snapshot: dict[str, Any]


async def _ensure_project(db: AsyncSession, project_id: int) -> Project:
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return proj


async def _list_devices(db: AsyncSession, project_id: int) -> list[NetworkDevice]:
    res = await db.execute(
        select(NetworkDevice)
        .where(NetworkDevice.project_id == project_id)
        .order_by(NetworkDevice.category, NetworkDevice.ip_address, NetworkDevice.id)
    )
    return list(res.scalars().all())


@router.get("/devices")
async def list_network_devices(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    await _ensure_project(db, project_id)
    devices = await _list_devices(db, project_id)
    return {
        "devices": [device_to_dict(d) for d in devices],
        "summary": build_summary(devices),
    }


@router.post("/devices", status_code=status.HTTP_201_CREATED)
async def create_network_device(
    project_id: int,
    payload: NetworkDeviceCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    clean_ip = payload.ip_address.strip()
    if not is_valid_host(clean_ip):
        raise HTTPException(status_code=400, detail="Dirección IP o host inválido")
    dev = NetworkDevice(
        project_id=project_id,
        tag=payload.tag.strip() or clean_ip,
        name=payload.name.strip() or payload.tag.strip() or clean_ip,
        category=payload.category,
        vendor=payload.vendor.strip(),
        model=payload.model.strip(),
        ip_address=clean_ip,
        tcp_port=payload.tcp_port,
        source="manual",
        notes=payload.notes.strip(),
    )
    db.add(dev)
    await db.commit()
    await db.refresh(dev)
    return device_to_dict(dev)


@router.patch("/devices/{device_id}")
async def update_network_device(
    project_id: int,
    device_id: int,
    payload: NetworkDeviceUpdate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    dev = await db.get(NetworkDevice, device_id)
    if dev is None or dev.project_id != project_id:
        raise HTTPException(status_code=404, detail="Dispositivo no encontrado")
    data = payload.model_dump(exclude_unset=True)
    if "ip_address" in data and data["ip_address"] is not None:
        clean_ip = data["ip_address"].strip()
        if not is_valid_host(clean_ip):
            raise HTTPException(status_code=400, detail="Dirección IP o host inválido")
        data["ip_address"] = clean_ip
    for k, v in data.items():
        setattr(dev, k, v.strip() if isinstance(v, str) else v)
    await db.commit()
    await db.refresh(dev)
    return device_to_dict(dev)


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_network_device(
    project_id: int,
    device_id: int,
    db: AsyncSession = Depends(get_db),
) -> None:
    await _ensure_project(db, project_id)
    dev = await db.get(NetworkDevice, device_id)
    if dev is None or dev.project_id != project_id:
        raise HTTPException(status_code=404, detail="Dispositivo no encontrado")
    await db.delete(dev)
    await db.commit()


@router.post("/sync")
async def sync_network_devices(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    await _ensure_project(db, project_id)
    added, _ = await sync_devices_from_project(db, project_id)
    devices = await _list_devices(db, project_id)
    return {
        "added": added,
        "total": len(devices),
        "devices": [device_to_dict(d) for d in devices],
        "summary": build_summary(devices),
    }


@router.post("/check")
async def check_network_devices(
    project_id: int,
    payload: NetworkCheckRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    all_devices = await _list_devices(db, project_id)
    if payload.device_ids:
        target_ids = set(payload.device_ids)
        targets = [d for d in all_devices if d.id in target_ids]
    else:
        targets = all_devices

    t0 = time.perf_counter()
    if targets:
        await check_devices_concurrent(
            targets,
            timeout_ms=payload.timeout_ms,
            simulate=payload.simulate,
            source_ip=payload.source_ip,
        )
        await db.commit()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    devices = await _list_devices(db, project_id)
    return {
        "elapsed_ms": elapsed_ms,
        "checked_count": len(targets),
        "devices": [device_to_dict(d) for d in devices],
        "summary": build_summary(devices),
    }


@router.post("/devices/{device_id}/check")
async def check_single_network_device(
    project_id: int,
    device_id: int,
    timeout_ms: int = Query(default=1200, ge=200, le=5000),
    simulate: bool = Query(default=False),
    source_ip: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    dev = await db.get(NetworkDevice, device_id)
    if dev is None or dev.project_id != project_id:
        raise HTTPException(status_code=404, detail="Dispositivo no encontrado")
    await check_devices_concurrent(
        [dev],
        timeout_ms=timeout_ms,
        simulate=simulate,
        source_ip=source_ip,
    )
    await db.commit()
    await db.refresh(dev)
    return device_to_dict(dev)


@router.get("/capabilities")
async def network_scanner_capabilities(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    await _ensure_project(db, project_id)
    return get_scanner_capabilities()


@router.post("/scan-ip")
async def run_ip_scan(
    project_id: int,
    payload: IpScanRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    devices = await _list_devices(db, project_id)
    existing_ips = {d.ip_address.strip() for d in devices if d.ip_address}
    project_devices = [
        {"ip": d.ip_address.strip(), "tag": d.tag, "name": d.name, "category": d.category}
        for d in devices
        if d.ip_address
    ]
    try:
        return await scan_ip_subnet(
            payload.target,
            source_ip=payload.source_ip,
            timeout_ms=payload.timeout_ms,
            simulate=payload.simulate,
            existing_ips=existing_ips,
            project_devices=project_devices,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/scan-profinet")
async def run_profinet_scan(
    project_id: int,
    payload: ProfinetScanRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    devices = await _list_devices(db, project_id)
    existing_ips = {d.ip_address.strip() for d in devices if d.ip_address}
    try:
        return await scan_profinet_dcp(
            source_ip=payload.source_ip,
            listen_sec=payload.listen_sec,
            simulate=payload.simulate,
            existing_ips=existing_ips,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/profinet/flash-led")
async def run_profinet_flash_led(
    project_id: int,
    payload: ProfinetFlashRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    try:
        return await flash_profinet_led(
            payload.mac,
            source_ip=payload.source_ip,
            simulate=payload.simulate,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/profinet/set-ip")
async def run_profinet_set_ip(
    project_id: int,
    payload: ProfinetSetIpRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    try:
        return await set_profinet_ip(
            payload.mac,
            payload.ip,
            payload.netmask,
            payload.gateway,
            permanent=payload.permanent,
            source_ip=payload.source_ip,
            simulate=payload.simulate,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/profinet/set-name")
async def run_profinet_set_name(
    project_id: int,
    payload: ProfinetSetNameRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    try:
        return await set_profinet_name(
            payload.mac,
            payload.name_of_station,
            permanent=payload.permanent,
            source_ip=payload.source_ip,
            simulate=payload.simulate,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/scan-ethercat")
async def run_ethercat_scan(
    project_id: int,
    payload: EthercatScanRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    try:
        return await scan_ethercat_bus(
            source_ip=payload.source_ip,
            simulate=payload.simulate,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/topology/scan")
async def run_topology_scan(
    project_id: int,
    payload: TopologyScanRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    try:
        result = await scan_network_topology(
            db,
            project_id,
            source_ip=payload.source_ip,
            community=payload.community or "public",
            listen_sec=payload.listen_sec,
            simulate=payload.simulate,
            snmp_targets=payload.snmp_targets,
            snmp_version=payload.snmp_version,
            snmp_username=payload.snmp_username,
            snmp_auth_protocol=payload.snmp_auth_protocol,
            snmp_auth_password=payload.snmp_auth_password,
            snmp_priv_protocol=payload.snmp_priv_protocol,
            snmp_priv_password=payload.snmp_priv_password,
        )
        # Keep the latest scan for FAT/SAT reports (replace the previous non-baseline one).
        old = await db.execute(
            select(TopologySnapshot).where(
                TopologySnapshot.project_id == project_id, TopologySnapshot.is_baseline.is_(False)
            )
        )
        for row in old.scalars().all():
            await db.delete(row)
        db.add(
            TopologySnapshot(
                project_id=project_id,
                is_baseline=False,
                data_json=json.dumps(result, ensure_ascii=False),
            )
        )
        await db.commit()
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error escaneando topología: {exc}") from exc


@router.post("/topology/baseline")
async def save_topology_baseline(
    project_id: int,
    payload: TopologyBaselineRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    # Keep a single baseline per project.
    res = await db.execute(
        select(TopologySnapshot).where(
            TopologySnapshot.project_id == project_id, TopologySnapshot.is_baseline.is_(True)
        )
    )
    for old in res.scalars().all():
        await db.delete(old)
    snapshot = dict(payload.snapshot or {})
    snapshot.pop("changes", None)
    row = TopologySnapshot(
        project_id=project_id,
        is_baseline=True,
        data_json=json.dumps(snapshot, ensure_ascii=False),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {
        "saved": True,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "node_count": len(snapshot.get("nodes", [])),
        "link_count": len(snapshot.get("links", [])),
    }


@router.get("/topology/baseline")
async def get_topology_baseline(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _ensure_project(db, project_id)
    res = await db.execute(
        select(TopologySnapshot)
        .where(TopologySnapshot.project_id == project_id, TopologySnapshot.is_baseline.is_(True))
        .order_by(TopologySnapshot.created_at.desc())
        .limit(1)
    )
    row = res.scalars().first()
    if row is None:
        return {"baseline": None}
    try:
        data = json.loads(row.data_json or "{}")
    except Exception:
        data = {}
    return {
        "baseline": data,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/topology/latest")
async def get_topology_latest(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Latest topology snapshot (scan or baseline), used to show demo/previous results on open."""
    await _ensure_project(db, project_id)
    res = await db.execute(
        select(TopologySnapshot)
        .where(TopologySnapshot.project_id == project_id)
        .order_by(TopologySnapshot.created_at.desc(), TopologySnapshot.id.desc())
        .limit(1)
    )
    row = res.scalars().first()
    if row is None:
        return {"snapshot": None, "is_baseline": False, "created_at": None}
    try:
        data = json.loads(row.data_json or "{}")
    except Exception:
        data = {}
    return {
        "snapshot": data,
        "is_baseline": bool(row.is_baseline),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
