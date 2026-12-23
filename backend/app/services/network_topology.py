"""Network topology discovery: passive LLDP (Npcap) + LLDP/SNMP (v2c) on switches.

Builds a node/link graph and compares it with the project's expected inventory.
A baseline snapshot can be stored to detect topology changes on later scans.
"""

from __future__ import annotations

import asyncio
import json
import re
import socket
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.db.models import DriveAsset, NetworkDevice, PLCConnection, TopologySnapshot
from app.services.l2_pcap import (
    get_pcap_status,
    match_pcap_interface,
    send_and_capture,
)
from app.services.network_checker import list_network_adapters

try:  # SNMPv3 (USM) support; SNMPv2c uses the dependency-free client below.
    from pysnmp.hlapi.v3arch.asyncio import (
        ContextData,
        ObjectIdentity,
        ObjectType,
        SnmpEngine,
        UdpTransportTarget,
        UsmUserData,
        USM_AUTH_HMAC96_MD5,
        USM_AUTH_HMAC96_SHA,
        USM_AUTH_HMAC128_SHA224,
        USM_AUTH_HMAC192_SHA256,
        USM_AUTH_HMAC256_SHA384,
        USM_AUTH_HMAC384_SHA512,
        USM_PRIV_CBC56_DES,
        USM_PRIV_CFB128_AES,
        USM_PRIV_NONE,
        USM_AUTH_NONE,
    )
    from pysnmp.hlapi.v3arch.asyncio import get_cmd as _v3_get_cmd
    from pysnmp.hlapi.v3arch.asyncio import walk_cmd as _v3_walk_cmd

    HAS_PYSNMP = True
except Exception:  # pragma: no cover
    HAS_PYSNMP = False

LLDP_ETHERTYPE = 0x88CC


# ---------------------------------------------------------------------------
# LLDP frame parser (IEEE 802.1AB)
# ---------------------------------------------------------------------------

def _id_to_text(subtype: int, raw: bytes) -> str:
    if subtype in (3, 4) and len(raw) == 6:
        return ":".join(f"{b:02X}" for b in raw)
    try:
        text = raw.decode("utf-8").strip("\x00 ")
        if text and all(ch.isprintable() for ch in text):
            return text
    except Exception:
        pass
    return "0x" + raw.hex()


def _parse_mgmt_addr(raw: bytes) -> str:
    if len(raw) < 2:
        return ""
    # Byte 0 is the address-string length (subtype byte + address bytes).
    addr_len = max(0, raw[0] - 1)
    if len(raw) < 2 + addr_len:
        return ""
    subtype = raw[1]
    addr = raw[2 : 2 + addr_len]
    if subtype == 1 and addr_len == 4:
        return ".".join(str(b) for b in addr)
    if subtype == 2 and addr_len == 16:
        return ":".join(f"{b:02x}" for b in addr)
    return ""


def parse_lldp_frame(frame: bytes) -> dict[str, Any] | None:
    """Parse an Ethernet frame carrying an LLDPDU (with or without VLAN tag)."""
    if len(frame) < 14:
        return None
    etype = int.from_bytes(frame[12:14], "big")
    pos = 14
    while etype in (0x8100, 0x88A8) and len(frame) >= pos + 4:
        etype = int.from_bytes(frame[pos + 2 : pos + 4], "big")
        pos += 4
    if etype != LLDP_ETHERTYPE:
        return None
    payload = frame[pos:]
    out: dict[str, Any] = {
        "chassis_id": "",
        "chassis_mac": "",
        "port_id": "",
        "port_desc": "",
        "ttl": 0,
        "system_name": "",
        "system_desc": "",
        "mgmt_ip": "",
        "capabilities": 0,
    }
    p = 0
    while p + 2 <= len(payload):
        header = int.from_bytes(payload[p : p + 2], "big")
        tlv_type = (header >> 9) & 0x7F
        tlv_len = header & 0x1FF
        p += 2
        if p + tlv_len > len(payload):
            break
        value = payload[p : p + tlv_len]
        p += tlv_len
        if tlv_type == 0:
            break
        if tlv_type == 1 and len(value) >= 1:
            subtype = value[0]
            ident = _id_to_text(subtype, value[1:])
            out["chassis_id"] = ident
            if subtype == 4 and len(value) == 7:
                out["chassis_mac"] = ident
        elif tlv_type == 2 and len(value) >= 1:
            out["port_id"] = _id_to_text(value[0], value[1:])
        elif tlv_type == 3 and len(value) >= 2:
            out["ttl"] = int.from_bytes(value[:2], "big")
        elif tlv_type == 4:
            out["port_desc"] = value.decode("utf-8", errors="replace").strip("\x00 ")
        elif tlv_type == 5:
            out["system_name"] = value.decode("utf-8", errors="replace").strip("\x00 ")
        elif tlv_type == 6:
            out["system_desc"] = value.decode("utf-8", errors="replace").strip("\x00 ")
        elif tlv_type == 7 and len(value) >= 4:
            out["capabilities"] = int.from_bytes(value[:4], "big")
        elif tlv_type == 8:
            out["mgmt_ip"] = _parse_mgmt_addr(value)
    if not (out["chassis_id"] or out["port_id"] or out["system_name"]):
        return None
    return out


