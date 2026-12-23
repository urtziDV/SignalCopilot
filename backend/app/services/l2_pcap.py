"""Pure-Python Layer-2 raw Ethernet helper backed by Npcap/libpcap via ctypes.

Zero external pip dependencies: loads ``C:\\Windows\\System32\\Npcap\\wpcap.dll``
on Windows (or ``wpcap.dll`` / ``libpcap.so`` as fallback).
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import platform
import socket
import struct
import time
from typing import Any

NPCAP_DIR = r"C:\Windows\System32\Npcap"
NPCAP_DLL = os.path.join(NPCAP_DIR, "wpcap.dll")
PCAP_ERRBUF_SIZE = 256
PCAP_OPENFLAG_PROMISCUOUS = 1
AF_INET = 2


class _SockAddr(ctypes.Structure):
    _fields_ = [
        ("sa_family", ctypes.c_ushort),
        ("sa_data", ctypes.c_char * 14),
    ]


class _PcapAddr(ctypes.Structure):
    pass


_PcapAddr._fields_ = [
    ("next", ctypes.POINTER(_PcapAddr)),
    ("addr", ctypes.POINTER(_SockAddr)),
    ("netmask", ctypes.POINTER(_SockAddr)),
    ("broadaddr", ctypes.POINTER(_SockAddr)),
    ("dstaddr", ctypes.POINTER(_SockAddr)),
]


class _PcapIf(ctypes.Structure):
    pass


_PcapIf._fields_ = [
    ("next", ctypes.POINTER(_PcapIf)),
    ("name", ctypes.c_char_p),
    ("description", ctypes.c_char_p),
    ("addresses", ctypes.POINTER(_PcapAddr)),
    ("flags", ctypes.c_uint),
]


class _TimeVal(ctypes.Structure):
    _fields_ = [
        ("tv_sec", ctypes.c_long),
        ("tv_usec", ctypes.c_long),
    ]


class _PcapPktHdr(ctypes.Structure):
    _fields_ = [
        ("ts", _TimeVal),
        ("caplen", ctypes.c_uint32),
        ("len", ctypes.c_uint32),
    ]


_lib_cache: dict[str, Any] = {"tried": False, "lib": None, "path": None, "error": None}


def _load_wpcap():
    if _lib_cache["tried"]:
        return _lib_cache["lib"]
    _lib_cache["tried"] = True

    candidates: list[str] = []
    if platform.system().lower().startswith("win"):
        if os.path.isdir(NPCAP_DIR) and hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(NPCAP_DIR)
            except OSError:
                pass
        candidates.extend([NPCAP_DLL, "wpcap.dll"])
    else:
        found = ctypes.util.find_library("pcap")
        if found:
            candidates.append(found)
        candidates.extend(["libpcap.so.1", "libpcap.so", "libpcap.dylib"])

    last_err: str | None = None
    for path in candidates:
        try:
            if os.path.isabs(path) and not os.path.exists(path):
                continue
            lib = ctypes.CDLL(path)
            _bind_signatures(lib)
            _lib_cache["lib"] = lib
            _lib_cache["path"] = path
            _lib_cache["error"] = None
            return lib
        except OSError as exc:
            last_err = str(exc)

    _lib_cache["error"] = last_err or "Npcap/libpcap no encontrado"
    return None


def _bind_signatures(lib) -> None:
    lib.pcap_findalldevs.argtypes = [ctypes.POINTER(ctypes.POINTER(_PcapIf)), ctypes.c_char_p]
    lib.pcap_findalldevs.restype = ctypes.c_int

    lib.pcap_freealldevs.argtypes = [ctypes.POINTER(_PcapIf)]
    lib.pcap_freealldevs.restype = None

    lib.pcap_open_live.argtypes = [
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_char_p,
    ]
    lib.pcap_open_live.restype = ctypes.c_void_p

    lib.pcap_close.argtypes = [ctypes.c_void_p]
    lib.pcap_close.restype = None

    lib.pcap_sendpacket.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    lib.pcap_sendpacket.restype = ctypes.c_int

    lib.pcap_next_ex.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.POINTER(_PcapPktHdr)),
        ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
    ]
    lib.pcap_next_ex.restype = ctypes.c_int


def is_npcap_available() -> bool:
    """Return True if Npcap / libpcap can be loaded on this host."""
    return _load_wpcap() is not None


def get_pcap_status() -> dict[str, Any]:
    lib = _load_wpcap()
    return {
        "available": lib is not None,
        "path": _lib_cache.get("path"),
        "error": _lib_cache.get("error"),
    }


def _extract_ipv4_from_sockaddr(sa_ptr) -> str | None:
    if not sa_ptr:
        return None
    sa = sa_ptr.contents
    if sa.sa_family != AF_INET:
        return None
    raw = bytes(sa.sa_data)[2:6]
    if len(raw) != 4:
        return None
    try:
        return socket.inet_ntoa(raw)
    except OSError:
        return None


def list_pcap_interfaces() -> list[dict[str, Any]]:
    """Enumerate available capture interfaces via ``pcap_findalldevs``."""
    lib = _load_wpcap()
    if lib is None:
        return []

    alldevs = ctypes.POINTER(_PcapIf)()
    errbuf = ctypes.create_string_buffer(PCAP_ERRBUF_SIZE)
    rc = lib.pcap_findalldevs(ctypes.byref(alldevs), errbuf)
    if rc != 0:
        return []

    out: list[dict[str, Any]] = []
    try:
        cur = alldevs
        while cur:
            dev = cur.contents
            name = dev.name.decode("utf-8", errors="ignore") if dev.name else ""
            desc = dev.description.decode("utf-8", errors="ignore") if dev.description else ""
            ips: list[str] = []
            addr_cur = dev.addresses
            while addr_cur:
                ip = _extract_ipv4_from_sockaddr(addr_cur.contents.addr)
                if ip and ip not in ips:
                    ips.append(ip)
                addr_cur = addr_cur.contents.next
            if name:
                out.append({"pcap_name": name, "description": desc, "ips": ips})
            cur = dev.next
    finally:
        if alldevs:
            lib.pcap_freealldevs(alldevs)
    return out


def _get_windows_mac_by_ip(target_ip: str | None) -> str | None:
    """Resolve local adapter MAC address using iphlpapi GetAdaptersInfo."""
    if not platform.system().lower().startswith("win"):
        return None
    try:
        class _IPAddrString(ctypes.Structure):
            pass

        _IPAddrString._fields_ = [
            ("Next", ctypes.POINTER(_IPAddrString)),
            ("IpAddress", ctypes.c_char * 16),
            ("IpMask", ctypes.c_char * 16),
            ("Context", ctypes.c_uint32),
        ]

        class _IPAdapterInfo(ctypes.Structure):
            pass

        _IPAdapterInfo._fields_ = [
            ("Next", ctypes.POINTER(_IPAdapterInfo)),
            ("ComboIndex", ctypes.c_uint32),
            ("AdapterName", ctypes.c_char * 260),
            ("Description", ctypes.c_char * 132),
            ("AddressLength", ctypes.c_uint),
            ("Address", ctypes.c_ubyte * 8),
            ("Index", ctypes.c_uint32),
            ("Type", ctypes.c_uint),
            ("DhcpEnabled", ctypes.c_uint),
            ("CurrentIpAddress", ctypes.POINTER(_IPAddrString)),
            ("IpAddressList", _IPAddrString),
            ("GatewayList", _IPAddrString),
            ("DhcpServer", _IPAddrString),
            ("HaveWins", ctypes.c_int),
            ("PrimaryWinsServer", _IPAddrString),
            ("SecondaryWinsServer", _IPAddrString),
            ("LeaseObtained", ctypes.c_int64),
            ("LeaseExpires", ctypes.c_int64),
        ]

        iphlpapi = ctypes.windll.iphlpapi
        buf_len = ctypes.c_ulong(0)
        iphlpapi.GetAdaptersInfo(None, ctypes.byref(buf_len))
        if buf_len.value == 0:
            return None
        buf = ctypes.create_string_buffer(buf_len.value)
        rc = iphlpapi.GetAdaptersInfo(buf, ctypes.byref(buf_len))
        if rc != 0:
            return None

        ptr = ctypes.cast(buf, ctypes.POINTER(_IPAdapterInfo))
        first_mac: str | None = None
        while ptr:
            info = ptr.contents
            addr_len = min(int(info.AddressLength), 6)
            mac = ":".join(f"{info.Address[i]:02x}" for i in range(addr_len)) if addr_len == 6 else None
            if mac and mac != "00:00:00:00:00:00" and first_mac is None:
                first_mac = mac
            ip_node = ctypes.pointer(info.IpAddressList)
            while ip_node:
                ip_str = ip_node.contents.IpAddress.decode("ascii", errors="ignore").strip()
                if target_ip and ip_str == target_ip and mac:
                    return mac
                ip_node = ip_node.contents.Next
            ptr = info.Next
        return first_mac
    except Exception:
        return None


def match_pcap_interface(source_ip: str | None = None) -> tuple[str | None, str | None]:
    """Match an optional ``source_ip`` to ``(pcap_name, local_mac)``."""
    interfaces = list_pcap_interfaces()
    if not interfaces:
        return None, None

    clean_ip = (source_ip or "").strip()
    chosen: dict[str, Any] | None = None
    if clean_ip:
        for iface in interfaces:
            if clean_ip in iface["ips"]:
                chosen = iface
                break

    if chosen is None:
        # Prefer first non-loopback interface with a real IPv4 address
        for iface in interfaces:
            ips = [ip for ip in iface["ips"] if not ip.startswith("127.")]
            desc = (iface["description"] or "").lower()
            if ips and "loopback" not in desc:
                chosen = iface
                break
        if chosen is None:
            for iface in interfaces:
                if "loopback" not in (iface["description"] or "").lower():
                    chosen = iface
                    break
        if chosen is None:
            chosen = interfaces[0]

    ip_for_mac = clean_ip or (chosen["ips"][0] if chosen["ips"] else None)
    mac = _get_windows_mac_by_ip(ip_for_mac) or "02:53:43:00:00:01"
    return chosen["pcap_name"], mac


def send_and_capture(
    pcap_name: str,
    frames: list[bytes],
    ethertype_filter: int,
    listen_sec: float = 1.4,
    promiscuous: bool = True,
) -> list[bytes]:
    """Send raw Ethernet frames and capture replies matching ``ethertype_filter``.

    Blocks for up to ``listen_sec``; always invoke via ``asyncio.to_thread``.
    """
    lib = _load_wpcap()
    if lib is None:
        raise RuntimeError(_lib_cache.get("error") or "Npcap no disponible")

    errbuf = ctypes.create_string_buffer(PCAP_ERRBUF_SIZE)
    flags = PCAP_OPENFLAG_PROMISCUOUS if promiscuous else 0
    handle = lib.pcap_open_live(pcap_name.encode("utf-8"), 65535, flags, 50, errbuf)
    if not handle:
        msg = errbuf.value.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(f"No se pudo abrir la interfaz pcap ({msg or 'requiere permisos de administrador'})")

    captured: list[bytes] = []
    try:
        for frame in frames:
            if len(frame) < 60:
                frame = frame + b"\x00" * (60 - len(frame))
            rc = lib.pcap_sendpacket(handle, frame, len(frame))
            if rc != 0:
                raise RuntimeError("Error enviando trama Ethernet Layer-2")

        deadline = time.monotonic() + max(0.2, min(listen_sec, 6.0))
        hdr = ctypes.POINTER(_PcapPktHdr)()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        while time.monotonic() < deadline:
            res = lib.pcap_next_ex(handle, ctypes.byref(hdr), ctypes.byref(data))
            if res == 1 and hdr and data:
                caplen = int(hdr.contents.caplen)
                if caplen >= 14:
                    raw = ctypes.string_at(data, caplen)
                    etype = struct.unpack_from("!H", raw, 12)[0]
                    # Support single VLAN tag (0x8100) used by PROFINET RT
                    if etype == 0x8100 and caplen >= 18:
                        etype = struct.unpack_from("!H", raw, 16)[0]
                    if etype == ethertype_filter:
                        captured.append(raw)
            elif res == -1:
                break
    finally:
        lib.pcap_close(handle)

    return captured
