"""Live reader for robot variables mapped by the technician (OPC UA / CIP / mock).

Connections are kept open per robot (session cache) so the 1-2 s UI polling does
not open a new OPC UA/CIP session on every request.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timezone
from typing import Any

try:
    from asyncua import Client as OpcUaClient, ua  # type: ignore

    HAS_ASYNCUA = True
except ImportError:  # pragma: no cover
    OpcUaClient = None
    ua = None
    HAS_ASYNCUA = False

try:
    from pycomm3 import LogixDriver  # type: ignore

    HAS_PYCOMM3 = True
except ImportError:  # pragma: no cover
    LogixDriver = None
    HAS_PYCOMM3 = False

_ROLE_MOCK_VALUES: dict[str, Any] = {
    "state": "AUTO",
    "program": "P100",
    "error": False,
    "servo_on": True,
    "sync": True,
    "cycle_time": 12.34,
}

# robot_id -> {"kind": "opcua"|"cip", "key": str, "client": ...}
_SESSIONS: dict[int, dict[str, Any]] = {}
_CIP_LOCK = threading.Lock()


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return "0x" + bytes(value).hex()
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return str(value)


def _opcua_node_id(address: str):
    addr = (address or "").strip()
    if not addr:
        return None
    if addr.startswith("ns="):
        return ua.NodeId.from_string(addr)
    if addr.startswith(("s=", "i=")):
        return ua.NodeId.from_string("ns=2;" + addr)
    safe = addr.replace('"', '\\"')
    return ua.NodeId.from_string(f'ns=2;s="{safe}"')


def _mock_value(variable: dict[str, Any]) -> Any:
    role = (variable.get("role") or "").lower()
    if role in _ROLE_MOCK_VALUES:
        return _ROLE_MOCK_VALUES[role]
    direction = (variable.get("io_direction") or "").upper()
    if direction in ("AI", "AO"):
        return 42
    if direction in ("DI", "DO", "RI", "RO", "UI", "UO", "GI", "GO"):
        return False
    if role == "io":
        return False
    return None


async def close_robot_session(robot_id: int) -> None:
    entry = _SESSIONS.pop(robot_id, None)
    if not entry:
        return
    client = entry.get("client")
    if entry.get("kind") == "opcua" and client is not None:
        try:
            await client.disconnect()
        except Exception:
            pass
    elif entry.get("kind") == "cip" and client is not None:
        try:
            await asyncio.to_thread(client.close)
        except Exception:
            pass


async def close_all_robot_sessions() -> None:
    for rid in list(_SESSIONS.keys()):
        await close_robot_session(rid)


def _opcua_signature(robot: Any) -> str:
    endpoint = (robot.endpoint_url or "").strip() or f"opc.tcp://{robot.host}:{robot.port or 4840}"
    return f"opcua|{endpoint}|{robot.username or ''}|{robot.password or ''}"


async def _get_opcua_client(robot: Any):
    key = _opcua_signature(robot)
    entry = _SESSIONS.get(robot.id)
    if entry and entry.get("kind") == "opcua" and entry.get("key") == key and entry.get("client") is not None:
        return entry["client"]
    await close_robot_session(robot.id)
    endpoint = (robot.endpoint_url or "").strip() or f"opc.tcp://{robot.host}:{robot.port or 4840}"
    client = OpcUaClient(url=endpoint, timeout=5.0)
    if robot.username:
        client.set_user(robot.username)
        client.set_password(robot.password or "")
    await client.connect()
    _SESSIONS[robot.id] = {"kind": "opcua", "key": key, "client": client}
    return client


async def _read_opcua(robot: Any, variables: list[dict[str, Any]]) -> dict[str, Any]:
    if not HAS_ASYNCUA:
        return {"connected": False, "error": "Librería 'asyncua' no instalada.", "values": {}}
    last_error = ""
    for attempt in range(2):
        try:
            client = await _get_opcua_client(robot)
            values: dict[str, Any] = {}
            errors: list[str] = []
            nodes: list[tuple[int, Any]] = []
            for idx, var in enumerate(variables):
                try:
                    nid = _opcua_node_id(str(var.get("address") or ""))
                    if nid is None:
                        continue
                    nodes.append((idx, client.get_node(nid)))
                except Exception as exc:
                    errors.append(f"{var.get('name') or idx}: {exc}")
            for start in range(0, len(nodes), 100):
                chunk = nodes[start : start + 100]
                try:
                    res = await client.read_values([n for _i, n in chunk])
                    for (idx, _node), val in zip(chunk, res):
                        values[str(idx)] = _json_safe(val)
                    continue
                except Exception as batch_exc:
                    errors.append(str(batch_exc))
                for idx, node in chunk:
                    try:
                        values[str(idx)] = _json_safe(await node.read_value())
                    except Exception as exc:
                        errors.append(f"{variables[idx].get('name') or idx}: {exc}")
            if errors and not values and attempt == 0:
                # Session may have dropped: reconnect once with a clean client.
                last_error = errors[0]
                await close_robot_session(robot.id)
                continue
            return {
                "connected": True,
                "error": "; ".join(errors[:3]) if errors and not values else None,
                "values": values,
            }
        except Exception as exc:
            last_error = str(exc)
            await close_robot_session(robot.id)
            if attempt == 0:
                continue
    return {"connected": False, "error": f"OPC UA connect/read error: {last_error}", "values": {}}


def _cip_key(robot: Any) -> str:
    return f"cip|{robot.host}|{robot.port or 44818}"


def _cip_read_sync(robot: Any, tags: list[str]) -> tuple[dict[int, Any], str | None, bool]:
    """Return (values_by_tag_position, error, need_reconnect)."""
    if not HAS_PYCOMM3:
        return {}, "Librería 'pycomm3' no instalada.", False
    key = _cip_key(robot)
    entry = _SESSIONS.get(robot.id)
    if not entry or entry.get("kind") != "cip" or entry.get("key") != key or entry.get("client") is None:
        if entry and entry.get("kind") == "cip" and entry.get("client") is not None:
            try:
                entry["client"].close()
            except Exception:
                pass
        client = LogixDriver(f"{robot.host}:{int(robot.port or 44818)}")
        client.open()
        if not tags:
            _SESSIONS[robot.id] = {"kind": "cip", "key": key, "client": client}
            return {}, None, False
        results = client.read(*tags)
        if not isinstance(results, list):
            results = [results]
        _SESSIONS[robot.id] = {"kind": "cip", "key": key, "client": client}
    else:
        if not tags:
            return {}, None, False
        results = entry["client"].read(*tags)
        if not isinstance(results, list):
            results = [results]
    out: dict[int, Any] = {}
    for idx, res in enumerate(results):
        if res is None or getattr(res, "error", None):
            continue
        out[idx] = _json_safe(getattr(res, "value", None))
    return out, None, False


def _cip_drop(robot_id: int) -> None:
    entry = _SESSIONS.pop(robot_id, None)
    if entry and entry.get("kind") == "cip" and entry.get("client") is not None:
        try:
            entry["client"].close()
        except Exception:
            pass


async def _read_cip(robot: Any, variables: list[dict[str, Any]]) -> dict[str, Any]:
    host = (robot.host or "").strip()
    if not host:
        return {"connected": False, "error": "Falta la IP del robot para CIP.", "values": {}}
    tags: list[str] = []
    tag_to_index: dict[int, int] = {}
    for idx, var in enumerate(variables):
        addr = str(var.get("address") or "").strip()
        if not addr:
            continue
        tag_to_index[len(tags)] = idx
        tags.append(addr)
    if not tags:
        return {"connected": True, "error": None, "values": {}}

    def worker() -> tuple[dict[int, Any], str | None]:
        with _CIP_LOCK:
            try:
                raw, error, _reconnect = _cip_read_sync(robot, tags)
                if error:
                    return {}, error
                return raw, None
            except Exception as exc:
                _cip_drop(robot.id)
                return {}, f"CIP read error: {exc}"

    raw, error = await asyncio.to_thread(worker)
    if error and "CIP read error" in error:
        # Retry once with a fresh session.
        raw, error = await asyncio.to_thread(worker)
    values = {
        str(tag_to_index[i]): val
        for i, val in raw.items()
        if i in tag_to_index
    }
    return {"connected": error is None, "error": error, "values": values}


async def read_robot_live(robot: Any, variables: list[dict[str, Any]]) -> dict[str, Any]:
    protocol = (robot.protocol or "opcua").strip().lower()
    read_at = datetime.now(timezone.utc).isoformat()
    if protocol == "mock":
        values = {str(i): _mock_value(v) for i, v in enumerate(variables)}
        return {
            "robot_id": robot.id,
            "protocol": protocol,
            "connected": True,
            "error": None,
            "read_at": read_at,
            "values": values,
        }
    if protocol == "opcua":
        res = await _read_opcua(robot, variables)
    elif protocol in ("omron_cip", "rockwell_logix", "cip", "ethernet_ip"):
        res = await _read_cip(robot, variables)
    else:
        res = {"connected": False, "error": f"Protocolo no soportado: {protocol}", "values": {}}
    return {
        "robot_id": robot.id,
        "protocol": protocol,
        "connected": bool(res.get("connected")),
        "error": res.get("error"),
        "read_at": read_at,
        "values": res.get("values") or {},
    }
