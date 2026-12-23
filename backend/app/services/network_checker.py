import asyncio
import json
import platform
import re
import socket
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


async def ping_host(
    host: str,
    timeout_ms: int = 1200,
    source_ip: str | None = None,
) -> tuple[bool, float | None, str]:
    clean = (host or "").strip()
    if not is_valid_host(clean):
        return False, None, f"Host/IP inválido: {clean!r}"

    clean_src = _valid_ipv4(source_ip or "") if source_ip else ""
    is_win = platform.system().lower().startswith("win")
    if is_win:
        cmd = ["ping", "-n", "1", "-w", str(max(200, min(timeout_ms, 5000)))]
        if clean_src:
            cmd += ["-S", clean_src]
        cmd.append(clean)
    else:
        wait_sec = max(1, round(timeout_ms / 1000))
        cmd = ["ping", "-c", "1", "-W", str(wait_sec)]
        if clean_src:
            cmd += ["-I", clean_src]
        cmd.append(clean)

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


async def probe_tcp(
    host: str,
    port: int,
    timeout_sec: float = 1.2,
    source_ip: str | None = None,
) -> tuple[bool, float | None, str]:
    clean = (host or "").strip()
    if not is_valid_host(clean):
        return False, None, f"Host/IP inválido: {clean!r}"
    if port < 1 or port > 65535:
        return False, None, f"Puerto TCP inválido: {port}"

    clean_src = _valid_ipv4(source_ip or "") if source_ip else ""
    conn_kwargs: dict[str, Any] = {}
    if clean_src and clean != "127.0.0.1" and clean.lower() != "localhost":
        conn_kwargs["local_addr"] = (clean_src, 0)

    t0 = time.perf_counter()
    writer = None
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(clean, port, **conn_kwargs),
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
    source_ip: str | None = None,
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
            ping_host(ip_address, timeout_ms=timeout_ms, source_ip=source_ip),
            probe_tcp(ip_address, tcp_port, timeout_sec=timeout_sec, source_ip=source_ip),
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

    ping_ok, ping_ms, ping_err = await ping_host(ip_address, timeout_ms=timeout_ms, source_ip=source_ip)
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
    source_ip: str | None = None,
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
                source_ip=source_ip,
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


_ADAPTER_CACHE: dict[str, Any] = {"ts": 0.0, "adapters": []}


def _fallback_socket_adapters() -> list[dict[str, Any]]:
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                ips.add(ip)
    except OSError:
        pass
    out = [
        {
            "name": f"Interfaz {ip}",
            "description": "",
            "ip": ip,
            "prefix_len": 24,
            "status": "Up",
            "label": f"{ip} (Interfaz)",
        }
        for ip in sorted(ips)
    ]
    return out


