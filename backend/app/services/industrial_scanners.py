"""Industrial network discovery utilities:
1. IP Subnet Scanner (ICMP + ARP/OUI + Industrial TCP ports).
2. PROFINET DCP Scanner (PRONETA-style Identify All + Flash LED + anomaly detection).
3. EtherCAT Analyzer (BRD/APRD slave discovery, AL status, DL links, RX/CRC error counters).

Works live (via Npcap Layer-2 in ``l2_pcap`` or standard OS sockets/ping) and in
realistic ``simulate=True`` mode for offline demos and automated tests.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import struct
import time
from typing import Any

from app.services.l2_pcap import (
    get_pcap_status,
    list_pcap_interfaces,
    match_pcap_interface,
    send_and_capture,
)
from app.services.network_checker import ping_host, probe_tcp

MAX_IP_SCAN_HOSTS = 512

# Common industrial automation IEEE OUI prefixes (XX:XX:XX)
OUI_VENDORS: dict[str, str] = {
    "00:0E:8C": "Siemens",
    "00:1B:1B": "Siemens",
    "28:63:36": "Siemens",
    "AC:64:17": "Siemens",
    "00:00:0A": "Omron",
    "00:0C:E1": "Omron",
    "E8:11:32": "Omron",
    "00:00:BC": "Rockwell / Allen-Bradley",
    "00:1D:9C": "Rockwell / Allen-Bradley",
    "E4:90:69": "Rockwell / Allen-Bradley",
    "00:0C:2A": "Lenze",
    "00:11:88": "Lenze",
    "00:02:A2": "IFM Electronic",
    "00:0F:73": "IFM Electronic",
    "00:14:97": "Bihl+Wiedemann",
    "00:01:05": "Beckhoff",
    "00:0E:CF": "PROFINET Multicast",
    "00:0B:AB": "Advantech",
    "00:0E:F0": "Festo",
    "00:19:F9": "SEW-Eurodrive",
    "00:08:72": "Murrelektronik",
    "00:07:46": "Turck",
    "00:07:05": "Balluff",
    "00:0A:59": "Phoenix Contact",
    "00:A0:45": "Phoenix Contact",
    "00:1D:E1": "WAGO",
    "00:30:DE": "WAGO",
    "00:15:3C": "SICK",
    "00:06:77": "SICK",
    "00:16:D7": "Keyence",
    "00:0A:65": "Weidmüller",
    "00:90:E8": "Moxa",
    "00:11:B1": "Hirschmann",
    "00:80:63": "Hirschmann",
    "00:13:95": "Pilz",
    "00:0C:D5": "ABB",
    "00:24:54": "ABB",
    "00:00:54": "Schneider Electric",
    "00:80:F4": "Schneider Electric",
    "00:0E:C6": "Insight / ConveyLinx",
    "00:20:4A": "Insight / ConveyLinx",
    "00:E0:4C": "Realtek",
}

PROFINET_VENDORS: dict[int, str] = {
    0x002A: "Siemens",
    0x0109: "IFM Electronic",
    0x011A: "Bihl+Wiedemann",
    0x007E: "Lenze",
    0x00C6: "SEW-Eurodrive",
    0x00B0: "Phoenix Contact",
    0x009E: "Festo",
    0x011C: "Balluff",
    0x010A: "Murrelektronik",
    0x0107: "Turck",
    0x0117: "SICK",
    0x012B: "Omron",
    0x011E: "Beckhoff",
    0x001D: "ABB",
    0x00D8: "WAGO",
    0x0125: "Pilz",
    0x010D: "Keyence",
    0x0083: "Rockwell / Allen-Bradley",
    0x0264: "Insight / ConveyLinx",
}

ETHERCAT_VENDORS: dict[int, str] = {
    0x00000002: "Beckhoff Automation",
    0x00000083: "Omron Corporation",
    0x0000001D: "Festo",
    0x00000044: "IFM Electronic",
    0x0000003B: "Lenze",
    0x00000059: "SEW-Eurodrive",
    0x0000009A: "Bihl+Wiedemann",
    0x0000001A: "Delta Electronics",
    0x00000073: "Keyence",
    0x00000100: "SICK",
    0x000001A8: "SMC Corporation",
    0x00000026: "ABB",
    0x000000E4: "Pilz",
}

ETHERCAT_AL_STATES: dict[int, str] = {
    0x01: "INIT",
    0x02: "PRE-OP",
    0x03: "BOOT",
    0x04: "SAFE-OP",
    0x08: "OP",
}

ETHERCAT_AL_STATUS_CODES: dict[int, str] = {
    0x0000: "OK / Sin errores",
    0x0001: "Error no especificado",
    0x0002: "Sin memoria",
    0x0011: "Cambio de estado inválido",
    0x0012: "Estado solicitado desconocido",
    0x0013: "Bootstrap no soportado",
    0x0014: "Firmware inválido",
    0x0015: "Configuración mailbox inválida (boot)",
    0x0016: "Configuración mailbox inválida (pre-op)",
    0x0017: "Configuración SyncManager inválida",
    0x0018: "Entradas no válidas",
    0x0019: "Salidas no válidas",
    0x001A: "Error de sincronización",
    0x001B: "Watchdog de SyncManager expirado",
    0x001C: "Tipos de SyncManager inválidos",
    0x001D: "Configuración SM de salida inválida",
    0x001E: "Configuración SM de entrada inválida",
    0x001F: "Configuración de watchdog inválida",
    0x0024: "Configuración de entradas inválida",
    0x0025: "Configuración de salidas inválida",
    0x0027: "Configuración DC SYNC inválida",
    0x0028: "Configuración DC Latch inválida",
    0x0029: "Error de PLL",
    0x002A: "Error de sincronización DC",
    0x002B: "Error de tiempo de ciclo DC inválido",
    0x002C: "Error de tiempo de sincronización DC0",
    0x0030: "DC no inicializado",
}

INDUSTRIAL_TCP_PORTS: list[tuple[int, str]] = [
    (102, "S7"),
    (4840, "OPC UA"),
    (44818, "EIP/CIP"),
    (502, "Modbus"),
    (80, "HTTP"),
    (443, "HTTPS"),
]

_ARP_LINE_RE = re.compile(
    r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})"
)
_RANGE_RE = re.compile(r"^(\d{1,3}\.\d{1,3}\.\d{1,3})\.(\d{1,3})-(\d{1,3})$")

PN_MULTICAST_MAC = b"\x01\x0e\xcf\x00\x00\x00"
PN_ETHERTYPE = 0x8892
ECAT_ETHERTYPE = 0x88A4


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_mac(mac: str) -> str:
    clean = re.sub(r"[^0-9a-fA-F]", "", mac or "").upper()
    if len(clean) != 12:
        return (mac or "").strip().upper()
    return ":".join(clean[i : i + 2] for i in range(0, 12, 2))


def mac_bytes_to_str(raw: bytes) -> str:
    return ":".join(f"{b:02X}" for b in raw[:6])


def mac_str_to_bytes(mac: str) -> bytes:
    clean = re.sub(r"[^0-9a-fA-F]", "", mac or "")
    if len(clean) != 12:
        raise ValueError(f"Dirección MAC inválida: {mac!r}")
    return bytes.fromhex(clean)


def lookup_oui_vendor(mac: str) -> str:
    norm = normalize_mac(mac)
    if len(norm) < 8:
        return ""
    return OUI_VENDORS.get(norm[:8], "")


def parse_ip_range(target: str, max_hosts: int = MAX_IP_SCAN_HOSTS) -> list[str]:
    """Parse CIDR (``192.168.0.0/24``), range (``192.168.0.1-50``) or single IP."""
    spec = (target or "").strip()
    if not spec:
        raise ValueError("Especifica un rango IP o subred CIDR")

    # Shorthand range: a.b.c.start-end
    m = _RANGE_RE.match(spec)
    if m:
        prefix, start_s, end_s = m.group(1), m.group(2), m.group(3)
        start, end = int(start_s), int(end_s)
        if not (0 <= start <= 255 and 0 <= end <= 255):
            raise ValueError(f"Octeto fuera de rango en {spec!r}")
        if start > end:
            start, end = end, start
        # Validate base prefix
        ipaddress.IPv4Address(f"{prefix}.{start}")
        count = end - start + 1
        if count > max_hosts:
            raise ValueError(f"Rango demasiado grande ({count} hosts). Máximo permitido: {max_hosts}")
        return [f"{prefix}.{i}" for i in range(start, end + 1)]

    # Single IPv4
    if "/" not in spec:
        addr = ipaddress.IPv4Address(spec)
        return [str(addr)]

    # CIDR
    net = ipaddress.IPv4Network(spec, strict=False)
    hosts = list(net.hosts()) if net.prefixlen < 31 else [ipaddress.IPv4Address(ip) for ip in net]
    if len(hosts) > max_hosts:
        raise ValueError(f"Subred /{net.prefixlen} tiene {len(hosts)} hosts. Máximo permitido: {max_hosts}")
    return [str(h) for h in hosts]


def infer_device_type(open_ports: list[int], vendor: str) -> tuple[str, int | None]:
    """Infer SignalCopilot NetworkDevice category and suggested TCP port."""
    ports = set(open_ports)
    v = (vendor or "").lower()
    if 102 in ports:
        return "plc", 102
    if 4840 in ports and ("siemens" in v or "omron" in v or "beckhoff" in v or "rockwell" in v):
        return "plc", 4840
    if 44818 in ports:
        if "conveylinx" in v or "insight" in v:
            return "conveylinx", 44818
        if "rockwell" in v or "omron" in v:
            return "plc", 44818
        return "io_module", 44818
    if "bihl" in v:
        return "gateway", 80 if 80 in ports else None
    if "ifm" in v or "balluff" in v or "turck" in v or "murr" in v or "sick" in v:
        return "iolink_master", 80 if 80 in ports else None
    if "lenze" in v or "sew" in v:
        return "vfd", 80 if 80 in ports else None
    if "hirschmann" in v or "moxa" in v:
        return "switch", 80 if 80 in ports else (443 if 443 in ports else None)
    if 4840 in ports:
        return "plc", 4840
    if 502 in ports:
        return "io_module", 502
    if 80 in ports:
        return "other", 80
    if 443 in ports:
        return "other", 443
    return "other", None


def get_scanner_capabilities() -> dict[str, Any]:
    status = get_pcap_status()
    return {
        "npcap_available": status["available"],
        "npcap_path": status.get("path"),
        "npcap_error": status.get("error"),
        "interfaces": list_pcap_interfaces() if status["available"] else [],
    }


async def _read_os_arp_table() -> dict[str, str]:
    table: dict[str, str] = {}
    proc: asyncio.subprocess.Process | None = None
    try:
        proc = await asyncio.create_subprocess_exec(
            "arp",
            "-a",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, _ = await asyncio.wait_for(proc.communicate(), timeout=3.0)
        text = stdout_b.decode("utf-8", errors="ignore")
        for line in text.splitlines():
            m = _ARP_LINE_RE.search(line)
            if m:
                ip, mac = m.group(1), normalize_mac(m.group(2))
                if mac != "FF:FF:FF:FF:FF:FF" and mac != "00:00:00:00:00:00":
                    table[ip] = mac
    except Exception:
        if proc is not None and proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
    return table


# ---------------------------------------------------------------------------
# 1. IP Subnet Scanner
# ---------------------------------------------------------------------------

def _simulated_ip_scan(target: str, existing_ips: set[str]) -> list[dict[str, Any]]:
    try:
        ips = parse_ip_range(target)
        base = ".".join(ips[0].split(".")[:3]) if ips else "192.168.0"
    except ValueError:
        base = "192.168.0"

    samples = [
        (1, "28:63:36:10:42:01", 1.2, [102, 4840, 80, 443], "plc", 4840, "PLC CPU S7-1500"),
        (2, "28:63:36:10:42:22", 2.1, [80, 443], "hmi", 80, "HMI Unified Comfort"),
        (10, "00:0E:8C:AA:11:0A", 1.8, [102, 80], "servo", 102, "Servo SINAMICS S200"),
        (15, "00:0C:2A:45:01:15", 2.4, [80, 502], "vfd", 80, "Variador Lenze i550/Motec"),
        (20, "00:14:97:08:77:20", 1.9, [80], "gateway", 80, "Pasarela ASi Bihl+Wiedemann"),
        (30, "00:02:A2:51:12:30", 2.6, [80], "iolink_master", 80, "Master IO-Link IFM AL1300"),
        (40, "00:0E:C6:22:91:40", 1.5, [44818, 80], "conveylinx", 44818, "ConveyLinx ERSC"),
        (250, "00:90:E8:77:33:FA", 0.9, [80, 443], "switch", 80, "Switch Industrial Managed"),
    ]
    hosts: list[dict[str, Any]] = []
    for last_oct, mac, lat, ports, cat, def_port, note in samples:
        ip = f"{base}.{last_oct}"
        vendor = lookup_oui_vendor(mac)
        ordered_ports = [p for p, _ in INDUSTRIAL_TCP_PORTS if p in ports]
        port_labels = [lbl for p, lbl in INDUSTRIAL_TCP_PORTS if p in ports]
        hosts.append(
            {
                "ip": ip,
                "alive": True,
                "latency_ms": lat,
                "mac": mac,
                "vendor": vendor,
                "open_ports": ordered_ports,
                "port_labels": port_labels,
                "category": cat,
                "default_tcp_port": def_port,
                "in_project": ip in existing_ips,
                "suggested_name": note,
            }
        )
    return hosts


async def scan_ip_subnet(
    target: str,
    *,
    source_ip: str | None = None,
    timeout_ms: int = 800,
    simulate: bool = False,
    existing_ips: set[str] | None = None,
) -> dict[str, Any]:
    existing = existing_ips or set()
    t0 = time.perf_counter()

    if simulate:
        hosts = _simulated_ip_scan(target, existing)
        return {
            "target": target,
            "simulated": True,
            "source_ip": source_ip or "",
            "scanned_count": len(hosts) if "/" not in target else min(254, len(parse_ip_range(target))),
            "alive_count": len(hosts),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "hosts": hosts,
        }

    ip_list = parse_ip_range(target)
    sem = asyncio.Semaphore(48)
    timeout_sec = max(0.25, min(timeout_ms / 1000.0, 2.5))

    async def _ping_one(ip: str) -> tuple[str, bool, float | None]:
        async with sem:
            ok, ms, _ = await ping_host(ip, timeout_ms=timeout_ms, source_ip=source_ip)
            return ip, ok, ms

    ping_results = await asyncio.gather(*(_ping_one(ip) for ip in ip_list))
    arp_table = await _read_os_arp_table()

    # Keep hosts responding to ICMP or already present in the ARP cache inside the target list
    alive_map: dict[str, float | None] = {}
    for ip, ok, ms in ping_results:
        if ok:
            alive_map[ip] = ms

    target_set = set(ip_list)
    for ip in arp_table:
        if ip in target_set and ip not in alive_map:
            alive_map[ip] = None

    port_sem = asyncio.Semaphore(48)

    async def _probe_host(ip: str, latency_ms: float | None) -> dict[str, Any]:
        async def _p(port: int) -> int | None:
            async with port_sem:
                ok, _, _ = await probe_tcp(ip, port, timeout_sec=min(0.6, timeout_sec), source_ip=source_ip)
                return port if ok else None

        found = await asyncio.gather(*(_p(p) for p, _ in INDUSTRIAL_TCP_PORTS))
        open_ports = [p for p in found if p is not None]
        port_labels = [lbl for p, lbl in INDUSTRIAL_TCP_PORTS if p in open_ports]
        mac = arp_table.get(ip, "")
        vendor = lookup_oui_vendor(mac) if mac else ""
        cat, def_port = infer_device_type(open_ports, vendor)
        return {
            "ip": ip,
            "alive": True,
            "latency_ms": latency_ms,
            "mac": mac,
            "vendor": vendor,
            "open_ports": open_ports,
            "port_labels": port_labels,
            "category": cat,
            "default_tcp_port": def_port,
            "in_project": ip in existing,
            "suggested_name": f"{vendor} ({ip})" if vendor else ip,
        }

    hosts = list(await asyncio.gather(*(_probe_host(ip, ms) for ip, ms in alive_map.items())))
    # Filter out ARP-only ghosts that have neither ping nor open TCP ports? Keep them if MAC exists
    hosts.sort(key=lambda h: ipaddress.IPv4Address(h["ip"]))

    return {
        "target": target,
        "simulated": False,
        "source_ip": source_ip or "",
        "scanned_count": len(ip_list),
        "alive_count": len(hosts),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "hosts": hosts,
    }


# ---------------------------------------------------------------------------
# 2. PROFINET DCP (PRONETA-style)
# ---------------------------------------------------------------------------

def build_dcp_identify_all_frame(src_mac: str, xid: int = 0x10000001) -> bytes:
    """Build PROFINET DCP Identify-All multicast Ethernet frame (EtherType 0x8892)."""
    src = mac_str_to_bytes(src_mac)
    eth_hdr = PN_MULTICAST_MAC + src + struct.pack("!H", PN_ETHERTYPE)
    # DCP block: Option=0xFF (All), Suboption=0xFF (All), Length=0
    block = struct.pack("!BBH", 0xFF, 0xFF, 0)
    # FrameID=0xFEFE (Identify Request), ServiceID=0x05 (Identify), ServiceType=0x00 (Request),
    # Xid (4B), ResponseDelay=0x0001 (2B), DCPDataLength (2B)
    dcp_hdr = struct.pack("!HBBIHH", 0xFEFE, 0x05, 0x00, xid & 0xFFFFFFFF, 1, len(block))
    frame = eth_hdr + dcp_hdr + block
    if len(frame) < 60:
        frame += b"\x00" * (60 - len(frame))
    return frame


def build_dcp_flash_led_frame(src_mac: str, target_mac: str, xid: int = 0x20000001) -> bytes:
    """Build PROFINET DCP Set Signal (Flash LED) unicast Ethernet frame."""
    dst = mac_str_to_bytes(target_mac)
    src = mac_str_to_bytes(src_mac)
    eth_hdr = dst + src + struct.pack("!H", PN_ETHERTYPE)
    # Block: Option=0x05 (Control), Suboption=0x03 (Signal), Length=4,
    # BlockQualifier=0x0000 (temp), SignalValue=0x0100 (Flash once/3s)
    block = struct.pack("!BBHHH", 0x05, 0x03, 4, 0x0000, 0x0100)
    # FrameID=0xFEFD (Get/Set), ServiceID=0x04 (Set), ServiceType=0x00 (Request)
    dcp_hdr = struct.pack("!HBBIHH", 0xFEFD, 0x04, 0x00, xid & 0xFFFFFFFF, 0, len(block))
    frame = eth_hdr + dcp_hdr + block
    if len(frame) < 60:
        frame += b"\x00" * (60 - len(frame))
    return frame


def parse_dcp_identify_response(frame: bytes) -> dict[str, Any] | None:
    """Parse a PROFINET DCP Identify Response frame (EtherType 0x8892)."""
    if len(frame) < 26:
        return None
    offset = 12
    etype = struct.unpack_from("!H", frame, offset)[0]
    if etype == 0x8100:
        offset += 4
        if len(frame) < offset + 14:
            return None
        etype = struct.unpack_from("!H", frame, offset)[0]
    if etype != PN_ETHERTYPE:
        return None
    offset += 2

    src_mac = mac_bytes_to_str(frame[6:12])
    frame_id, service_id, service_type, _xid, _resp_delay, data_len = struct.unpack_from(
        "!HBBIHH", frame, offset
    )
    # Identify Response: FrameID 0xFEFF, ServiceID 0x05, ServiceType 0x01
    if frame_id != 0xFEFF or service_id != 0x05 or service_type != 0x01:
        return None

    pos = offset + 12
    end = min(len(frame), pos + data_len)

    name_of_station = ""
    device_type = ""
    ip = ""
    netmask = ""
    gateway = ""
    vendor_id = 0
    device_id = 0
    role_bits = 0

    while pos + 4 <= end:
        opt, subopt, blen = struct.unpack_from("!BBH", frame, pos)
        pos += 4
        val = frame[pos : pos + blen]
        # Skip 2-byte BlockInfo present in Identify responses
        if opt == 0x01 and subopt == 0x02 and len(val) >= 14:
            # IP Parameter: BlockInfo(2) + IP(4) + Mask(4) + GW(4)
            ip = ".".join(str(b) for b in val[2:6])
            netmask = ".".join(str(b) for b in val[6:10])
            gateway = ".".join(str(b) for b in val[10:14])
        elif opt == 0x02 and subopt == 0x01 and len(val) >= 2:
            device_type = val[2:].decode("utf-8", errors="ignore").strip("\x00 ")
        elif opt == 0x02 and subopt == 0x02 and len(val) >= 2:
            name_of_station = val[2:].decode("utf-8", errors="ignore").strip("\x00 ")
        elif opt == 0x02 and subopt == 0x03 and len(val) >= 6:
            vendor_id, device_id = struct.unpack_from("!HH", val, 2)
        elif opt == 0x02 and subopt == 0x04 and len(val) >= 3:
            role_bits = val[2]

        pos += blen + (blen % 2)  # DCP blocks are padded to 16-bit word boundary

    roles: list[str] = []
    if role_bits & 0x01:
        roles.append("IO-Device")
    if role_bits & 0x02:
        roles.append("IO-Controller")
    if role_bits & 0x04:
        roles.append("IO-Multidevice")
    if role_bits & 0x08:
        roles.append("PN-Supervisor")

    vendor = PROFINET_VENDORS.get(vendor_id) or lookup_oui_vendor(src_mac) or (f"Vendor 0x{vendor_id:04X}" if vendor_id else "")
    return {
        "mac": src_mac,
        "name_of_station": name_of_station,
        "device_type": device_type,
        "ip": ip,
        "netmask": netmask,
        "gateway": gateway,
        "vendor_id": f"0x{vendor_id:04X}" if vendor_id else "",
        "device_id": f"0x{device_id:04X}" if device_id else "",
        "vendor": vendor,
        "role": ", ".join(roles) if roles else "IO-Device",
        "anomalies": [],
    }


def annotate_profinet_anomalies(devices: list[dict[str, Any]]) -> list[str]:
    """Detect duplicate IP, duplicate NameOfStation, missing IP and missing name."""
    ip_counts: dict[str, int] = {}
    name_counts: dict[str, int] = {}
    for d in devices:
        d["anomalies"] = []
        ip = (d.get("ip") or "").strip()
        name = (d.get("name_of_station") or "").strip().lower()
        if ip and ip != "0.0.0.0":
            ip_counts[ip] = ip_counts.get(ip, 0) + 1
        if name:
            name_counts[name] = name_counts.get(name, 0) + 1

    global_issues: list[str] = []
    for d in devices:
        ip = (d.get("ip") or "").strip()
        name = (d.get("name_of_station") or "").strip()
        if not ip or ip == "0.0.0.0":
            d["anomalies"].append("SIN IP (0.0.0.0)")
        elif ip_counts.get(ip, 0) > 1:
            d["anomalies"].append(f"IP DUPLICADA ({ip})")
        if not name:
            d["anomalies"].append("SIN NameOfStation")
        elif name_counts.get(name.lower(), 0) > 1:
            d["anomalies"].append(f"NOMBRE DUPLICADO ({name})")

    for ip, cnt in sorted(ip_counts.items()):
        if cnt > 1:
            global_issues.append(f"IP duplicada detectada: {ip} ({cnt} equipos)")
    for nm, cnt in sorted(name_counts.items()):
        if cnt > 1:
            global_issues.append(f"NameOfStation duplicado: {nm} ({cnt} equipos)")
    missing_ip = sum(1 for d in devices if not d.get("ip") or d.get("ip") == "0.0.0.0")
    if missing_ip:
        global_issues.append(f"{missing_ip} equipo(s) sin dirección IP asignada")
    missing_name = sum(1 for d in devices if not (d.get("name_of_station") or "").strip())
    if missing_name:
        global_issues.append(f"{missing_name} equipo(s) sin NameOfStation")

    return global_issues


def _simulated_profinet_devices() -> list[dict[str, Any]]:
    return [
        {
            "mac": "28:63:36:10:42:01",
            "name_of_station": "plc-linea-p01",
            "device_type": "S7-1500 CPU 1515F-2 PN",
            "ip": "192.168.0.1",
            "netmask": "255.255.255.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x002A",
            "device_id": "0x010E",
            "vendor": "Siemens",
            "role": "IO-Controller",
            "anomalies": [],
        },
        {
            "mac": "28:63:36:22:10:05",
            "name_of_station": "et200sp-armario-a1",
            "device_type": "IM 155-6 PN HF",
            "ip": "192.168.0.5",
            "netmask": "255.255.255.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x002A",
            "device_id": "0x0313",
            "vendor": "Siemens",
            "role": "IO-Device",
            "anomalies": [],
        },
        {
            "mac": "00:0E:8C:AA:11:10",
            "name_of_station": "servo-316m1",
            "device_type": "SINAMICS S200 PN",
            "ip": "192.168.0.10",
            "netmask": "255.255.255.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x002A",
            "device_id": "0x051A",
            "vendor": "Siemens",
            "role": "IO-Device",
            "anomalies": [],
        },
        {
            "mac": "00:14:97:08:77:20",
            "name_of_station": "asi-gw-bw01",
            "device_type": "BWU3164 ASi-5/ASi-3 PN",
            "ip": "192.168.0.20",
            "netmask": "255.255.255.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x011A",
            "device_id": "0x0041",
            "vendor": "Bihl+Wiedemann",
            "role": "IO-Device",
            "anomalies": [],
        },
        {
            "mac": "00:02:A2:51:12:30",
            "name_of_station": "iol-master-al1300",
            "device_type": "IFM AL1300 IO-Link Master",
            "ip": "192.168.0.30",
            "netmask": "255.255.255.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x0109",
            "device_id": "0x0082",
            "vendor": "IFM Electronic",
            "role": "IO-Device",
            "anomalies": [],
        },
        {
            "mac": "00:0C:2A:45:01:15",
            "name_of_station": "vfd-401a1",
            "device_type": "Lenze i550 motec PN",
            "ip": "192.168.0.30",  # Intentional duplicate IP anomaly in simulation
            "netmask": "255.255.255.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x007E",
            "device_id": "0x0212",
            "vendor": "Lenze",
            "role": "IO-Device",
            "anomalies": [],
        },
        {
            "mac": "00:0E:8C:FF:00:99",
            "name_of_station": "",  # Intentional uncommissioned device in simulation
            "device_type": "IM 155-6 PN ST",
            "ip": "0.0.0.0",
            "netmask": "0.0.0.0",
            "gateway": "0.0.0.0",
            "vendor_id": "0x002A",
            "device_id": "0x0311",
            "vendor": "Siemens",
            "role": "IO-Device",
            "anomalies": [],
        },
    ]


async def scan_profinet_dcp(
    *,
    source_ip: str | None = None,
    listen_sec: float = 1.5,
    simulate: bool = False,
    existing_ips: set[str] | None = None,
) -> dict[str, Any]:
    existing = existing_ips or set()
    t0 = time.perf_counter()

    if simulate:
        devices = _simulated_profinet_devices()
        issues = annotate_profinet_anomalies(devices)
        for d in devices:
            d["in_project"] = bool(d.get("ip")) and d["ip"] in existing
        return {
            "simulated": True,
            "interface": "Simulador interno (PRONETA DCP)",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "device_count": len(devices),
            "anomaly_count": sum(1 for d in devices if d["anomalies"]),
            "issues": issues,
            "devices": devices,
        }

    status = get_pcap_status()
    if not status["available"]:
        raise RuntimeError("Npcap no está disponible en este equipo. Activa 'Simular' o instala Npcap.")

    pcap_name, local_mac = match_pcap_interface(source_ip)
    if not pcap_name or not local_mac:
        raise RuntimeError("No se encontró ninguna interfaz de red válida para Npcap.")

    probe = build_dcp_identify_all_frame(local_mac)
    frames = await asyncio.to_thread(send_and_capture, pcap_name, [probe], PN_ETHERTYPE, listen_sec, True)

    by_mac: dict[str, dict[str, Any]] = {}
    for raw in frames:
        parsed = parse_dcp_identify_response(raw)
        if parsed and parsed["mac"] not in by_mac:
            parsed["in_project"] = bool(parsed.get("ip")) and parsed["ip"] in existing
            by_mac[parsed["mac"]] = parsed

    devices = list(by_mac.values())
    devices.sort(key=lambda d: (d.get("ip") or "255.255.255.255", d.get("name_of_station") or "", d["mac"]))
    issues = annotate_profinet_anomalies(devices)

    return {
        "simulated": False,
        "interface": pcap_name,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "device_count": len(devices),
        "anomaly_count": sum(1 for d in devices if d["anomalies"]),
        "issues": issues,
        "devices": devices,
    }


async def flash_profinet_led(
    target_mac: str,
    *,
    source_ip: str | None = None,
    simulate: bool = False,
) -> dict[str, Any]:
    norm = normalize_mac(target_mac)
    if simulate:
        return {
            "ok": True,
            "simulated": True,
            "mac": norm,
            "message": f"Señal DCP Flash LED enviada (simulado) a {norm}",
        }

    status = get_pcap_status()
    if not status["available"]:
        raise RuntimeError("Npcap no está disponible en este equipo.")
    pcap_name, local_mac = match_pcap_interface(source_ip)
    if not pcap_name or not local_mac:
        raise RuntimeError("No se encontró interfaz Npcap válida.")

    frame = build_dcp_flash_led_frame(local_mac, norm)
    await asyncio.to_thread(send_and_capture, pcap_name, [frame], PN_ETHERTYPE, 0.35, True)
    return {
        "ok": True,
        "simulated": False,
        "mac": norm,
        "message": f"Señal DCP Flash LED enviada a {norm}",
    }


# ---------------------------------------------------------------------------
# 3. EtherCAT Layer-2 Analyzer
# ---------------------------------------------------------------------------

def build_ecat_datagram(cmd: int, idx: int, addr_lo: int, addr_hi: int, data: bytes, more: bool = False) -> bytes:
    """Build a single EtherCAT datagram (little-endian)."""
    length = len(data) & 0x07FF
    len_field = length | (0x8000 if more else 0x0000)
    hdr = struct.pack("<BBHHHH", cmd & 0xFF, idx & 0xFF, addr_lo & 0xFFFF, addr_hi & 0xFFFF, len_field, 0)
    return hdr + data + b"\x00\x00"  # trailing WKC (2 bytes)


def wrap_ecat_frame(src_mac: str, datagrams: bytes) -> bytes:
    """Wrap one or more EtherCAT datagrams inside an Ethernet frame (0x88A4)."""
    dst = b"\xff\xff\xff\xff\xff\xff"
    src = mac_str_to_bytes(src_mac)
    # EtherCAT frame header: Length (11 bits) | Reserved (1) | Type=0x1 (4 bits)
    ecat_hdr = struct.pack("<H", (len(datagrams) & 0x07FF) | 0x1000)
    frame = dst + src + struct.pack("!H", ECAT_ETHERTYPE) + ecat_hdr + datagrams
    if len(frame) < 60:
        frame += b"\x00" * (60 - len(frame))
    return frame


def parse_ecat_datagram(frame: bytes) -> tuple[int, int, bytes, int] | None:
    """Parse first datagram of an EtherCAT frame -> ``(cmd, idx, payload, wkc)``."""
    if len(frame) < 28:
        return None
    etype = struct.unpack_from("!H", frame, 12)[0]
    if etype != ECAT_ETHERTYPE:
        return None
    ecat_hdr = struct.unpack_from("<H", frame, 14)[0]
    if (ecat_hdr >> 12) != 0x1:
        return None
    dgram_off = 16
    cmd, idx, _adp, _ado, len_field, _irq = struct.unpack_from("<BBHHHH", frame, dgram_off)
    length = len_field & 0x07FF
    data_start = dgram_off + 10
    data_end = data_start + length
    if len(frame) < data_end + 2:
        return None
    wkc = struct.unpack_from("<H", frame, data_end)[0]
    return cmd, idx, frame[data_start:data_end], wkc


def decode_al_status(al_status: int, al_status_code: int = 0) -> dict[str, Any]:
    state_code = al_status & 0x0F
    error_ind = bool(al_status & 0x10)
    state_name = ETHERCAT_AL_STATES.get(state_code, f"UNKNOWN (0x{state_code:X})")
    code_text = ETHERCAT_AL_STATUS_CODES.get(al_status_code, f"Código 0x{al_status_code:04X}")
    return {
        "al_state": state_name,
        "al_state_code": state_code,
        "al_error_flag": error_ind,
        "al_status_code": f"0x{al_status_code:04X}",
        "al_status_text": code_text,
    }


def decode_dl_status(dl_status: int) -> list[dict[str, Any]]:
    """Decode ESC register 0x0110 DL Status for ports 0..3."""
    ports: list[dict[str, Any]] = []
    for p in range(4):
        shift = 4 + p * 2
        link = bool((dl_status >> shift) & 0x01)
        comm = bool((dl_status >> (shift + 1)) & 0x01)
        ports.append({"port": p, "link": link, "comm": comm})
    return ports


def decode_rx_errors(raw8: bytes) -> list[dict[str, int]]:
    """Decode ESC register 0x0300 (8 bytes: 4 ports x [invalid_frame, rx_error])."""
    out: list[dict[str, int]] = []
    for p in range(4):
        if len(raw8) >= p * 2 + 2:
            invalid, rx = raw8[p * 2], raw8[p * 2 + 1]
        else:
            invalid, rx = 0, 0
        out.append({"port": p, "invalid_frames": int(invalid), "rx_errors": int(rx)})
    return out


def _simulated_ethercat_slaves() -> list[dict[str, Any]]:
    return [
        {
            "position": 0,
            "auto_inc_addr": "0x0000",
            "station_addr": "0x03E9",
            "name": "EK1100 EtherCAT Coupler",
            "vendor": "Beckhoff Automation",
            "vendor_id": "0x00000002",
            "product_code": "0x044C2C52",
            "esc_type": "0x05",
            "al_state": "OP",
            "al_error_flag": False,
            "al_status_code": "0x0000",
            "al_status_text": "OK / Sin errores",
            "dl_ports": [
                {"port": 0, "link": True, "comm": True},
                {"port": 1, "link": True, "comm": True},
                {"port": 2, "link": False, "comm": False},
                {"port": 3, "link": False, "comm": False},
            ],
            "rx_errors": [
                {"port": 0, "invalid_frames": 0, "rx_errors": 0},
                {"port": 1, "invalid_frames": 0, "rx_errors": 0},
                {"port": 2, "invalid_frames": 0, "rx_errors": 0},
                {"port": 3, "invalid_frames": 0, "rx_errors": 0},
            ],
            "total_rx_errors": 0,
        },
        {
            "position": 1,
            "auto_inc_addr": "0xFFFF",
            "station_addr": "0x03EA",
            "name": "NX-ECC203 Acoplador E/S",
            "vendor": "Omron Corporation",
            "vendor_id": "0x00000083",
            "product_code": "0x000000A6",
            "esc_type": "0x06",
            "al_state": "OP",
            "al_error_flag": False,
            "al_status_code": "0x0000",
            "al_status_text": "OK / Sin errores",
            "dl_ports": [
                {"port": 0, "link": True, "comm": True},
                {"port": 1, "link": True, "comm": True},
                {"port": 2, "link": False, "comm": False},
                {"port": 3, "link": False, "comm": False},
            ],
            "rx_errors": [
                {"port": 0, "invalid_frames": 0, "rx_errors": 0},
                {"port": 1, "invalid_frames": 0, "rx_errors": 0},
                {"port": 2, "invalid_frames": 0, "rx_errors": 0},
                {"port": 3, "invalid_frames": 0, "rx_errors": 0},
            ],
            "total_rx_errors": 0,
        },
        {
            "position": 2,
            "auto_inc_addr": "0xFFFE",
            "station_addr": "0x03EB",
            "name": "R88D-1SN04H-ECT Servo Eje 1",
            "vendor": "Omron Corporation",
            "vendor_id": "0x00000083",
            "product_code": "0x00000112",
            "esc_type": "0x04",
            "al_state": "OP",
            "al_error_flag": False,
            "al_status_code": "0x0000",
            "al_status_text": "OK / Sin errores",
            "dl_ports": [
                {"port": 0, "link": True, "comm": True},
                {"port": 1, "link": True, "comm": True},
                {"port": 2, "link": False, "comm": False},
                {"port": 3, "link": False, "comm": False},
            ],
            "rx_errors": [
                {"port": 0, "invalid_frames": 0, "rx_errors": 0},
                {"port": 1, "invalid_frames": 0, "rx_errors": 0},
                {"port": 2, "invalid_frames": 0, "rx_errors": 0},
                {"port": 3, "invalid_frames": 0, "rx_errors": 0},
            ],
            "total_rx_errors": 0,
        },
        {
            "position": 3,
            "auto_inc_addr": "0xFFFD",
            "station_addr": "0x03EC",
            "name": "R88D-1SN04H-ECT Servo Eje 2",
            "vendor": "Omron Corporation",
            "vendor_id": "0x00000083",
            "product_code": "0x00000112",
            "esc_type": "0x04",
            "al_state": "SAFE-OP",
            "al_error_flag": True,
            "al_status_code": "0x001B",
            "al_status_text": ETHERCAT_AL_STATUS_CODES[0x001B],
            "dl_ports": [
                {"port": 0, "link": True, "comm": True},
                {"port": 1, "link": True, "comm": True},
                {"port": 2, "link": False, "comm": False},
                {"port": 3, "link": False, "comm": False},
            ],
            "rx_errors": [
                {"port": 0, "invalid_frames": 0, "rx_errors": 0},
                {"port": 1, "invalid_frames": 3, "rx_errors": 14},
                {"port": 2, "invalid_frames": 0, "rx_errors": 0},
                {"port": 3, "invalid_frames": 0, "rx_errors": 0},
            ],
            "total_rx_errors": 17,
        },
        {
            "position": 4,
            "auto_inc_addr": "0xFFFC",
            "station_addr": "0x03ED",
            "name": "AL1330 IO-Link Master ECAT",
            "vendor": "IFM Electronic",
            "vendor_id": "0x00000044",
            "product_code": "0x00000532",
            "esc_type": "0x05",
            "al_state": "OP",
            "al_error_flag": False,
            "al_status_code": "0x0000",
            "al_status_text": "OK / Sin errores",
            "dl_ports": [
                {"port": 0, "link": True, "comm": True},
                {"port": 1, "link": True, "comm": True},
                {"port": 2, "link": False, "comm": False},
                {"port": 3, "link": False, "comm": False},
            ],
            "rx_errors": [
                {"port": 0, "invalid_frames": 0, "rx_errors": 0},
                {"port": 1, "invalid_frames": 0, "rx_errors": 0},
                {"port": 2, "invalid_frames": 0, "rx_errors": 0},
                {"port": 3, "invalid_frames": 0, "rx_errors": 0},
            ],
            "total_rx_errors": 0,
        },
        {
            "position": 5,
            "auto_inc_addr": "0xFFFB",
            "station_addr": "0x03EE",
            "name": "i550 motec ECAT",
            "vendor": "Lenze",
            "vendor_id": "0x0000003B",
            "product_code": "0x00000226",
            "esc_type": "0x05",
            "al_state": "OP",
            "al_error_flag": False,
            "al_status_code": "0x0000",
            "al_status_text": "OK / Sin errores",
            "dl_ports": [
                {"port": 0, "link": True, "comm": True},
                {"port": 1, "link": False, "comm": False},
                {"port": 2, "link": False, "comm": False},
                {"port": 3, "link": False, "comm": False},
            ],
            "rx_errors": [
                {"port": 0, "invalid_frames": 0, "rx_errors": 0},
                {"port": 1, "invalid_frames": 0, "rx_errors": 0},
                {"port": 2, "invalid_frames": 0, "rx_errors": 0},
                {"port": 3, "invalid_frames": 0, "rx_errors": 0},
            ],
            "total_rx_errors": 0,
        },
    ]


def _ecat_aprd_read(pcap_name: str, local_mac: str, auto_inc: int, reg: int, length: int, idx: int) -> bytes | None:
    dgram = build_ecat_datagram(0x01, idx, auto_inc & 0xFFFF, reg & 0xFFFF, b"\x00" * length)
    frame = wrap_ecat_frame(local_mac, dgram)
    replies = send_and_capture(pcap_name, [frame], ECAT_ETHERTYPE, listen_sec=0.18, promiscuous=True)
    for raw in replies:
        parsed = parse_ecat_datagram(raw)
        if parsed and parsed[0] == 0x01 and parsed[1] == (idx & 0xFF) and parsed[3] > 0:
            return parsed[2]
    return None


def _scan_ethercat_sync(pcap_name: str, local_mac: str) -> list[dict[str, Any]]:
    # 1. Broadcast Read (BRD, cmd 0x07) register 0x0000 to count slaves via WKC
    brd = build_ecat_datagram(0x07, 0x01, 0x0000, 0x0000, b"\x00\x00")
    replies = send_and_capture(pcap_name, [wrap_ecat_frame(local_mac, brd)], ECAT_ETHERTYPE, listen_sec=0.35, promiscuous=True)
    slave_count = 0
    for raw in replies:
        parsed = parse_ecat_datagram(raw)
        if parsed and parsed[0] == 0x07 and parsed[3] > 0:
            slave_count = min(parsed[3], 64)
            break
    if slave_count == 0:
        return []

    slaves: list[dict[str, Any]] = []
    for pos in range(slave_count):
        adp = (0 - pos) & 0xFFFF
        esc_raw = _ecat_aprd_read(pcap_name, local_mac, adp, 0x0000, 2, 0x10 + pos)
        st_raw = _ecat_aprd_read(pcap_name, local_mac, adp, 0x0010, 2, 0x20 + pos)
        dl_raw = _ecat_aprd_read(pcap_name, local_mac, adp, 0x0110, 2, 0x30 + pos)
        al_raw = _ecat_aprd_read(pcap_name, local_mac, adp, 0x0130, 2, 0x40 + pos)
        code_raw = _ecat_aprd_read(pcap_name, local_mac, adp, 0x0134, 2, 0x50 + pos)
        err_raw = _ecat_aprd_read(pcap_name, local_mac, adp, 0x0300, 8, 0x60 + pos)

        esc_type = f"0x{esc_raw[0]:02X}" if esc_raw else ""
        station_addr = struct.unpack_from("<H", st_raw, 0)[0] if st_raw and len(st_raw) >= 2 else 0
        dl_val = struct.unpack_from("<H", dl_raw, 0)[0] if dl_raw and len(dl_raw) >= 2 else 0
        al_val = struct.unpack_from("<H", al_raw, 0)[0] if al_raw and len(al_raw) >= 2 else 0
        al_code = struct.unpack_from("<H", code_raw, 0)[0] if code_raw and len(code_raw) >= 2 else 0
        decoded_al = decode_al_status(al_val, al_code)
        rx_errs = decode_rx_errors(err_raw or b"\x00" * 8)
        total_rx = sum(e["invalid_frames"] + e["rx_errors"] for e in rx_errs)

        slaves.append(
            {
                "position": pos,
                "auto_inc_addr": f"0x{adp:04X}",
                "station_addr": f"0x{station_addr:04X}",
                "name": f"Esclavo EtherCAT #{pos}",
                "vendor": "Detectado en bus",
                "vendor_id": "",
                "product_code": "",
                "esc_type": esc_type,
                **decoded_al,
                "dl_ports": decode_dl_status(dl_val),
                "rx_errors": rx_errs,
                "total_rx_errors": total_rx,
            }
        )
    return slaves


async def scan_ethercat_bus(
    *,
    source_ip: str | None = None,
    simulate: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()

    if simulate:
        slaves = _simulated_ethercat_slaves()
        error_slaves = sum(1 for s in slaves if s["al_error_flag"] or s["al_state"] != "OP" or s["total_rx_errors"] > 0)
        return {
            "simulated": True,
            "interface": "Simulador interno (EtherCAT 0x88A4)",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "slave_count": len(slaves),
            "op_count": sum(1 for s in slaves if s["al_state"] == "OP"),
            "error_count": error_slaves,
            "total_rx_errors": sum(s["total_rx_errors"] for s in slaves),
            "slaves": slaves,
        }

    status = get_pcap_status()
    if not status["available"]:
        raise RuntimeError("Npcap no está disponible en este equipo. Activa 'Simular' o instala Npcap.")

    pcap_name, local_mac = match_pcap_interface(source_ip)
    if not pcap_name or not local_mac:
        raise RuntimeError("No se encontró ninguna interfaz de red válida para Npcap.")

    slaves = await asyncio.to_thread(_scan_ethercat_sync, pcap_name, local_mac)
    error_slaves = sum(1 for s in slaves if s["al_error_flag"] or s["al_state"] != "OP" or s["total_rx_errors"] > 0)
    return {
        "simulated": False,
        "interface": pcap_name,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "slave_count": len(slaves),
        "op_count": sum(1 for s in slaves if s["al_state"] == "OP"),
        "error_count": error_slaves,
        "total_rx_errors": sum(s["total_rx_errors"] for s in slaves),
        "slaves": slaves,
    }
