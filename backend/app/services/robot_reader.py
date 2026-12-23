"""Live reader for robot variables mapped by the technician (OPC UA / CIP / mock)."""

from __future__ import annotations

import asyncio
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


async def _read_opcua(robot: Any, variables: list[dict[str, Any]]) -> dict[str, Any]:
    if not HAS_ASYNCUA:
        return {"connected": False, "error": "Librería 'asyncua' no instalada.", "values": {}}
    endpoint = (robot.endpoint_url or "").strip() or f"opc.tcp://{robot.host}:{robot.port or 4840}"
    client = OpcUaClient(url=endpoint, timeout=5.0)
    if robot.username:
        client.set_user(robot.username)
        client.set_password(robot.password or "")
    try:
        await client.connect()
    except Exception as exc:
        return {"connected": False, "error": f"OPC UA connect error: {exc}", "values": {}}

    values: dict[str, Any] = {}
    errors: list[str] = []
    try:
        nodes: list[tuple[int, Any]] = []
        for idx, var in enumerate(variables):
            try:
                nid = _opcua_node_id(str(var.get("address") or ""))
                if nid is None:
                    continue
                node = client.get_node(nid)
                nodes.append((idx, node))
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
                    val = await node.read_value()
                    values[str(idx)] = _json_safe(val)
                except Exception as exc:
                    errors.append(f"{variables[idx].get('name') or idx}: {exc}")
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
    return {
        "connected": True,
        "error": "; ".join(errors[:3]) if errors and not values else None,
        "values": values,
    }


def _read_cip_sync(host: str, tags: list[str]) -> tuple[dict[int, Any], str | None]:
    if not HAS_PYCOMM3:
        return {}, "Librería 'pycomm3' no instalada."
    client = None
    try:
        client = LogixDriver(host)
        client.open()
        if not tags:
            return {}, None
        results = client.read(*tags)
        if not isinstance(results, list):
            results = [results]
        out: dict[int, Any] = {}
        for idx, res in enumerate(results):
            if res is None:
                continue
            if getattr(res, "error", None):
                continue
            out[idx] = _json_safe(getattr(res, "value", None))
        return out, None
    except Exception as exc:
        return {}, f"CIP read error: {exc}"
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


async def _read_cip(robot: Any, variables: list[dict[str, Any]]) -> dict[str, Any]:
    host = (robot.host or "").strip()
    if not host:
        return {"connected": False, "error": "Falta la IP del robot para CIP.", "values": {}}
    index_to_var = {idx: v for idx, v in enumerate(variables)}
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
    raw, error = await asyncio.to_thread(_read_cip_sync, host, tags)
    values = {str(tag_to_index[i]): val for i, val in raw.items() if i in tag_to_index and tag_to_index[i] in index_to_var}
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
