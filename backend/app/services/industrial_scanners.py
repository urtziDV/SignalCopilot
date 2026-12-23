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
_PN_NAME_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)

PN_MULTICAST_MAC = b"\x01\x0e\xcf\x00\x00\x00"
PN_ETHERTYPE = 0x8892
ECAT_ETHERTYPE = 0x88A4


def _issue(
    severity: str,
    code: str,
    title: str,
    detail: str,
    recommendation: str,
    affected: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "severity": severity,
        "code": code,
        "title": title,
        "detail": detail,
        "recommendation": recommendation,
        "affected": list(affected or []),
    }


def _sort_diagnostics(diagnostics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    return sorted(diagnostics, key=lambda d: (order.get(d["severity"], 9), d["code"], d["title"]))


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
        (30, "00:02:A2:51:12:30", 42.5, [80], "iolink_master", 80, "Master IO-Link IFM AL1300"),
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
                "anomalies": [],
            }
        )
    return hosts


def annotate_ip_scan_issues(
    hosts: list[dict[str, Any]],
    *,
    scanned_ips: set[str] | None = None,
    project_devices: list[dict[str, str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Detect common IPv4 / industrial LAN faults on IP scan results."""
    diagnostics: list[dict[str, Any]] = []
    proj_devs = project_devices or []
    proj_by_ip: dict[str, dict[str, str]] = {}
    for d in proj_devs:
        ip = (d.get("ip") or "").strip()
        if ip:
            proj_by_ip.setdefault(ip, d)

    mac_to_ips: dict[str, list[str]] = {}
    ip_counts: dict[str, int] = {}
    for h in hosts:
        h["anomalies"] = []
        ip = (h.get("ip") or "").strip()
        mac = normalize_mac(h.get("mac") or "")
        if ip:
            ip_counts[ip] = ip_counts.get(ip, 0) + 1
        if mac and len(mac) == 17 and mac != "00:00:00:00:00:00":
            mac_to_ips.setdefault(mac, [])
            if ip not in mac_to_ips[mac]:
                mac_to_ips[mac].append(ip)

    # 1. Duplicate MAC (proxy/NAT or misconfigured secondary IP / clone)
    for mac, ips in sorted(mac_to_ips.items()):
        if len(ips) > 1:
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "DUP_MAC",
                    f"MAC duplicada en múltiples IPs ({mac})",
                    f"La dirección MAC {mac} responde con varias IPs: {', '.join(ips)}.",
                    "Comprueba si hay dos equipos clonados, una interfaz con IP secundaria o un conversor/proxy ARP mal configurado.",
                    ips,
                )
            )
            for h in hosts:
                if normalize_mac(h.get("mac") or "") == mac:
                    h["anomalies"].append("MAC DUPLICADA")

    # 2. Duplicate IP entries
    for ip, cnt in sorted(ip_counts.items()):
        if cnt > 1:
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "DUP_IP",
                    f"IP duplicada detectada ({ip})",
                    f"Se recibieron {cnt} respuestas para la misma IP {ip}.",
                    "Desconecta el cable de red para aislar los dos equipos y asigna una dirección IP única a cada uno.",
                    [ip],
                )
            )
            for h in hosts:
                if h.get("ip") == ip:
                    h["anomalies"].append("IP DUPLICADA")

    # 3. Per-host latency, ARP-only, and PLC closed ports
    high_lat_crit: list[str] = []
    high_lat_warn: list[str] = []
    arp_only: list[str] = []
    plc_ports_closed: list[str] = []

    for h in hosts:
        ip = h.get("ip") or ""
        lat = h.get("latency_ms")
        open_ports = set(h.get("open_ports") or [])
        if lat is not None:
            if lat > 80.0:
                h["anomalies"].append(f"LATENCIA CRÍTICA ({lat} ms)")
                high_lat_crit.append(f"{ip} ({lat} ms)")
            elif lat > 25.0:
                h["anomalies"].append(f"LATENCIA ALTA ({lat} ms)")
                high_lat_warn.append(f"{ip} ({lat} ms)")
        elif not open_ports:
            h["anomalies"].append("SOLO ARP / ICMP BLOQUEADO")
            arp_only.append(ip)

        proj_dev = proj_by_ip.get(ip)
        is_plc = h.get("category") == "plc" or (proj_dev and proj_dev.get("category") == "plc")
        if is_plc and not (open_ports & {102, 4840, 44818}):
            h["anomalies"].append("PUERTOS PLC CERRADOS")
            plc_ports_closed.append(ip)

    if high_lat_crit:
        diagnostics.append(
            _issue(
                "CRITICAL",
                "HIGH_LATENCY_CRIT",
                f"Latencia crítica (>80 ms) en {len(high_lat_crit)} equipo(s)",
                f"Equipos afectados: {', '.join(high_lat_crit)}.",
                "Revisa cables RJ45, interferencias EMC, bucles Ethernet, modo dúplex o saturación del switch.",
                high_lat_crit,
            )
        )
    if high_lat_warn:
        diagnostics.append(
            _issue(
                "WARNING",
                "HIGH_LATENCY_WARN",
                f"Latencia elevada (>25 ms) en {len(high_lat_warn)} equipo(s)",
                f"Equipos afectados: {', '.join(high_lat_warn)}.",
                "Inspecciona el puerto del switch, la calidad del cableado o si el equipo responde por Wi-Fi/radioenlace.",
                high_lat_warn,
            )
        )
    if arp_only:
        diagnostics.append(
            _issue(
                "WARNING",
                "ICMP_BLOCKED_ARP_ONLY",
                f"{len(arp_only)} equipo(s) solo visibles por ARP (sin ICMP ni puertos TCP)",
                f"Responden a nivel ARP pero tienen ping y puertos industriales cerrados: {', '.join(arp_only[:8])}.",
                "Puede haber un firewall activo en el equipo o un registro antiguo en la caché ARP.",
                arp_only[:12],
            )
        )
    if plc_ports_closed:
        diagnostics.append(
            _issue(
                "WARNING",
                "PLC_PORTS_CLOSED",
                f"PLC detectado sin puertos de comunicación abiertos ({len(plc_ports_closed)})",
                f"Equipos PLC accesibles por red pero con puertos 102/4840/44818 cerrados: {', '.join(plc_ports_closed)}.",
                "Activa PUT/GET (Siemens S7), el servidor OPC UA (:4840) o EtherNet/IP (:44818) en el proyecto del PLC.",
                plc_ports_closed,
            )
        )

    # 4. Missing project devices inside the scanned subnet
    alive_ips = {(h.get("ip") or "").strip() for h in hosts}
    missing_project_devices: list[dict[str, str]] = []
    if scanned_ips and proj_devs:
        seen_miss: set[str] = set()
        for d in proj_devs:
            ip = (d.get("ip") or "").strip()
            if ip and ip in scanned_ips and ip not in alive_ips and ip not in seen_miss:
                seen_miss.add(ip)
                missing_project_devices.append(
                    {
                        "ip": ip,
                        "tag": d.get("tag") or ip,
                        "name": d.get("name") or d.get("tag") or ip,
                        "category": d.get("category") or "other",
                    }
                )
        if missing_project_devices:
            labels = [f"{m['tag']} ({m['ip']})" for m in missing_project_devices[:10]]
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "MISSING_PROJECT_DEVICES",
                    f"{len(missing_project_devices)} equipo(s) del proyecto no responden en la subred",
                    f"No contestaron al escaneo: {', '.join(labels)}" + ("…" if len(missing_project_devices) > 10 else "."),
                    "Verifica alimentación 24 VDC, cable Ethernet, VLAN/subred o si el equipo tiene todavía la IP de fábrica.",
                    labels,
                )
            )

    # 5. Undocumented active hosts
    unknown_hosts = [h["ip"] for h in hosts if not h.get("in_project")]
    if unknown_hosts and proj_devs:
        diagnostics.append(
            _issue(
                "INFO",
                "UNDOCUMENTED_HOSTS",
                f"{len(unknown_hosts)} equipo(s) activos no registrados en el proyecto",
                "Se encontraron equipos respondiendo que no figuran en Red / Dispositivos.",
                "Revisa si corresponden a portátiles de servicio o equipos nuevos y añádelos con '+ Añadir' si deben monitorizarse.",
                unknown_hosts[:12],
            )
        )

    return _sort_diagnostics(diagnostics), missing_project_devices


async def scan_ip_subnet(
    target: str,
    *,
    source_ip: str | None = None,
    timeout_ms: int = 800,
    simulate: bool = False,
    existing_ips: set[str] | None = None,
    project_devices: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    existing = existing_ips or set()
    t0 = time.perf_counter()

    if simulate:
        hosts = _simulated_ip_scan(target, existing)
        try:
            sim_ip_set = set(parse_ip_range(target))
        except ValueError:
            sim_ip_set = set()
        diagnostics, missing_devs = annotate_ip_scan_issues(
            hosts,
            scanned_ips=sim_ip_set,
            project_devices=project_devices,
        )
        return {
            "target": target,
            "simulated": True,
            "source_ip": source_ip or "",
            "scanned_count": len(hosts) if "/" not in target else min(254, len(sim_ip_set)),
            "alive_count": len(hosts),
            "anomaly_count": sum(1 for h in hosts if h.get("anomalies")),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "diagnostics": diagnostics,
            "missing_project_devices": missing_devs,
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
            "anomalies": [],
        }

    hosts = list(await asyncio.gather(*(_probe_host(ip, ms) for ip, ms in alive_map.items())))
    hosts.sort(key=lambda h: ipaddress.IPv4Address(h["ip"]))
    diagnostics, missing_devs = annotate_ip_scan_issues(
        hosts,
        scanned_ips=target_set,
        project_devices=project_devices,
    )

    return {
        "target": target,
        "simulated": False,
        "source_ip": source_ip or "",
        "scanned_count": len(ip_list),
        "alive_count": len(hosts),
        "anomaly_count": sum(1 for h in hosts if h.get("anomalies")),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "diagnostics": diagnostics,
        "missing_project_devices": missing_devs,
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


def is_valid_profinet_name(name: str) -> bool:
    """Validate PROFINET NameOfStation according to IEC 61158 / RFC 1123."""
    if not name or len(name) > 240:
        return False
    return bool(_PN_NAME_RE.match(name))


def annotate_profinet_diagnostics(devices: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    """Detect duplicate IP/Name, missing IP/Name, invalid IEC 61158 name, subnet mismatch and controller anomalies."""
    ip_counts: dict[str, int] = {}
    name_counts: dict[str, int] = {}
    subnet_counts: dict[tuple[str, str], int] = {}
    controllers: list[dict[str, Any]] = []

    for d in devices:
        d["anomalies"] = []
        ip = (d.get("ip") or "").strip()
        mask = (d.get("netmask") or "").strip()
        name = (d.get("name_of_station") or "").strip()
        role = (d.get("role") or "").lower()
        if "io-controller" in role:
            controllers.append(d)
        if ip and ip != "0.0.0.0":
            ip_counts[ip] = ip_counts.get(ip, 0) + 1
            if mask and mask != "0.0.0.0":
                try:
                    net = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False)
                    sk = (str(net.network_address), mask)
                    subnet_counts[sk] = subnet_counts.get(sk, 0) + 1
                except ValueError:
                    pass
        if name:
            key = name.lower()
            name_counts[key] = name_counts.get(key, 0) + 1

    # Reference subnet: IO-Controller's subnet if valid, else most frequent subnet
    ref_subnet: tuple[str, str] | None = None
    for ctrl in controllers:
        cip = (ctrl.get("ip") or "").strip()
        cmask = (ctrl.get("netmask") or "").strip()
        if cip and cip != "0.0.0.0" and cmask and cmask != "0.0.0.0":
            try:
                cnet = ipaddress.IPv4Network(f"{cip}/{cmask}", strict=False)
                ref_subnet = (str(cnet.network_address), cmask)
                break
            except ValueError:
                pass
    if ref_subnet is None and subnet_counts:
        ref_subnet = max(subnet_counts.items(), key=lambda kv: kv[1])[0]

    global_issues: list[str] = []
    diagnostics: list[dict[str, Any]] = []
    invalid_names: list[str] = []
    subnet_mismatches: list[str] = []

    for d in devices:
        ip = (d.get("ip") or "").strip()
        mask = (d.get("netmask") or "").strip()
        name = (d.get("name_of_station") or "").strip()
        mac = d.get("mac") or ""

        if not ip or ip == "0.0.0.0":
            d["anomalies"].append("SIN IP (0.0.0.0)")
        elif ip_counts.get(ip, 0) > 1:
            d["anomalies"].append(f"IP DUPLICADA ({ip})")

        if not name:
            d["anomalies"].append("SIN NameOfStation")
        else:
            if name_counts.get(name.lower(), 0) > 1:
                d["anomalies"].append(f"NOMBRE DUPLICADO ({name})")
            if not is_valid_profinet_name(name):
                d["anomalies"].append("NOMBRE INVÁLIDO")
                invalid_names.append(f"{name} ({mac})")

        if ref_subnet and ip and ip != "0.0.0.0" and mask and mask != "0.0.0.0":
            try:
                dnet = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False)
                sk = (str(dnet.network_address), mask)
                if sk != ref_subnet:
                    d["anomalies"].append(f"SUBRED/MÁSCARA ({mask})")
                    subnet_mismatches.append(f"{name or mac} ({ip} / {mask})")
            except ValueError:
                d["anomalies"].append("MÁSCARA INVÁLIDA")
                subnet_mismatches.append(f"{name or mac} ({ip} / {mask})")

    for ip, cnt in sorted(ip_counts.items()):
        if cnt > 1:
            affected = [f"{d.get('name_of_station') or d.get('mac')} ({d.get('mac')})" for d in devices if (d.get("ip") or "").strip() == ip]
            global_issues.append(f"IP duplicada detectada: {ip} ({cnt} equipos)")
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "PN_DUP_IP",
                    f"IP duplicada en PROFINET: {ip} ({cnt} equipos)",
                    f"Varios equipos comparten la dirección {ip}: {', '.join(affected)}.",
                    "Reasigna una IP única en TIA Portal / PRONETA para evitar pérdidas cíclicas y fallos BF.",
                    affected,
                )
            )
    for nm, cnt in sorted(name_counts.items()):
        if cnt > 1:
            affected = [f"{d.get('mac')} ({d.get('ip')})" for d in devices if (d.get("name_of_station") or "").strip().lower() == nm]
            global_issues.append(f"NameOfStation duplicado: {nm} ({cnt} equipos)")
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "PN_DUP_NAME",
                    f"NameOfStation duplicado: '{nm}' ({cnt} equipos)",
                    f"Dos o más dispositivos PROFINET usan el mismo nombre de estación: {', '.join(affected)}.",
                    "Usa 'Parpadear LED' para identificar cada equipo físico y asigna un NameOfStation único.",
                    affected,
                )
            )

    missing_ip_list = [f"{d.get('name_of_station') or d.get('mac')} ({d.get('mac')})" for d in devices if not d.get("ip") or d.get("ip") == "0.0.0.0"]
    if missing_ip_list:
        global_issues.append(f"{len(missing_ip_list)} equipo(s) sin dirección IP asignada")
        diagnostics.append(
            _issue(
                "WARNING",
                "PN_NO_IP",
                f"{len(missing_ip_list)} equipo(s) sin IP asignada (0.0.0.0)",
                "Dispositivos detectados por Layer-2 todavía en estado de fábrica o sin parametrizar.",
                "Comprueba que el IO-Controller les asigne IP por NameOfStation o configúralos en TIA Portal.",
                missing_ip_list,
            )
        )

    missing_name_list = [f"{d.get('device_type') or 'Equipo'} ({d.get('mac')})" for d in devices if not (d.get("name_of_station") or "").strip()]
    if missing_name_list:
        global_issues.append(f"{len(missing_name_list)} equipo(s) sin NameOfStation")
        diagnostics.append(
            _issue(
                "CRITICAL",
                "PN_NO_NAME",
                f"{len(missing_name_list)} equipo(s) sin NameOfStation",
                "Un equipo sin nombre PROFINET no puede ser direccionado ni puesto en intercambio cíclico por el PLC.",
                "Pulsa 'Parpadear LED' para localizarlo físicamente y asígnale su NameOfStation desde TIA Portal / PRONETA.",
                missing_name_list,
            )
        )

    if invalid_names:
        global_issues.append(f"{len(invalid_names)} NameOfStation inválido(s) según IEC 61158")
        diagnostics.append(
            _issue(
                "WARNING",
                "PN_INVALID_NAME",
                f"{len(invalid_names)} NameOfStation inválido(s) (mayúsculas, '_' o caracteres no permitidos)",
                f"Equipos con nombre no válido DNS/PROFINET: {', '.join(invalid_names)}.",
                "Usa únicamente minúsculas (a-z), números (0-9), guiones (-) y puntos (.) sin guión al inicio o final.",
                invalid_names,
            )
        )

    if subnet_mismatches and ref_subnet:
        global_issues.append(f"{len(subnet_mismatches)} equipo(s) con subred o máscara distinta a {ref_subnet[0]} / {ref_subnet[1]}")
        diagnostics.append(
            _issue(
                "CRITICAL",
                "PN_SUBNET_MISMATCH",
                f"Subred o máscara incoherente ({len(subnet_mismatches)} equipo(s))",
                f"No coinciden con la red de referencia ({ref_subnet[0]} / {ref_subnet[1]}): {', '.join(subnet_mismatches)}.",
                "Unifica la máscara de subred (ej. 255.255.255.0) y la red IP con el IO-Controller.",
                subnet_mismatches,
            )
        )

    if len(devices) > 0 and len(controllers) == 0:
        global_issues.append("No se detectó ningún IO-Controller (PLC) en la red PROFINET")
        diagnostics.append(
            _issue(
                "WARNING",
                "PN_NO_CONTROLLER",
                "No se detectó ningún IO-Controller (PLC)",
                "Hay dispositivos PROFINET visibles pero ningún PLC se identificó con rol IO-Controller.",
                "Comprueba que el PLC esté encendido, conectado al mismo switch y con PROFINET habilitado.",
            )
        )
    elif len(controllers) > 1:
        cnames = [f"{c.get('name_of_station') or c.get('mac')} ({c.get('ip')})" for c in controllers]
        global_issues.append(f"Múltiples IO-Controllers detectados ({len(controllers)})")
        diagnostics.append(
            _issue(
                "WARNING",
                "PN_MULTI_CONTROLLER",
                f"Múltiples IO-Controllers detectados ({len(controllers)})",
                f"Varias CPUs responden en la misma VLAN: {', '.join(cnames)}.",
                "Asegúrate de que no haya conflictos de asignación de dispositivos o cruces de redes entre máquinas.",
                cnames,
            )
        )

    return global_issues, _sort_diagnostics(diagnostics)


def annotate_profinet_anomalies(devices: list[dict[str, Any]]) -> list[str]:
    """Backward-compatible wrapper returning flat Spanish issue strings."""
    issues, _ = annotate_profinet_diagnostics(devices)
    return issues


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
            "netmask": "255.255.0.0",  # Intentional netmask mismatch in simulation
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
        issues, diagnostics = annotate_profinet_diagnostics(devices)
        for d in devices:
            d["in_project"] = bool(d.get("ip")) and d["ip"] in existing
        return {
            "simulated": True,
            "interface": "Simulador interno (PRONETA DCP)",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "device_count": len(devices),
            "anomaly_count": sum(1 for d in devices if d["anomalies"]),
            "issues": issues,
            "diagnostics": diagnostics,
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
    issues, diagnostics = annotate_profinet_diagnostics(devices)

    return {
        "simulated": False,
        "interface": pcap_name,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "device_count": len(devices),
        "anomaly_count": sum(1 for d in devices if d["anomalies"]),
        "issues": issues,
        "diagnostics": diagnostics,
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


def build_dcp_set_ip_frame(
    src_mac: str,
    target_mac: str,
    ip: str,
    netmask: str = "255.255.255.0",
    gateway: str = "0.0.0.0",
    permanent: bool = True,
    xid: int = 0x20000010,
) -> bytes:
    """Build PROFINET DCP Set IP Parameter Ethernet frame (Option 0x01, Suboption 0x02)."""
    ip_b = ipaddress.IPv4Address((ip or "").strip()).packed
    mask_b = ipaddress.IPv4Address((netmask or "").strip()).packed
    gw_b = ipaddress.IPv4Address((gateway or "0.0.0.0").strip()).packed

    dst = mac_str_to_bytes(target_mac)
    src = mac_str_to_bytes(src_mac)
    eth_hdr = dst + src + struct.pack("!H", PN_ETHERTYPE)

    qualifier = 0x0001 if permanent else 0x0000
    block_data = struct.pack("!H", qualifier) + ip_b + mask_b + gw_b
    block = struct.pack("!BBH", 0x01, 0x02, len(block_data)) + block_data
    dcp_hdr = struct.pack("!HBBIHH", 0xFEFD, 0x04, 0x00, xid & 0xFFFFFFFF, 0, len(block))
    frame = eth_hdr + dcp_hdr + block
    if len(frame) < 60:
        frame += b"\x00" * (60 - len(frame))
    return frame


def build_dcp_set_name_frame(
    src_mac: str,
    target_mac: str,
    name_of_station: str,
    permanent: bool = True,
    xid: int = 0x20000020,
) -> bytes:
    """Build PROFINET DCP Set NameOfStation Ethernet frame (Option 0x02, Suboption 0x02)."""
    clean_name = (name_of_station or "").strip()
    if not is_valid_profinet_name(clean_name):
        raise ValueError(
            f"NameOfStation inválido según IEC 61158: {clean_name!r} (usa solo minúsculas, dígitos, '-' y '.')."
        )
    dst = mac_str_to_bytes(target_mac)
    src = mac_str_to_bytes(src_mac)
    eth_hdr = dst + src + struct.pack("!H", PN_ETHERTYPE)

    qualifier = 0x0001 if permanent else 0x0000
    name_b = clean_name.encode("ascii")
    block_data = struct.pack("!H", qualifier) + name_b
    pad = b"\x00" if len(block_data) % 2 else b""
    block = struct.pack("!BBH", 0x02, 0x02, len(block_data)) + block_data + pad
    dcp_hdr = struct.pack("!HBBIHH", 0xFEFD, 0x04, 0x00, xid & 0xFFFFFFFF, 0, len(block))
    frame = eth_hdr + dcp_hdr + block
    if len(frame) < 60:
        frame += b"\x00" * (60 - len(frame))
    return frame


async def set_profinet_ip(
    target_mac: str,
    ip: str,
    netmask: str = "255.255.255.0",
    gateway: str = "0.0.0.0",
    *,
    permanent: bool = True,
    source_ip: str | None = None,
    simulate: bool = False,
) -> dict[str, Any]:
    norm = normalize_mac(target_mac)
    clean_ip = str(ipaddress.IPv4Address((ip or "").strip()))
    clean_mask = str(ipaddress.IPv4Address((netmask or "").strip()))
    clean_gw = str(ipaddress.IPv4Address((gateway or "0.0.0.0").strip()))
    if simulate:
        return {
            "ok": True,
            "simulated": True,
            "mac": norm,
            "ip": clean_ip,
            "netmask": clean_mask,
            "gateway": clean_gw,
            "message": f"IP {clean_ip}/{clean_mask} asignada por DCP (simulado) a {norm}",
        }
    status = get_pcap_status()
    if not status["available"]:
        raise RuntimeError("Npcap no está disponible en este equipo.")
    pcap_name, local_mac = match_pcap_interface(source_ip)
    if not pcap_name or not local_mac:
        raise RuntimeError("No se encontró interfaz Npcap válida.")
    frame = build_dcp_set_ip_frame(local_mac, norm, clean_ip, clean_mask, clean_gw, permanent=permanent)
    await asyncio.to_thread(send_and_capture, pcap_name, [frame], PN_ETHERTYPE, 0.5, True)
    return {
        "ok": True,
        "simulated": False,
        "mac": norm,
        "ip": clean_ip,
        "netmask": clean_mask,
        "gateway": clean_gw,
        "message": f"Trama DCP Set IP ({clean_ip}/{clean_mask}) enviada a {norm}",
    }


async def set_profinet_name(
    target_mac: str,
    name_of_station: str,
    *,
    permanent: bool = True,
    source_ip: str | None = None,
    simulate: bool = False,
) -> dict[str, Any]:
    norm = normalize_mac(target_mac)
    clean_name = (name_of_station or "").strip()
    if not is_valid_profinet_name(clean_name):
        raise ValueError(
            f"NameOfStation inválido según IEC 61158: {clean_name!r} (usa solo minúsculas, dígitos, '-' y '.')."
        )
    if simulate:
        return {
            "ok": True,
            "simulated": True,
            "mac": norm,
            "name_of_station": clean_name,
            "message": f"NameOfStation '{clean_name}' asignado por DCP (simulado) a {norm}",
        }
    status = get_pcap_status()
    if not status["available"]:
        raise RuntimeError("Npcap no está disponible en este equipo.")
    pcap_name, local_mac = match_pcap_interface(source_ip)
    if not pcap_name or not local_mac:
        raise RuntimeError("No se encontró interfaz Npcap válida.")
    frame = build_dcp_set_name_frame(local_mac, norm, clean_name, permanent=permanent)
    await asyncio.to_thread(send_and_capture, pcap_name, [frame], PN_ETHERTYPE, 0.5, True)
    return {
        "ok": True,
        "simulated": False,
        "mac": norm,
        "name_of_station": clean_name,
        "message": f"Trama DCP Set NameOfStation ('{clean_name}') enviada a {norm}",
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


def annotate_ethercat_issues(slaves: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect EtherCAT bus faults: non-OP slaves, AL error flags, RX/CRC errors, link loss and duplicate station addresses."""
    diagnostics: list[dict[str, Any]] = []
    if not slaves:
        diagnostics.append(
            _issue(
                "WARNING",
                "ECAT_NO_SLAVES",
                "No se detectaron esclavos EtherCAT en el bus",
                "La trama BRD (0x88A4) no recibió incremento de Working Counter (WKC=0).",
                "Verifica que el cable esté conectado al puerto IN (P0) del primer esclavo, alimentación 24 VDC y que no haya un master bloqueando el bus.",
            )
        )
        return diagnostics

    addr_counts: dict[str, int] = {}
    for s in slaves:
        s["anomalies"] = []
        st_addr = (s.get("station_addr") or "").upper()
        if st_addr and st_addr != "0X0000":
            addr_counts[st_addr] = addr_counts.get(st_addr, 0) + 1

    # Duplicate station addresses
    for addr, cnt in sorted(addr_counts.items()):
        if cnt > 1:
            affected = [f"#{s['position']} {s['name']}" for s in slaves if (s.get("station_addr") or "").upper() == addr]
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "ECAT_DUP_STATION_ADDR",
                    f"Dirección de estación EtherCAT duplicada: {addr} ({cnt} esclavos)",
                    f"Varios esclavos comparten la dirección configurada {addr}: {', '.join(affected)}.",
                    "Reescanea y reasigna direcciones de estación desde Sysmac Studio / TwinCAT.",
                    affected,
                )
            )
            for s in slaves:
                if (s.get("station_addr") or "").upper() == addr:
                    s["anomalies"].append(f"DIR DUPLICADA ({addr})")

    for s in slaves:
        label = f"#{s['position']} {s['name']}"
        st_addr = (s.get("station_addr") or "").upper()
        if st_addr == "0X0000":
            s["anomalies"].append("SIN DIR. ESTACIÓN (0x0000)")
            diagnostics.append(
                _issue(
                    "WARNING",
                    "ECAT_NO_STATION_ADDR",
                    f"Esclavo sin dirección de estación configurada: {label}",
                    "El registro 0x0010 está en 0x0000 (no inicializado por el maestro).",
                    "Ejecuta el arranque del bus desde el maestro EtherCAT o revisa la configuración PDO/ESI.",
                    [label],
                )
            )

        al_state = s.get("al_state") or ""
        al_code = s.get("al_status_code") or "0x0000"
        al_text = s.get("al_status_text") or ""
        if al_state != "OP" or s.get("al_error_flag"):
            s["anomalies"].append(f"{al_state} ({al_code})" if al_code != "0x0000" else al_state)
            rec = "Revisa la configuración ESI/PDO y los diagnósticos del maestro EtherCAT."
            if al_code.upper() == "0X001B":
                rec = "Watchdog de SyncManager expirado: revisa tiempo de ciclo, pérdida de tramas por cableado/EMC o carga del maestro."
            elif al_code.upper() in ("0X0017", "0X001C", "0X001D", "0X001E"):
                rec = "Configuración SyncManager inválida: verifica el mapeo PDO/revisión del archivo ESI en el maestro."
            elif al_code.upper() in ("0X0027", "0X0029", "0X002A", "0X002B"):
                rec = "Problema de reloj distribuido (DC): revisa jitter, tiempo de ciclo y conectividad sin pérdidas en el tramo previo."
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "ECAT_AL_FAULT",
                    f"Esclavo {label} en estado {al_state}" + (" [ERROR AL]" if s.get("al_error_flag") else ""),
                    f"Código AL {al_code}: {al_text}.",
                    rec,
                    [label],
                )
            )

        rx_total = int(s.get("total_rx_errors") or 0)
        if rx_total > 0:
            bad_ports = [
                f"P{e['port']} ({e['invalid_frames']} inv / {e['rx_errors']} crc)"
                for e in (s.get("rx_errors") or [])
                if e.get("invalid_frames", 0) > 0 or e.get("rx_errors", 0) > 0
            ]
            sev = "CRITICAL" if rx_total >= 10 else "WARNING"
            s["anomalies"].append(f"{rx_total} ERR RX/CRC")
            diagnostics.append(
                _issue(
                    sev,
                    "ECAT_RX_CRC_ERRORS",
                    f"Errores RX/CRC en {label}: {rx_total} acumulado(s)",
                    f"Puertos afectados: {', '.join(bad_ports)}.",
                    "Inspecciona el latiguillo Ethernet Cat5e/Cat6, apantallamiento EMC y conectores RJ45 en ese puerto (y en el esclavo adyacente).",
                    bad_ports,
                )
            )

        dl_ports = s.get("dl_ports") or []
        p0 = next((p for p in dl_ports if p.get("port") == 0), None)
        if p0 and not p0.get("link"):
            s["anomalies"].append("P0 SIN LINK")
            diagnostics.append(
                _issue(
                    "CRITICAL",
                    "ECAT_LINK_DOWN",
                    f"Enlace de entrada P0 caído en {label}",
                    "El puerto IN (P0) no reporta enlace físico.",
                    "Comprueba el cable conectado al puerto IN y el puerto OUT del esclavo anterior.",
                    [label],
                )
            )
        for p in dl_ports:
            if p.get("link") and not p.get("comm"):
                s["anomalies"].append(f"P{p['port']} LINK SIN COMM")
                diagnostics.append(
                    _issue(
                        "CRITICAL",
                        "ECAT_LINK_NO_COMM",
                        f"Puerto P{p['port']} de {label} con enlace físico pero sin comunicación",
                        "El PHY detecta portadora pero la trama EtherCAT no cierra por este puerto.",
                        "Revisa el cableado, posible cruce o fallo en el puerto RJ45.",
                        [label],
                    )
                )

    return _sort_diagnostics(diagnostics)