# ---------------------------------------------------------------------------
# Minimal SNMP v2c client (BER, GET / GETNEXT) -- no external dependency
# ---------------------------------------------------------------------------

def _ber_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _ber_tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _ber_len(len(value)) + value


def _ber_int(n: int) -> bytes:
    if n == 0:
        return _ber_tlv(0x02, b"\x00")
    if n < 0:
        raw = n.to_bytes((n.bit_length() + 8) // 8, "big", signed=True)
    else:
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        if raw[0] & 0x80:
            raw = b"\x00" + raw
    return _ber_tlv(0x02, raw)


def _ber_oid(oid: str) -> bytes:
    parts = [int(x) for x in oid.strip().split(".") if x != ""]
    out = bytearray([40 * parts[0] + parts[1]])
    for part in parts[2:]:
        chunks: list[int] = []
        value = part
        while True:
            chunks.append(value & 0x7F)
            value >>= 7
            if value == 0:
                break
        chunks.reverse()
        for i, chunk in enumerate(chunks):
            out.append(chunk | (0x80 if i < len(chunks) - 1 else 0))
    return _ber_tlv(0x06, bytes(out))


def _read_len(data: bytes, pos: int) -> tuple[int, int]:
    first = data[pos]
    pos += 1
    if first & 0x80:
        count = first & 0x7F
        return int.from_bytes(data[pos : pos + count], "big"), pos + count
    return first, pos


def _read_tlv(data: bytes, pos: int) -> tuple[int, bytes, int]:
    tag = data[pos]
    length, pos = _read_len(data, pos + 1)
    return tag, data[pos : pos + length], pos + length


def _decode_oid(raw: bytes) -> str:
    if not raw:
        return ""
    vals = [raw[0] // 40, raw[0] % 40]
    current = 0
    for b in raw[1:]:
        current = (current << 7) | (b & 0x7F)
        if not (b & 0x80):
            vals.append(current)
            current = 0
    return ".".join(str(v) for v in vals)


def _decode_snmp_value(tag: int, raw: bytes) -> Any:
    if tag == 0x02:
        return int.from_bytes(raw, "big", signed=True)
    if tag == 0x04:
        return raw
    if tag == 0x06:
        return _decode_oid(raw)
    if tag == 0x40 and len(raw) == 4:
        return ".".join(str(b) for b in raw)
    if tag in (0x41, 0x42, 0x43, 0x46):
        return int.from_bytes(raw, "big", signed=False)
    if tag == 0x05:
        return None
    if tag in (0x80, 0x81, 0x82):
        return None
    return raw


def _as_text(value: Any) -> str:
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8").strip("\x00 ")
        except Exception:
            return "0x" + value.hex()
    return "" if value is None else str(value)


def _snmp_request(host: str, community: str, oid: str, pdu_tag: int, timeout: float) -> tuple[int, list[tuple[str, Any]]]:
    request_id = int(time.time() * 1000) & 0x7FFFFFFF
    varbind = _ber_tlv(0x30, _ber_oid(oid) + _ber_tlv(0x05, b""))
    pdu = _ber_tlv(
        pdu_tag,
        _ber_int(request_id) + _ber_int(0) + _ber_int(0) + _ber_tlv(0x30, varbind),
    )
    packet = _ber_tlv(
        0x30,
        _ber_int(1) + _ber_tlv(0x04, community.encode("utf-8")) + pdu,
    )
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (host, 161))
        data, _addr = sock.recvfrom(65535)
    finally:
        sock.close()
    _tag, seq, _end = _read_tlv(data, 0)
    pos = 0
    _t, _ver, pos = _read_tlv(seq, pos)
    _t, _comm, pos = _read_tlv(seq, pos)
    _t, pdu_raw, pos = _read_tlv(seq, pos)
    p = 0
    _t, _rid, p = _read_tlv(pdu_raw, p)
    _t, err_raw, p = _read_tlv(pdu_raw, p)
    err_status = int.from_bytes(err_raw, "big", signed=True) if err_raw else 0
    _t, _eidx, p = _read_tlv(pdu_raw, p)
    _t, vbl, p = _read_tlv(pdu_raw, p)
    varbinds: list[tuple[str, Any]] = []
    q = 0
    while q < len(vbl):
        _t, vb, q = _read_tlv(vbl, q)
        r = 0
        _t, oid_raw, r = _read_tlv(vb, r)
        tag, val_raw, r = _read_tlv(vb, r)
        varbinds.append((_decode_oid(oid_raw), _decode_snmp_value(tag, val_raw)))
    return err_status, varbinds


def _snmp_get(host: str, community: str, oid: str, timeout: float = 0.8) -> Any:
    _err, vbs = _snmp_request(host, community, oid, 0xA0, timeout)
    return vbs[0][1] if vbs else None


def _snmp_walk(host: str, community: str, base_oid: str, timeout: float = 0.8, max_steps: int = 400) -> list[tuple[str, Any]]:
    results: list[tuple[str, Any]] = []
    current = base_oid
    prefix = base_oid + "."
    for _ in range(max_steps):
        err, vbs = _snmp_request(host, community, current, 0xA1, timeout)
        if err != 0 or not vbs:
            break
        oid, value = vbs[0]
        if oid != base_oid and not oid.startswith(prefix):
            break
        if value is None and oid == current:
            break
        results.append((oid, value))
        if oid == current:
            break
        current = oid
    return results


def _lldp_port_id_text(value: Any, subtype: Any = None) -> str:
    if isinstance(value, bytes):
        try:
            st = int(subtype) if subtype is not None else None
        except Exception:
            st = None
        if st in (3, 4) and len(value) == 6:
            return ":".join(f"{b:02X}" for b in value)
        try:
            text = value.decode("utf-8").strip("\x00 ")
            if text and all(ch.isprintable() for ch in text):
                return text
        except Exception:
            pass
        return "0x" + value.hex()
    return _as_text(value)


def _parse_switch_topology(
    host: str,
    sys_name: str,
    sys_descr: str,
    local_walk: list[tuple[str, Any]],
    rem_walk: list[tuple[str, Any]],
    man_walk: list[tuple[str, Any]],
) -> dict[str, Any]:
    """Parse the LLDP-MIB walks of a switch into local ports and neighbors."""
    local_ports: dict[str, dict[str, Any]] = {}
    for oid, value in local_walk:
        suffix = oid[len("1.0.8802.1.1.2.1.3.7.1.") :]
        parts = suffix.split(".")
        if len(parts) < 2:
            continue
        col = int(parts[0])
        idx = parts[1]
        entry = local_ports.setdefault(idx, {"port_num": idx, "port_id": "", "port_desc": ""})
        if col == 3:
            entry["port_id"] = _lldp_port_id_text(value)
        elif col == 4:
            entry["port_desc"] = _as_text(value)

    rem: dict[tuple[str, str, str], dict[str, Any]] = {}
    for oid, value in rem_walk:
        suffix = oid[len("1.0.8802.1.1.2.1.4.1.1.") :]
        parts = suffix.split(".")
        if len(parts) < 4:
            continue
        col = int(parts[0])
        key = (parts[1], parts[2], parts[3])  # timeMark, localPortNum, remIndex
        entry = rem.setdefault(key, {})
        if col == 1:
            entry["chassis_subtype"] = value
        elif col == 2:
            entry["chassis_id"] = _lldp_port_id_text(value, entry.get("chassis_subtype"))
        elif col == 3:
            entry["port_subtype"] = value
        elif col == 4:
            entry["port_id"] = _lldp_port_id_text(value, entry.get("port_subtype"))
        elif col == 5:
            entry["port_desc"] = _as_text(value)
        elif col == 6:
            entry["sys_name"] = _as_text(value)
        elif col == 7:
            entry["sys_desc"] = _as_text(value)

    # Remote management addresses (index: timeMark.localPort.remIndex.addrSubtype.addrLen.addr...)
    for oid, _value in man_walk:
        suffix = oid[len("1.0.8802.1.1.2.1.4.2.1.") :]
        parts = suffix.split(".")
        if len(parts) < 7:
            continue
        try:
            col = int(parts[0])
            key = (parts[1], parts[2], parts[3])
            addr_subtype = int(parts[4])
            addr_len = int(parts[5])
            if col == 3 and addr_subtype == 1 and addr_len == 4 and len(parts) >= 10:
                ip = ".".join(parts[6:10])
                if key in rem and ip:
                    rem[key]["mgmt_ip"] = ip
        except Exception:
            continue

    neighbors: list[dict[str, Any]] = []
    for key, entry in rem.items():
        port_idx = key[1]
        lport = local_ports.get(port_idx, {})
        neighbors.append(
            {
                "local_port": lport.get("port_id") or port_idx,
                "local_port_desc": lport.get("port_desc") or "",
                "chassis_id": entry.get("chassis_id") or "",
                "port_id": entry.get("port_id") or "",
                "port_desc": entry.get("port_desc") or "",
                "sys_name": entry.get("sys_name") or "",
                "sys_desc": entry.get("sys_desc") or "",
                "mgmt_ip": entry.get("mgmt_ip") or "",
            }
        )
    return {
        "switch": {"name": sys_name, "ip": host, "description": sys_descr, "source": "snmp"},
        "local_ports": list(local_ports.values()),
        "neighbors": neighbors,
    }


def _snmp_switch_topology(host: str, community: str, timeout: float = 0.8) -> dict[str, Any]:
    """Read local ports and LLDP remote table of a switch through SNMP v2c."""
    sys_name = _as_text(_snmp_get(host, community, "1.3.6.1.2.1.1.5.0", timeout)) or host
    sys_descr = _as_text(_snmp_get(host, community, "1.3.6.1.2.1.1.1.0", timeout))
    local_walk = _snmp_walk(host, community, "1.0.8802.1.1.2.1.3.7.1", timeout, 200)
    rem_walk = _snmp_walk(host, community, "1.0.8802.1.1.2.1.4.1.1", timeout, 600)
    man_walk = _snmp_walk(host, community, "1.0.8802.1.1.2.1.4.2.1", timeout, 400)
    return _parse_switch_topology(host, sys_name, sys_descr, local_walk, rem_walk, man_walk)


# ---------------------------------------------------------------------------
# SNMPv3 (USM) support via pysnmp, used only when snmp_version == "3"
# ---------------------------------------------------------------------------

_V3_AUTH = {
    "none": USM_AUTH_NONE if HAS_PYSNMP else None,
    "md5": USM_AUTH_HMAC96_MD5 if HAS_PYSNMP else None,
    "sha": USM_AUTH_HMAC96_SHA if HAS_PYSNMP else None,
    "sha1": USM_AUTH_HMAC96_SHA if HAS_PYSNMP else None,
    "sha224": USM_AUTH_HMAC128_SHA224 if HAS_PYSNMP else None,
    "sha256": USM_AUTH_HMAC192_SHA256 if HAS_PYSNMP else None,
    "sha384": USM_AUTH_HMAC256_SHA384 if HAS_PYSNMP else None,
    "sha512": USM_AUTH_HMAC384_SHA512 if HAS_PYSNMP else None,
}
_V3_PRIV = {
    "none": USM_PRIV_NONE if HAS_PYSNMP else None,
    "des": USM_PRIV_CBC56_DES if HAS_PYSNMP else None,
    "aes": USM_PRIV_CFB128_AES if HAS_PYSNMP else None,
    "aes128": USM_PRIV_CFB128_AES if HAS_PYSNMP else None,
}


def _pysnmp_value(value: Any) -> Any:
    if value is None:
        return None
    name = type(value).__name__
    if name in ("NoSuchObject", "NoSuchInstance", "EndOfMibView", "Null"):
        return None
    if name in ("OctetString", "DisplayString", "Opaque"):
        try:
            return value.asOctets()
        except Exception:
            return bytes(value)
    if name in ("ObjectIdentifier", "IpAddress"):
        return str(value)
    if name in (
        "Integer",
        "Integer32",
        "Unsigned32",
        "Gauge32",
        "Counter32",
        "Counter64",
        "TimeTicks",
        "Bits",
    ):
        try:
            return int(value)
        except Exception:
            return str(value)
    return str(value)


async def _snmp_switch_topology_v3(host: str, creds: dict[str, Any], timeout: float = 1.0) -> dict[str, Any]:
    """Read local ports and LLDP remote table of a switch through SNMPv3 (USM)."""
    if not HAS_PYSNMP:
        raise RuntimeError("pysnmp no está instalado (necesario para SNMPv3).")
    username = str(creds.get("username") or "").strip()
    if not username:
        raise RuntimeError("SNMPv3 necesita usuario.")
    auth_name = str(creds.get("auth_protocol") or "sha").strip().lower()
    priv_name = str(creds.get("priv_protocol") or "none").strip().lower()
    auth_pass = str(creds.get("auth_password") or "")
    priv_pass = str(creds.get("priv_password") or "")
    if auth_name == "none":
        auth_proto = USM_AUTH_NONE
        auth_pass = ""
    else:
        auth_proto = _V3_AUTH.get(auth_name, USM_AUTH_HMAC96_SHA)
        if not auth_pass:
            raise RuntimeError("SNMPv3 necesita contraseña de autenticación.")
    if priv_name == "none":
        priv_proto = USM_PRIV_NONE
        priv_pass = ""
    else:
        priv_proto = _V3_PRIV.get(priv_name, USM_PRIV_CFB128_AES)
        if not priv_pass:
            raise RuntimeError("SNMPv3 necesita contraseña de privacidad.")

    engine = SnmpEngine()
    try:
        user = UsmUserData(
            username,
            authKey=auth_pass or None,
            privKey=priv_pass or None,
            authProtocol=auth_proto,
            privProtocol=priv_proto,
        )
        transport = await UdpTransportTarget.create((host, 161), timeout=timeout, retries=1)
        context = ContextData()

        async def get(oid: str) -> Any:
            err, errstat, _erridx, vbs = await _v3_get_cmd(
                engine, user, transport, context, ObjectType(ObjectIdentity(oid)), lookupMib=False
            )
            if err or int(errstat or 0) != 0 or not vbs:
                return None
            return _pysnmp_value(vbs[0][1])

        async def walk(base: str, max_steps: int = 600) -> list[tuple[str, Any]]:
            out: list[tuple[str, Any]] = []
            prefix = base + "."
            try:
                async for err, errstat, _erridx, vbs in _v3_walk_cmd(
                    engine,
                    user,
                    transport,
                    context,
                    ObjectType(ObjectIdentity(base)),
                    lookupMib=False,
                    lexicographicMode=False,
                ):
                    if err or int(errstat or 0) != 0:
                        break
                    for vb in vbs:
                        oid = str(vb[0])
                        if oid != base and not oid.startswith(prefix):
                            continue
                        out.append((oid, _pysnmp_value(vb[1])))
                        if len(out) >= max_steps:
                            return out
            except Exception:
                pass
            return out

        sys_name = _as_text(await get("1.3.6.1.2.1.1.5.0")) or host
        sys_descr = _as_text(await get("1.3.6.1.2.1.1.1.0"))
        local_walk = await walk("1.0.8802.1.1.2.1.3.7.1", 200)
        rem_walk = await walk("1.0.8802.1.1.2.1.4.1.1", 600)
        man_walk = await walk("1.0.8802.1.1.2.1.4.2.1", 400)
        return _parse_switch_topology(host, sys_name, sys_descr, local_walk, rem_walk, man_walk)
    finally:
        try:
            engine.close_dispatcher()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Inventory & comparison
# ---------------------------------------------------------------------------

def _norm_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


async def _build_inventory(db, project_id: int) -> list[dict[str, Any]]:
    inventory: list[dict[str, Any]] = []
    seen_ips: set[str] = set()

    def add_item(item_id: str, tag: str, name: str, ip: str, category: str, vendor: str = "", model: str = "") -> None:
        ip = (ip or "").strip()
        if not ip or ip in seen_ips or ip.startswith("127."):
            return
        seen_ips.add(ip)
        inventory.append(
            {
                "id": item_id,
                "tag": tag or ip,
                "name": name or tag or ip,
                "ip": ip,
                "category": category or "other",
                "vendor": vendor or "",
                "model": model or "",
            }
        )

    res = await db.execute(select(NetworkDevice).where(NetworkDevice.project_id == project_id))
    for d in res.scalars().all():
        add_item(f"net:{d.id}", d.tag, d.name, d.ip_address, d.category, d.vendor, d.model)

    res = await db.execute(select(PLCConnection).where(PLCConnection.project_id == project_id))
    for c in res.scalars().all():
        add_item(f"plc:{c.id}", "PLC", c.name, c.host, "plc", c.vendor, c.driver_type.upper())

    res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id))
    for d in res.scalars().all():
        add_item(f"drive:{d.id}", d.tag, d.name or d.tag, d.ip_address, d.drive_category, d.vendor, d.model)

    return inventory


