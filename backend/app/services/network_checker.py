import asyncio
import platform
import re
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DriveAsset, NetworkDevice, PLCConnection, Signal

IPV4_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
SAFE_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]{1,255}$")
LATENCY_RE = re.compile(r"(?:time|tiempo)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
TTL_RE = re.compile(r"\bttl\s*=\s*\d+", re.IGNORECASE)


def is_valid_host(host: str) -> bool:
    h = (host or "").strip()
    if not h or not SAFE_HOST_RE.match(h):
        return False
    if h.startswith("-"):
        return False
    return True


def parse_ping_output(stdout: str, returncode: int) -> tuple[bool, float | None]:
    """Parse ping stdout (English or Spanish Windows/Linux) preventing unreachable false positives."""
    if returncode != 0:
        return False, None
    text = stdout or ""
    if not TTL_RE.search(text):
        return False, None
    m = LATENCY_RE.search(text)
    if not m:
        return True, None
    op, num_str = m.group(1), m.group(2).replace(",", ".")
    try:
        ms = float(num_str)
    except ValueError:
        return True, None
    if op == "<" and ms <= 1.0:
        return True, 0.5
    return True, round(ms, 2)


async def ping_host(host: str, timeout_ms: int = 1200) -> tuple[bool, float | None, str]:
    clean = (host or "").strip()
    if not is_valid_host(clean):
        return False, None, f"Host/IP inválido: {clean!r}"

    is_win = platform.system().lower().startswith("win")
    if is_win:
        cmd = ["ping", "-n", "1", "-w", str(max(200, min(timeout_ms, 5000))), clean]
    else:
        wait_sec = max(1, round(timeout_ms / 1000))
        cmd = ["ping", "-c", "1", "-W", str(wait_sec), clean]

    t0 = time.perf_counter()
    proc: asyncio.subprocess.Process | None = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(),
            timeout=(timeout_ms / 1000.0) + 1.5,
        )
    except asyncio.TimeoutError:
        if proc is not None and proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        return False, None, "Timeout ICMP"
    except FileNotFoundError:
        return False, None, "Comando ping no disponible"
    except OSError as exc:
        return False, None, f"Error ping: {exc}"

    stdout_txt = stdout_b.decode("utf-8", errors="ignore")
    stderr_txt = stderr_b.decode("utf-8", errors="ignore").strip()
    ok, latency = parse_ping_output(stdout_txt, proc.returncode or 0)
    if ok:
        if latency is None:
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
        return True, latency, ""
    return False, None, stderr_txt or "Sin respuesta ICMP"


async def probe_tcp(host: str, port: int, timeout_sec: float = 1.2) -> tuple[bool, float | None, str]:
    clean = (host or "").strip()
    if not is_valid_host(clean):
        return False, None, f"Host/IP inválido: {clean!r}"
    if port < 1 or port > 65535:
        return False, None, f"Puerto TCP inválido: {port}"

    t0 = time.perf_counter()
    writer = None
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(clean, port),
            timeout=timeout_sec,
        )
        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        return True, latency, ""
    except asyncio.TimeoutError:
        return False, None, f"Timeout TCP :{port}"
    except OSError as exc:
        return False, None, f"TCP :{port} cerrado ({exc.strerror or exc})"
    finally:
        if writer is not None:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass


def _simulate_probe(ip_address: str, tcp_port: int | None) -> dict[str, Any]:
    m = IPV4_RE.search(ip_address or "")
    last_octet = int(m.group(1).split(".")[-1]) if m else (sum(ord(c) for c in (ip_address or "")) % 250)
    mod10 = last_octet % 10
    if mod10 == 9:
        return {
            "status": "OFFLINE",
            "ping_ok": False,
            "tcp_ok": False if tcp_port else None,
            "latency_ms": None,
            "error": "Simulado: dispositivo sin respuesta",
        }
    latency = round(1.4 + (last_octet % 13) * 0.95, 2)
    if tcp_port and mod10 == 7:
        return {
            "status": "DEGRADED",
            "ping_ok": True,
            "tcp_ok": False,
            "latency_ms": latency,
            "error": f"Ping OK, pero puerto TCP {tcp_port} cerrado/inaccesible",
        }
    return {
        "status": "ONLINE",
        "ping_ok": True,
        "tcp_ok": True if tcp_port else None,
        "latency_ms": latency,
        "error": "",
    }