async def scan_ethercat_bus(
    *,
    source_ip: str | None = None,
    simulate: bool = False,
) -> dict[str, Any]:
    t0 = time.perf_counter()

    if simulate:
        slaves = _simulated_ethercat_slaves()
        diagnostics = annotate_ethercat_issues(slaves)
        error_slaves = sum(1 for s in slaves if s.get("anomalies"))
        return {
            "simulated": True,
            "interface": "Simulador interno (EtherCAT 0x88A4)",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "slave_count": len(slaves),
            "op_count": sum(1 for s in slaves if s["al_state"] == "OP"),
            "error_count": error_slaves,
            "total_rx_errors": sum(s["total_rx_errors"] for s in slaves),
            "diagnostics": diagnostics,
            "slaves": slaves,
        }

    status = get_pcap_status()
    if not status["available"]:
        raise RuntimeError("Npcap no está disponible en este equipo. Activa 'Simular' o instala Npcap.")

    pcap_name, local_mac = match_pcap_interface(source_ip)
    if not pcap_name or not local_mac:
        raise RuntimeError("No se encontró ninguna interfaz de red válida para Npcap.")

    slaves = await asyncio.to_thread(_scan_ethercat_sync, pcap_name, local_mac)
    diagnostics = annotate_ethercat_issues(slaves)
    error_slaves = sum(1 for s in slaves if s.get("anomalies"))
    return {
        "simulated": False,
        "interface": pcap_name,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "slave_count": len(slaves),
        "op_count": sum(1 for s in slaves if s["al_state"] == "OP"),
        "error_count": error_slaves,
        "total_rx_errors": sum(s["total_rx_errors"] for s in slaves),
        "diagnostics": diagnostics,
        "slaves": slaves,
    }
