"""Shared OPC UA access for browsing/reading PLC data blocks.

If the project's main driver is OPC UA we reuse its live client. Otherwise
(typically Siemens S7) we keep a separate OPC UA client to the PLC's OPC UA
server on TCP 4840, using the configured connection credentials.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.db.models import PLCConnection
from app.drivers.registry import registry

try:
    from asyncua import Client as OpcUaClient, ua  # type: ignore

    HAS_ASYNCUA = True
except Exception:  # pragma: no cover
    OpcUaClient = None
    ua = None
    HAS_ASYNCUA = False

# project_id -> {"key": endpoint|user|password, "client": asyncua.Client}
_CLIENTS: dict[int, dict[str, Any]] = {}


def opcua_endpoint_for(conn: PLCConnection | None) -> str:
    if conn is None:
        return ""
    endpoint = (conn.endpoint_url or "").strip()
    if endpoint.startswith(("opc.tcp://", "tcp://")):
        return endpoint
    host = (conn.host or "").strip()
    if not host:
        return ""
    return f"opc.tcp://{host}:{conn.port or 4840}" if conn.driver_type == "opcua" else f"opc.tcp://{host}:4840"


def build_plc_node_id(block: str, path: str = "", vendor: str = "siemens", namespace: int = 3) -> str:
    """Build a symbolic Siemens node id like ns=3;s="PLC"."IN2"[81]."ON"."""
    path = (path or "").strip().strip(".")
    if not path:
        return f'ns={namespace};s="{block}"'
    # Path segments are dot separated; array indices stay in square brackets.
    parts: list[str] = []
    current = ""
    bracket = 0
    for ch in path:
        if ch == "[":
            bracket += 1
        elif ch == "]":
            bracket = max(0, bracket - 1)
        if ch == "." and bracket == 0:
            if current:
                parts.append(current)
            current = ""
        else:
            current += ch
    if current:
        parts.append(current)
    pieces: list[str] = [f'"{block}"']
    for part in parts:
        if "[" in part:
            name, rest = part.split("[", 1)
            pieces.append(f'"{name}"[{rest}')
        else:
            pieces.append(f'"{part}"')
    return f"ns={namespace};s=" + ".".join(pieces)


async def get_opcua_client(db, project_id: int) -> tuple[Any | None, bool, str | None]:
    """Return (client, is_dedicated, error). Reuses the main OPC UA driver client when available."""
    if not HAS_ASYNCUA:
        return None, False, "Librería 'asyncua' no instalada."
    rt = await registry.ensure_runtime(project_id, db)
    driver = rt.driver
    if (
        getattr(driver, "driver_type", "") == "opcua"
        and getattr(driver, "is_connected", lambda: False)()
        and getattr(driver, "_client", None) is not None
    ):
        return driver._client, False, None

    res = await db.execute(
        select(PLCConnection).where(
            PLCConnection.project_id == project_id,
            PLCConnection.is_active.is_(True),
        )
    )
    conn = res.scalars().first()
    if conn is None or conn.driver_type == "mock":
        return None, False, "PLC sin conexión OPC UA configurada."
    endpoint = opcua_endpoint_for(conn)
    if not endpoint:
        return None, False, "Falta la IP/endpoint del PLC para conectar por OPC UA."
    key = f"{endpoint}|{conn.username or ''}|{conn.password or ''}"
    cached = _CLIENTS.get(project_id)
    if cached and cached.get("key") == key and cached.get("client") is not None:
        return cached["client"], True, None

    await close_opcua_client(project_id)
    client = OpcUaClient(url=endpoint, timeout=4.0)
    if conn.username:
        client.set_user(conn.username)
        client.set_password(conn.password or "")
    try:
        await client.connect()
    except Exception as exc:
        try:
            await client.disconnect()
        except Exception:
            pass
        return None, False, f"No se pudo conectar por OPC UA a {endpoint}: {exc}"
    _CLIENTS[project_id] = {"key": key, "client": client, "endpoint": endpoint}
    return client, True, None


async def close_opcua_client(project_id: int) -> None:
    entry = _CLIENTS.pop(project_id, None)
    if not entry:
        return
    client = entry.get("client")
    if client is not None:
        try:
            await client.disconnect()
        except Exception:
            pass


async def close_all_opcua_clients() -> None:
    for project_id in list(_CLIENTS.keys()):
        await close_opcua_client(project_id)