async def probe_device(
    ip_address: str,
    tcp_port: int | None,
    timeout_ms: int = 1200,
    simulate: bool = False,
) -> dict[str, Any]:
    if simulate:
        return _simulate_probe(ip_address, tcp_port)

    if not is_valid_host(ip_address):
        return {
            "status": "OFFLINE",
            "ping_ok": False,
            "tcp_ok": False if tcp_port else None,
            "latency_ms": None,
            "error": f"IP/host inválido: {ip_address}",
        }

    timeout_sec = max(0.2, min(timeout_ms / 1000.0, 5.0))
    if tcp_port is not None and 1 <= tcp_port <= 65535:
        (ping_ok, ping_ms, ping_err), (tcp_ok, tcp_ms, tcp_err) = await asyncio.gather(
            ping_host(ip_address, timeout_ms=timeout_ms),
            probe_tcp(ip_address, tcp_port, timeout_sec=timeout_sec),
        )
        if ping_ok and tcp_ok:
            status = "ONLINE"
            latency = ping_ms if ping_ms is not None else tcp_ms
            error = ""
        elif ping_ok and not tcp_ok:
            status = "DEGRADED"
            latency = ping_ms
            error = f"Ping OK, pero puerto TCP {tcp_port} cerrado/inaccesible"
        elif not ping_ok and tcp_ok:
            status = "ONLINE"
            latency = tcp_ms
            error = f"ICMP bloqueado, pero TCP :{tcp_port} responde"
        else:
            status = "OFFLINE"
            latency = None
            error = tcp_err or ping_err or "Sin respuesta"
        return {
            "status": status,
            "ping_ok": ping_ok,
            "tcp_ok": tcp_ok,
            "latency_ms": latency,
            "error": error,
        }

    ping_ok, ping_ms, ping_err = await ping_host(ip_address, timeout_ms=timeout_ms)
    return {
        "status": "ONLINE" if ping_ok else "OFFLINE",
        "ping_ok": ping_ok,
        "tcp_ok": None,
        "latency_ms": ping_ms if ping_ok else None,
        "error": "" if ping_ok else (ping_err or "Sin respuesta ICMP"),
    }


def device_to_dict(d: NetworkDevice) -> dict[str, Any]:
    return {
        "id": d.id,
        "project_id": d.project_id,
        "tag": d.tag,
        "name": d.name,
        "category": d.category,
        "vendor": d.vendor,
        "model": d.model,
        "ip_address": d.ip_address,
        "tcp_port": d.tcp_port,
        "source": d.source,
        "notes": d.notes,
        "last_status": d.last_status,
        "last_latency_ms": d.last_latency_ms,
        "last_ping_ok": d.last_ping_ok,
        "last_tcp_ok": d.last_tcp_ok,
        "last_error": d.last_error,
        "last_checked_at": d.last_checked_at.isoformat() if d.last_checked_at else None,
    }


def build_summary(devices: list[NetworkDevice]) -> dict[str, int]:
    online = sum(1 for d in devices if d.last_status == "ONLINE")
    degraded = sum(1 for d in devices if d.last_status == "DEGRADED")
    offline = sum(1 for d in devices if d.last_status == "OFFLINE")
    unknown = sum(1 for d in devices if d.last_status == "UNKNOWN")
    return {
        "total": len(devices),
        "online": online,
        "degraded": degraded,
        "offline": offline,
        "unknown": unknown,
    }


async def check_devices_concurrent(
    devices: list[NetworkDevice],
    timeout_ms: int = 1200,
    simulate: bool = False,
    max_concurrency: int = 20,
) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(max(1, max_concurrency))
    now = datetime.now(timezone.utc)

    async def _run(dev: NetworkDevice) -> dict[str, Any]:
        async with sem:
            res = await probe_device(
                dev.ip_address,
                dev.tcp_port,
                timeout_ms=timeout_ms,
                simulate=simulate,
            )
            dev.last_status = res["status"]
            dev.last_ping_ok = res["ping_ok"]
            dev.last_tcp_ok = res["tcp_ok"]
            dev.last_latency_ms = res["latency_ms"]
            dev.last_error = res["error"]
            dev.last_checked_at = now
            return res

    return list(await asyncio.gather(*(_run(d) for d in devices)))