def _match_inventory(
    node: dict[str, Any], inventory: list[dict[str, Any]]
) -> dict[str, Any] | None:
    ip = (node.get("ip") or "").strip()
    if ip:
        for item in inventory:
            if item["ip"] == ip:
                return item
    names = [node.get("name") or "", node.get("sys_name") or ""]
    norm_names = {_norm_name(n) for n in names if n and len(_norm_name(n)) >= 3}
    if norm_names:
        for item in inventory:
            if _norm_name(item["name"]) in norm_names or _norm_name(item["tag"]) in norm_names:
                return item
    mac = _norm_name(node.get("mac") or "")
    if mac:
        for item in inventory:
            # inventory has no MAC today, kept for future fields
            if _norm_name(item.get("mac") or "") == mac:
                return item
    return None


def _node_id_for_inventory(item: dict[str, Any]) -> str:
    return item["id"]


def _diff_snapshots(previous: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, Any]:
    if not previous:
        return {"baseline_available": False, "added_nodes": [], "removed_nodes": [], "added_links": [], "removed_links": []}
    prev_nodes = {n["id"]: n for n in previous.get("nodes", [])}
    cur_nodes = {n["id"]: n for n in current.get("nodes", [])}
    prev_links = {
        f"{l.get('local_node')}|{l.get('local_port')}|{l.get('remote_node')}|{l.get('remote_port')}": l
        for l in previous.get("links", [])
    }
    cur_links = {
        f"{l.get('local_node')}|{l.get('local_port')}|{l.get('remote_node')}|{l.get('remote_port')}": l
        for l in current.get("links", [])
    }
    return {
        "baseline_available": True,
        "baseline_at": previous.get("created_at"),
        "added_nodes": [cur_nodes[k] for k in cur_nodes if k not in prev_nodes],
        "removed_nodes": [prev_nodes[k] for k in prev_nodes if k not in cur_nodes],
        "added_links": [cur_links[k] for k in cur_links if k not in prev_links],
        "removed_links": [prev_links[k] for k in prev_links if k not in cur_links],
    }