def _windows_net_interfaces() -> list[dict[str, Any]]:
    """Enumerate Windows adapters through GetAdaptersAddresses (no PowerShell/CIM).

    Returns the friendly connection name (``Wi-Fi``, ``Ethernet``, ``LinkManager
    Adapter``…), the adapter description, IPv4 and prefix. This works without
    spawning a child process, which is also required when SignalCopilot runs in
    restricted environments where PowerShell/CIM access is denied.
    """
    import ctypes
    from ctypes import wintypes

    class SOCKADDR(ctypes.Structure):
        _fields_ = [("sa_family", ctypes.c_ushort), ("sa_data", ctypes.c_ubyte * 26)]

    class SOCKET_ADDRESS(ctypes.Structure):
        _fields_ = [("lpSockaddr", ctypes.c_void_p), ("iSockaddrLength", ctypes.c_int)]

    class IP_ADAPTER_UNICAST_ADDRESS(ctypes.Structure):
        pass

    IP_ADAPTER_UNICAST_ADDRESS._fields_ = [
        ("Length", wintypes.ULONG),
        ("Flags", wintypes.ULONG),
        ("Next", ctypes.POINTER(IP_ADAPTER_UNICAST_ADDRESS)),
        ("Address", SOCKET_ADDRESS),
        ("PrefixOrigin", ctypes.c_int),
        ("SuffixOrigin", ctypes.c_int),
        ("DadState", ctypes.c_int),
        ("ValidLifetime", wintypes.ULONG),
        ("PreferredLifetime", wintypes.ULONG),
        ("LeaseLifetime", wintypes.ULONG),
        ("OnLinkPrefixLength", ctypes.c_ubyte),
    ]

    class IP_ADAPTER_ADDRESSES(ctypes.Structure):
        pass

    IP_ADAPTER_ADDRESSES._fields_ = [
        ("Length", wintypes.ULONG),
        ("IfIndex", wintypes.ULONG),
        ("Next", ctypes.POINTER(IP_ADAPTER_ADDRESSES)),
        ("AdapterName", ctypes.c_char_p),
        ("FirstUnicastAddress", ctypes.POINTER(IP_ADAPTER_UNICAST_ADDRESS)),
        ("FirstAnycastAddress", ctypes.c_void_p),
        ("FirstMulticastAddress", ctypes.c_void_p),
        ("FirstDnsServerAddress", ctypes.c_void_p),
        ("DnsSuffix", ctypes.c_wchar_p),
        ("Description", ctypes.c_wchar_p),
        ("FriendlyName", ctypes.c_wchar_p),
        ("PhysicalAddress", ctypes.c_ubyte * 8),
        ("PhysicalAddressLength", wintypes.ULONG),
        ("Flags", wintypes.ULONG),
        ("Mtu", wintypes.ULONG),
        ("IfType", wintypes.ULONG),
        ("OperStatus", ctypes.c_int),
    ]

    iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)
    get_adapters = iphlpapi.GetAdaptersAddresses
    get_adapters.argtypes = [
        wintypes.ULONG,
        wintypes.ULONG,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.ULONG),
    ]
    get_adapters.restype = wintypes.ULONG

    af_inet = 2
    flags = 0x2 | 0x4 | 0x8  # skip anycast, multicast and DNS server addresses
    size = wintypes.ULONG(0)
    ret = get_adapters(af_inet, flags, None, None, ctypes.byref(size))
    bufsize = max(int(size.value), 1024)
    buffer = None
    for _ in range(4):
        buffer = ctypes.create_string_buffer(bufsize)
        ret = get_adapters(af_inet, flags, None, buffer, ctypes.byref(size))
        if ret == 0:
            break
        if ret == 111:  # ERROR_BUFFER_OVERFLOW: retry with the required size
            bufsize = max(int(size.value), bufsize * 2)
            continue
        raise OSError(f"GetAdaptersAddresses error {ret}")
    if buffer is None or ret != 0:
        return []

    status_names = {
        1: "Up",
        2: "Down",
        3: "Testing",
        4: "Unknown",
        5: "Dormant",
        6: "NotPresent",
        7: "LowerLayerDown",
    }
    result: list[dict[str, Any]] = []
    adapter_ptr = ctypes.cast(buffer, ctypes.POINTER(IP_ADAPTER_ADDRESSES))
    while adapter_ptr:
        adapter = adapter_ptr.contents
        name = (adapter.FriendlyName or adapter.Description or "").strip()
        desc = (adapter.Description or "").strip()
        status = status_names.get(int(adapter.OperStatus), "Unknown")
        # Skip software loopback adapters (IF_TYPE_SOFTWARE_LOOPBACK = 24)
        if int(adapter.IfType) != 24:
            unicast_ptr = adapter.FirstUnicastAddress
            while unicast_ptr:
                unicast = unicast_ptr.contents
                if unicast.Address.lpSockaddr:
                    sockaddr_ptr = ctypes.cast(unicast.Address.lpSockaddr, ctypes.POINTER(SOCKADDR))
                    sockaddr = sockaddr_ptr.contents
                    if sockaddr.sa_family == af_inet:
                        ip = socket.inet_ntoa(bytes(sockaddr.sa_data[2:6]))
                        if not ip.startswith("127.") and not ip.startswith("169.254."):
                            prefix = int(unicast.OnLinkPrefixLength) or 24
                            display_name = name or f"Interfaz {ip}"
                            result.append(
                                {
                                    "name": display_name,
                                    "description": desc,
                                    "ip": ip,
                                    "prefix_len": prefix,
                                    "status": status,
                                    "label": f"{display_name} · {ip}/{prefix}"
                                    + (f" ({desc})" if desc else ""),
                                }
                            )
                unicast_ptr = unicast.Next
        adapter_ptr = adapter.Next
    return result