def _valid_ipv4(val: str) -> str:
    m = IPV4_RE.search(val or "")
    if not m:
        return ""
    ip = m.group(1)
    parts = ip.split(".")
    if any(not p.isdigit() or int(p) > 255 for p in parts):
        return ""
    return ip


async def sync_devices_from_project(db: AsyncSession, project_id: int) -> tuple[int, list[NetworkDevice]]:
    existing_res = await db.execute(
        select(NetworkDevice).where(NetworkDevice.project_id == project_id).order_by(NetworkDevice.id)
    )
    existing = list(existing_res.scalars().all())
    existing_keys = {(d.ip_address.strip(), d.tag.strip().upper()) for d in existing}
    added = 0

    def _add_if_missing(
        *,
        ip: str,
        tag: str,
        name: str,
        category: str,
        vendor: str = "",
        model: str = "",
        tcp_port: int | None = None,
        source: str = "signal",
    ) -> None:
        nonlocal added
        clean_ip = _valid_ipv4(ip)
        if not clean_ip:
            return
        clean_tag = (tag or "").strip()
        key = (clean_ip, clean_tag.upper())
        if key in existing_keys:
            return
        dev = NetworkDevice(
            project_id=project_id,
            tag=clean_tag or clean_ip,
            name=(name or clean_tag or clean_ip)[:200],
            category=category,
            vendor=(vendor or "")[:80],
            model=(model or "")[:160],
            ip_address=clean_ip,
            tcp_port=tcp_port,
            source=source,
        )
        db.add(dev)
        existing.append(dev)
        existing_keys.add(key)
        added += 1

    # 1. PLC connections
    conn_res = await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))
    for conn in conn_res.scalars().all():
        ip = _valid_ipv4(conn.host)
        if not ip or ip in ("127.0.0.1", "0.0.0.0"):
            continue
        default_port = conn.port if conn.port and 1 <= conn.port <= 65535 else (102 if conn.vendor == "siemens" else 44818)
        if conn.driver_type == "opcua" and (not conn.port or conn.port == 4840):
            default_port = 4840
        _add_if_missing(
            ip=ip,
            tag="PLC",
            name=conn.name or f"PLC {conn.vendor.title()}",
            category="plc",
            vendor=conn.vendor,
            model=conn.driver_type.upper(),
            tcp_port=default_port,
            source="plc_conn",
        )

    # 2. Drives (servos & VFDs)
    drv_res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id))
    for drv in drv_res.scalars().all():
        if not drv.ip_address:
            continue
        _add_if_missing(
            ip=drv.ip_address,
            tag=drv.tag,
            name=drv.name or f"{drv.drive_category.upper()} {drv.tag}",
            category="servo" if drv.drive_category == "servo" else "vfd",
            vendor=drv.vendor,
            model=drv.model or drv.reference,
            tcp_port=None,
            source="drive",
        )

    # 3. Signals carrying IP addresses in bus_master, bus_node_address, or module
    sig_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    for sig in sig_res.scalars().all():
        for field_val in (sig.bus_master, sig.bus_node_address, sig.module):
            ip = _valid_ipv4(field_val or "")
            if not ip:
                continue
            if sig.bus_type == "ASI":
                cat, port = "gateway", 80
            elif sig.bus_type == "IOLINK":
                cat, port = "iolink_master", 80
            elif sig.bus_type == "CONVEYLINX":
                cat, port = "conveylinx", 44818
            else:
                cat, port = "io_module", None
            label = (sig.bus_master or sig.module or ip).strip()[:120]
            _add_if_missing(
                ip=ip,
                tag=label if not _valid_ipv4(label) else f"{cat.upper()}_{ip.split('.')[-1]}",
                name=label,
                category=cat,
                vendor=sig.plc_vendor,
                model=sig.device_model,
                tcp_port=port,
                source="signal",
            )

    if added > 0:
        await db.commit()
        refreshed = await db.execute(
            select(NetworkDevice).where(NetworkDevice.project_id == project_id).order_by(NetworkDevice.id)
        )
        return added, list(refreshed.scalars().all())
    return 0, existing
