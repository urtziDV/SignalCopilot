"""Read-only viewer for PLC.IN2[X].ON values over OPC UA."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import Project
from app.drivers.opcua_driver import to_node_id
from app.services.opcua_access import build_plc_node_id, get_opcua_client

router = APIRouter(prefix="/api", tags=["plc-in2"])


@router.get("/projects/{project_id}/plc-in2/values")
async def read_plc_in2_values(
    project_id: int,
    start: int = Query(default=1, ge=0, le=9999),
    end: int = Query(default=248, ge=0, le=9999),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return PLC.IN2[start..end].ON as booleans; null means the value was not readable."""
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    if end < start:
        raise HTTPException(status_code=400, detail="El rango IN2 es inválido (fin < inicio).")
    if end - start > 1000:
        raise HTTPException(status_code=400, detail="Rango IN2 demasiado grande (máximo 1000 elementos).")

    indices = list(range(start, end + 1))
    values: dict[int, bool | None] = {idx: None for idx in indices}
    client, _dedicated, connection_error = await get_opcua_client(db, project_id)
    read_error: str | None = None

    if client is not None and indices:
        nodes: list[tuple[int, Any]] = []
        for idx in indices:
            node_id = build_plc_node_id("PLC", f"IN2[{idx}].ON")
            try:
                nodes.append((idx, client.get_node(to_node_id(node_id))))
            except Exception as exc:
                read_error = str(exc)
        try:
            raw = await client.read_values([node for _idx, node in nodes])
            for (idx, _node), value in zip(nodes, raw):
                values[idx] = bool(value) if value is not None else None
            read_error = None
        except Exception:
            read_error = None
            for idx, node in nodes:
                try:
                    value = await node.read_value()
                    values[idx] = bool(value) if value is not None else None
                except Exception as exc:
                    read_error = str(exc)

    return {
        "start": start,
        "end": end,
        "opcua_connected": client is not None,
        "error": connection_error or read_error,
        "values": [{"index": idx, "value": values[idx]} for idx in indices],
    }