def _diagnostic(severity: str, code: str, title: str, detail: str, recommendation: str, affected: list[str] | None = None) -> dict[str, Any]:
    return {
        "severity": severity,
        "code": code,
        "title": title,
        "detail": detail,
        "recommendation": recommendation,
        "affected": affected or [],
    }


async def scan_network_topology(
    db,
    project_id: int,
    source_ip: str | None = None,
    community: str = "public",
    listen_sec: float = 2.0,
    simulate: bool = False,
    snmp_targets: list[str] | None = None,
    snmp_version: str = "2c",
    snmp_username: str = "",
    snmp_auth_protocol: str = "sha",
    snmp_auth_password: str = "",
    snmp_priv_protocol: str = "none",
    snmp_priv_password: str = "",
) -> dict[str, Any]:
    started = time.monotonic()
    inventory = await _build_inventory(db, project_id)
    diagnostics: list[dict[str, Any]] = []

    # Previous baseline for change detection.
    base_res = await db.execute(
        select(TopologySnapshot)
        .where(TopologySnapshot.project_id == project_id, TopologySnapshot.is_baseline.is_(True))
        .order_by(TopologySnapshot.created_at.desc())
        .limit(1)
    )
    baseline_row = base_res.scalars().first()
    previous = None
    if baseline_row is not None:
        try:
            previous = json.loads(baseline_row.data_json or "{}")
            previous["created_at"] = baseline_row.created_at.isoformat() if baseline_row.created_at else None
        except Exception:
            previous = None

    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    node_ids: set[str] = set()
    link_ids: set[str] = set()
    interface_name = ""
    local_mac = ""

    def add_node(node: dict[str, Any]) -> str:
        nid = node["id"]
        if nid not in node_ids:
            node_ids.add(nid)
            nodes.append(node)
        return nid

    def add_link(link: dict[str, Any]) -> None:
        lid = f"{link['local_node']}|{link.get('local_port')}|{link['remote_node']}|{link.get('remote_port')}"
        if lid not in link_ids:
            link_ids.add(lid)
            links.append(link)

    # Choose the NIC used for passive LLDP capture.
    adapters = await list_network_adapters()
    active = [a for a in adapters if a.get("status", "").lower() == "up"]
    chosen = None
    if source_ip:
        chosen = next((a for a in adapters if a.get("ip") == source_ip), None)
    if chosen is None and active:
        chosen = active[0]
    local_ip = chosen["ip"] if chosen else (source_ip or "")
    local_name = chosen["name"] if chosen else "Local"

    if simulate:
        switch_ip = next((item["ip"] for item in inventory if item["category"] == "switch"), "") or local_ip or "192.168.0.1"
        sim_switch_match = _match_inventory({"ip": switch_ip, "name": "SW-SIM-01"}, inventory)
        sw_id = add_node(
            {
                "id": sim_switch_match["id"] if sim_switch_match else "switch:sim",
                "name": "SW-SIM-01",
                "ip": switch_ip,
                "kind": "switch",
                "source": "simulated",
                "in_project": bool(sim_switch_match),
                "matched_device_id": sim_switch_match["id"] if sim_switch_match else None,
                "category": sim_switch_match.get("category") if sim_switch_match else "switch",
            }
        )
        peers = inventory[:8]
        if not peers:
            peers = [
                {"id": "peer:plc", "tag": "PLC", "name": "PLC Demo", "ip": "192.168.0.10", "category": "plc"},
                {"id": "peer:robot", "tag": "ROB1", "name": "Robot Demo", "ip": "192.168.0.20", "category": "robot"},
                {"id": "peer:servo", "tag": "SRV1", "name": "Servo Demo", "ip": "192.168.0.30", "category": "servo"},
            ]
        for idx, item in enumerate(peers, start=1):
            nid = add_node(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "tag": item.get("tag", ""),
                    "ip": item.get("ip", ""),
                    "category": item.get("category", "other"),
                    "kind": "device",
                    "source": "simulated",
                    "in_project": True,
                    "matched_device_id": item.get("id"),
                }
            )
            add_link(
                {
                    "local_node": sw_id,
                    "local_port": f"Gi1/0/{idx}",
                    "local_port_desc": "",
                    "remote_node": nid,
                    "remote_port": f"Port {idx}",
                    "remote_port_desc": "",
                    "discovered_by": "simulated",
                }
            )
        interface_name = "Simulación"
    else:
        # Passive LLDP capture on the selected NIC (directly connected switch/device).
        pcap_status = get_pcap_status()
        if not pcap_status.get("available"):
            diagnostics.append(
                _diagnostic(
                    "WARNING",
                    "NPCAP_MISSING",
                    "Npcap no disponible",
                    pcap_status.get("error") or "No se pudo cargar Npcap/libpcap.",
                    "Instala Npcap para la captura LLDP pasiva o usa la casilla Simular.",
                )
            )
        else:
            pcap_name, local_mac = match_pcap_interface(source_ip)
            interface_name = pcap_name or ""
            if not pcap_name:
                diagnostics.append(
                    _diagnostic(
                        "WARNING",
                        "NO_INTERFACE",
                        "Sin interfaz para captura LLDP",
                        "No se encontró una interfaz Npcap válida para la NIC seleccionada.",
                        "Selecciona la tarjeta Ethernet conectada a la máquina.",
                    )
                )
            else:
                try:
                    frames = await asyncio.to_thread(
                        send_and_capture, pcap_name, [], LLDP_ETHERTYPE, max(0.5, min(listen_sec, 6.0)), True
                    )
                except Exception as exc:
                    frames = []
                    diagnostics.append(
                        _diagnostic(
                            "WARNING",
                            "LLDP_CAPTURE_ERROR",
                            "Error capturando LLDP",
                            str(exc),
                            "Ejecuta como administrador o revisa Npcap.",
                        )
                    )
                local_id = add_node(
                    {
                        "id": f"local:{local_ip or 'nic'}",
                        "name": local_name,
                        "ip": local_ip,
                        "mac": local_mac or "",
                        "kind": "local",
                        "source": "lldp",
                        "in_project": True,
                    }
                )
                seen: set[tuple[str, str]] = set()
                for frame in frames:
                    peer = parse_lldp_frame(frame)
                    if not peer:
                        continue
                    key = (peer.get("chassis_id", ""), peer.get("port_id", ""))
                    if key in seen:
                        continue
                    seen.add(key)
                    peer_name = peer.get("system_name") or peer.get("chassis_id") or "Dispositivo LLDP"
                    peer_id = "peer:" + (_norm_name(peer.get("chassis_id", "")) or _norm_name(peer_name) or "lldp")
                    matched = _match_inventory({"ip": peer.get("mgmt_ip", ""), "name": peer_name, "mac": peer.get("chassis_mac", "")}, inventory)
                    add_node(
                        {
                            "id": matched["id"] if matched else peer_id,
                            "name": peer_name,
                            "ip": peer.get("mgmt_ip", ""),
                            "mac": peer.get("chassis_mac", ""),
                            "kind": "device",
                            "source": "lldp",
                            "sys_desc": peer.get("system_desc", ""),
                            "in_project": bool(matched),
                            "matched_device_id": matched["id"] if matched else None,
                            "category": matched.get("category") if matched else "",
                        }
                    )
                    add_link(
                        {
                            "local_node": local_id,
                            "local_port": interface_name or "NIC",
                            "local_port_desc": "",
                            "remote_node": matched["id"] if matched else peer_id,
                            "remote_port": peer.get("port_id", ""),
                            "remote_port_desc": peer.get("port_desc", ""),
                            "discovered_by": "lldp",
                        }
                    )

        # SNMP on switches (or the IPs explicitly provided): v2c or v3 (USM).
        use_v3 = str(snmp_version or "2c").lower() in ("3", "v3")
        v3creds = {
            "username": snmp_username,
            "auth_protocol": snmp_auth_protocol,
            "auth_password": snmp_auth_password,
            "priv_protocol": snmp_priv_protocol,
            "priv_password": snmp_priv_password,
        }
        targets: list[str] = []
        for t in (snmp_targets or []):
            t = (t or "").strip()
            if t and t not in targets:
                targets.append(t)
        if not targets:
            for item in inventory:
                if item["category"] in ("switch",) and item["ip"] not in targets:
                    targets.append(item["ip"])
            targets = targets[:8]
        for target in targets:
            try:
                if use_v3:
                    sw = await _snmp_switch_topology_v3(target, v3creds, 1.2)
                else:
                    sw = await asyncio.to_thread(_snmp_switch_topology, target, community, 0.8)
            except Exception as exc:
                diagnostics.append(
                    _diagnostic(
                        "WARNING",
                        "SNMP_ERROR",
                        "SNMP sin respuesta",
                        f"{target}: {exc}",
                        (
                            "Revisa usuario, protocolos y contraseñas SNMPv3, ACL de gestión y que LLDP esté habilitado en el switch."
                            if use_v3
                            else "Comprueba comunidad SNMP (por defecto public), ACL de gestión y que LLDP esté habilitado en el switch."
                        ),
                        [target],
                    )
                )
                continue
            sw_ip = sw["switch"].get("ip") or target
            sw_name = sw["switch"].get("name") or target
            matched_sw = _match_inventory({"ip": sw_ip, "name": sw_name}, inventory)
            sw_id = add_node(
                {
                    "id": matched_sw["id"] if matched_sw else f"switch:{sw_ip}",
                    "name": sw_name,
                    "ip": sw_ip,
                    "kind": "switch",
                    "source": "snmp",
                    "sys_desc": sw["switch"].get("description", ""),
                    "in_project": bool(matched_sw),
                    "matched_device_id": matched_sw["id"] if matched_sw else None,
                    "category": matched_sw.get("category") if matched_sw else "switch",
                }
            )
            for nb in sw["neighbors"]:
                nb_name = nb.get("sys_name") or nb.get("chassis_id") or "Vecino LLDP"
                nb_ip = nb.get("mgmt_ip", "")
                nb_id_raw = "peer:" + (
                    _norm_name(nb.get("chassis_id", "")) or _norm_name(nb_name) or _norm_name(nb.get("port_id", "")) or "snmp"
                )
                matched_nb = _match_inventory(
                    {"ip": nb_ip, "name": nb_name, "mac": nb.get("chassis_id", "") if ":" in nb.get("chassis_id", "") else ""},
                    inventory,
                )
                nb_id = add_node(
                    {
                        "id": matched_nb["id"] if matched_nb else nb_id_raw,
                        "name": nb_name,
                        "ip": nb_ip,
                        "kind": "device",
                        "source": "snmp",
                        "sys_desc": nb.get("sys_desc", ""),
                        "in_project": bool(matched_nb),
                        "matched_device_id": matched_nb["id"] if matched_nb else None,
                        "category": matched_nb.get("category") if matched_nb else "",
                    }
                )
                add_link(
                    {
                        "local_node": sw_id,
                        "local_port": nb.get("local_port", ""),
                        "local_port_desc": nb.get("local_port_desc", ""),
                        "remote_node": nb_id,
                        "remote_port": nb.get("port_id", ""),
                        "remote_port_desc": nb.get("port_desc", ""),
                        "discovered_by": "snmp",
                    }
                )
        if not targets:
            diagnostics.append(
                _diagnostic(
                    "INFO",
                    "NO_SNMP_TARGETS",
                    "Sin switches SNMP configurados",
                    "No se indicaron IPs SNMP y el proyecto no tiene dispositivos de categoría switch.",
                    "Añade la IP del switch en el campo SNMP o registra el switch en Dispositivos IP.",
                )
            )

    # Compare inventory with discovered nodes.
    discovered_ips = {n.get("ip") for n in nodes if n.get("ip") and n.get("kind") != "local"}
    discovered_names = {_norm_name(n.get("name", "")) for n in nodes if n.get("name")}
    for item in inventory:
        seen = item["ip"] in discovered_ips or _norm_name(item["name"]) in discovered_names or _norm_name(item["tag"]) in discovered_names
        item["seen"] = bool(seen)
    missing = [item for item in inventory if not item.get("seen")]
    unexpected = [n for n in nodes if n.get("kind") not in ("local",) and not n.get("in_project")]

    if missing:
        diagnostics.append(
            _diagnostic(
                "INFO",
                "NOT_SEEN_TOPOLOGY",
                "Dispositivos no visibles por LLDP/SNMP",
                f"{len(missing)} dispositivo(s) del inventario no aparecen en esta captura. "
                "Esto no implica necesariamente que estén ausentes: solo se ven los equipos que anuncian LLDP "
                "o que están conectados a un switch consultado por SNMP.",
                "Revisa que LLDP esté habilitado y que los switches de la ruta estén en la lista SNMP antes de tratarlos como ausentes.",
                [m.get("tag") or m.get("ip") or m.get("id") for m in missing][:20],
            )
        )

    if unexpected:
        diagnostics.append(
            _diagnostic(
                "WARNING",
                "UNEXPECTED_DEVICES",
                "Dispositivos no registrados en el proyecto",
                f"Se han descubierto {len(unexpected)} dispositivo(s) que no coinciden con el inventario del proyecto.",
                "Revisa si hay equipos nuevos o nombres/IPs que no coinciden; añádelos en Dispositivos IP o corrige el proyecto.",
                [n.get("name") or n.get("ip") or n["id"] for n in unexpected][:20],
            )
        )

    current = {
        "nodes": nodes,
        "links": links,
    }
    changes = _diff_snapshots(previous, current)
    result = {
        "simulated": bool(simulate),
        "source_ip": local_ip,
        "interface": interface_name,
        "local_mac": local_mac,
        "elapsed_ms": round((time.monotonic() - started) * 1000.0, 1),
        "nodes": nodes,
        "links": links,
        "inventory": inventory,
        "matched_count": sum(1 for n in nodes if n.get("in_project") and n.get("kind") != "local"),
        "unexpected_count": len(unexpected),
        "snmp_version": "3" if str(snmp_version or "2c").lower() in ("3", "v3") else "2c",
        "missing_count": len(missing),
        "missing_in_project": missing,
        "not_seen": missing,
        "missing_note": (
            "Dispositivos no visibles por LLDP/SNMP: no significa necesariamente que estén ausentes; "
            "solo se descubren equipos que anuncian LLDP o conectados a switches consultados por SNMP."
        ),
        "unexpected": unexpected,
        "changes": changes,
        "diagnostics": diagnostics,
        "scanned_at": datetime.now(timezone.utc).isoformat(),
    }
    return result