async def list_network_adapters(cache_ttl_sec: float = 5.0) -> list[dict[str, Any]]:
    now = time.monotonic()
    if _ADAPTER_CACHE["adapters"] and (now - _ADAPTER_CACHE["ts"]) < cache_ttl_sec:
        return list(_ADAPTER_CACHE["adapters"])

    adapters: list[dict[str, Any]] = []
    if platform.system().lower().startswith("win"):
        try:
            adapters = _windows_net_interfaces()
        except Exception as exc:
            logger.warning("No se pudieron enumerar las interfaces de red: %s", exc)
            adapters = []

    if not adapters:
        adapters = _fallback_socket_adapters()

    adapters.sort(key=lambda a: (0 if a["status"].lower() == "up" else 1, a["name"].lower(), a["ip"]))
    _ADAPTER_CACHE["ts"] = now
    _ADAPTER_CACHE["adapters"] = adapters
    return list(adapters)


async def autodetect_plc_protocol(
    host: str,
    vendor_hint: str = "",
    source_ip: str | None = None,
    timeout_ms: int = 1200,
    preferred_driver: str = "",
) -> dict[str, Any]:
    clean = (host or "").strip()
    if not is_valid_host(clean):
        return {
            "host": clean,
            "valid_host": False,
            "source_ip": source_ip or "",
            "ping_ok": False,
            "ping_latency_ms": None,
            "ping_error": "Host/IP inválido",
            "ports": [],
            "suggested": None,
            "message": f"Dirección IP o host inválido: {clean!r}",
        }

    timeout_sec = max(0.2, min(timeout_ms / 1000.0, 5.0))
    targets = [
        (102, "Siemens S7 (PUT/GET)"),
        (4840, "OPC UA"),
        (44818, "EtherNet/IP CIP"),
        (80, "Web / Diagnóstico"),
    ]
    ping_task = ping_host(clean, timeout_ms=timeout_ms, source_ip=source_ip)
    port_tasks = [probe_tcp(clean, p, timeout_sec=timeout_sec, source_ip=source_ip) for p, _ in targets]
    results = await asyncio.gather(ping_task, *port_tasks)
    ping_ok, ping_ms, ping_err = results[0]

    port_rows: list[dict[str, Any]] = []
    open_ports: set[int] = set()
    for (p, label), (ok, ms, err) in zip(targets, results[1:]):
        if ok:
            open_ports.add(p)
        port_rows.append(
            {
                "port": p,
                "label": label,
                "open": ok,
                "latency_ms": ms,
                "error": err,
            }
        )

    vh = (vendor_hint or "").strip().lower()
    preferred = (preferred_driver or "").strip().lower()
    suggested: dict[str, Any] | None = None

    # Respect the driver the technician has selected when its port is open.
    if preferred == "siemens_s7" and 102 in open_ports:
        suggested = {
            "driver_type": "siemens_s7",
            "vendor": "siemens",
            "port": 102,
            "endpoint_url": "",
            "reason": (
                "Se mantiene Siemens S7 (:102 abierto) porque es el driver seleccionado. "
                + (
                    "También está abierto OPC UA (:4840); puedes cambiar manualmente si lo prefieres."
                    if 4840 in open_ports
                    else "Verifica que PUT/GET esté habilitado en TIA Portal."
                )
            ),
        }
    elif preferred == "opcua" and 4840 in open_ports:
        vend = vh if vh in ("siemens", "omron", "rockwell") else "siemens"
        suggested = {
            "driver_type": "opcua",
            "vendor": vend,
            "port": 4840,
            "endpoint_url": f"opc.tcp://{clean}:4840",
            "reason": (
                "Se mantiene OPC UA (:4840 abierto) porque es el driver seleccionado."
                + (" También está abierto Siemens S7 (:102)." if 102 in open_ports else "")
            ),
        }
    elif preferred in ("omron_cip", "rockwell_logix") and 44818 in open_ports:
        vend = "rockwell" if preferred == "rockwell_logix" else "omron"
        suggested = {
            "driver_type": preferred,
            "vendor": vend,
            "port": 44818,
            "endpoint_url": "",
            "reason": (
                f"Se mantiene {'Rockwell Logix' if vend == 'rockwell' else 'Omron CIP'} "
                "(:44818 abierto) porque es el driver seleccionado."
            ),
        }
    elif 4840 in open_ports and 102 in open_ports:
        suggested = {
            "driver_type": "opcua",
            "vendor": "siemens",
            "port": 4840,
            "endpoint_url": f"opc.tcp://{clean}:4840",
            "reason": "Puertos OPC UA (:4840) y Siemens S7 (:102) abiertos. Se recomienda OPC UA (soporta DBs optimizados); también puedes usar S7 clásico (:102).",
        }
    elif 102 in open_ports:
        suggested = {
            "driver_type": "siemens_s7",
            "vendor": "siemens",
            "port": 102,
            "endpoint_url": "",
            "reason": "Puerto Siemens S7 (:102) abierto. Verifica que PUT/GET esté habilitado en TIA Portal.",
        }
    elif 44818 in open_ports:
        drv = "rockwell_logix" if vh == "rockwell" else "omron_cip"
        vend = "rockwell" if vh == "rockwell" else "omron"
        suggested = {
            "driver_type": drv,
            "vendor": vend,
            "port": 44818,
            "endpoint_url": "",
            "reason": (
                "Puerto EtherNet/IP CIP (:44818) abierto. Sugerido Rockwell Logix CIP (revisa el Slot si es ControlLogix)."
                if vend == "rockwell"
                else "Puerto EtherNet/IP CIP (:44818) abierto. Sugerido Omron CIP (variables globales publicadas en red). Si es Rockwell, cambia a Rockwell Logix CIP."
            ),
        }
    elif 4840 in open_ports:
        vend = vh if vh in ("siemens", "omron", "rockwell") else "siemens"
        suggested = {
            "driver_type": "opcua",
            "vendor": vend,
            "port": 4840,
            "endpoint_url": f"opc.tcp://{clean}:4840",
            "reason": "Puerto OPC UA (:4840) abierto. Configura usuario y contraseña si el servidor requiere autenticación.",
        }

    if suggested is not None:
        msg = suggested["reason"]
    elif ping_ok:
        msg = "El equipo responde a ping, pero los puertos PLC (102 / 4840 / 44818) están cerrados o filtrados. Activa PUT/GET, OPC UA o EtherNet/IP en el PLC."
    else:
        msg = "Sin respuesta ICMP ni puertos PLC abiertos. Comprueba el cableado, la subred de tu portátil y la tarjeta de red (NIC) seleccionada."

    return {
        "host": clean,
        "valid_host": True,
        "source_ip": source_ip or "",
        "ping_ok": ping_ok,
        "ping_latency_ms": ping_ms,
        "ping_error": ping_err,
        "ports": port_rows,
        "suggested": suggested,
        "message": msg,
    }
