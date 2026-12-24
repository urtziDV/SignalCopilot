from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import Actuator, DriveAsset, Project, Signal
from app.drivers.opcua_driver import OpcUaDriver, build_opcua_node_id, to_node_id
from app.drivers.registry import registry
from app.services.opcua_access import get_opcua_client
from app.services.plc_refs import infer_signal_plc_ref

router = APIRouter(prefix="/api/projects/{project_id}/opcua", tags=["opcua"])


async def _ensure_project(db: AsyncSession, project_id: int) -> Project:
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return proj


def _build_virtual_tree(
    signals: list[Signal],
    actuators: list[Actuator],
    drives: list[DriveAsset],
    readings: dict[int, Any],
    vendor: str,
    node_id: str,
) -> dict[str, Any]:
    """Build a realistic OPC UA browse response from project assets when offline/simulated."""
    root_id = node_id or "i=85"

    def _sig_node(s: Signal) -> dict[str, Any]:
        r = readings.get(s.id)
        val: Any = None
        if r is not None:
            val = r.eng_value if s.io_type in ("AI", "AO") else r.bool_value
        plc_ref = infer_signal_plc_ref(s.tag, s.plc_ref)
        nid = build_opcua_node_id(s, vendor) if (s.address or "").startswith("ns=") else f'ns=3;s="{s.tag}"'
        return {
            "node_id": nid,
            "browse_name": s.tag,
            "display_name": s.description or s.tag,
            "node_class": "Variable",
            "data_type": s.data_type or ("REAL" if s.io_type in ("AI", "AO") else "BOOL"),
            "has_children": False,
            "value": val,
            "signal_id": s.id,
            "plc_ref": plc_ref,
        }

    if root_id == "i=85":
        return {
            "node_id": "i=85",
            "simulated": True,
            "nodes": [
                {
                    "node_id": 'ns=3;s="PLC"',
                    "browse_name": "PLC",
                    "display_name": "DataBlocks / Global Tags (PLC)",
                    "node_class": "Object",
                    "data_type": "Folder",
                    "has_children": True,
                    "value": None,
                },
                {
                    "node_id": "i=2253",
                    "browse_name": "Server",
                    "display_name": "OPC UA Server Diagnostics",
                    "node_class": "Object",
                    "data_type": "Folder",
                    "has_children": False,
                    "value": None,
                },
            ],
        }

    if root_id == 'ns=3;s="PLC"':
        groups = [
            ('ns=3;s="PLC"."IN"', "IN", f"Entradas Digitales DI ({sum(1 for s in signals if s.io_type == 'DI')})"),
            ('ns=3;s="PLC"."OUT"', "OUT", f"Salidas Digitales DO ({sum(1 for s in signals if s.io_type == 'DO')})"),
            ('ns=3;s="PLC"."AI"', "AI", f"Entradas Analógicas AI ({sum(1 for s in signals if s.io_type == 'AI')})"),
            ('ns=3;s="PLC"."AO"', "AO", f"Salidas Analógicas AO ({sum(1 for s in signals if s.io_type == 'AO')})"),
            ('ns=3;s="PLC"."MOT"', "MOT", f"Motores / Variadores / Servos ({len(drives)})"),
            ('ns=3;s="PLC"."EV"', "EV", f"Accionamientos / EV ({len(actuators)})"),
        ]
        return {
            "node_id": root_id,
            "simulated": True,
            "nodes": [
                {
                    "node_id": nid,
                    "browse_name": bn,
                    "display_name": dn,
                    "node_class": "Object",
                    "data_type": "Folder",
                    "has_children": True,
                    "value": None,
                }
                for nid, bn, dn in groups
            ],
        }

    io_map = {
        'ns=3;s="PLC"."IN"': "DI",
        'ns=3;s="PLC"."OUT"': "DO",
        'ns=3;s="PLC"."AI"': "AI",
        'ns=3;s="PLC"."AO"': "AO",
    }
    if root_id in io_map:
        target_io = io_map[root_id]
        nodes = [_sig_node(s) for s in signals if s.io_type == target_io]
        return {"node_id": root_id, "simulated": True, "nodes": nodes}

    if root_id == 'ns=3;s="PLC"."MOT"':
        nodes = [
            {
                "node_id": f'ns=3;s="PLC"."MOT"[{idx + 1}]."{d.tag}"',
                "browse_name": d.tag,
                "display_name": d.name or d.tag,
                "node_class": "Variable",
                "data_type": "UDT_Motor",
                "has_children": False,
                "value": d.rotation_status or d.commissioning_status,
                "plc_ref": d.plc_ref or f"PLC.MOT[{idx + 1}]",
            }
            for idx, d in enumerate(drives)
        ]
        return {"node_id": root_id, "simulated": True, "nodes": nodes}

    if root_id == 'ns=3;s="PLC"."EV"':
        nodes = [
            {
                "node_id": f'ns=3;s="PLC"."EV"[{idx + 1}]."{a.name}"',
                "browse_name": a.name,
                "display_name": a.name,
                "node_class": "Variable",
                "data_type": "UDT_Valve",
                "has_children": False,
                "value": a.last_result,
                "plc_ref": a.plc_ref or f"PLC.EV[{idx + 1}]",
            }
            for idx, a in enumerate(actuators)
        ]
        return {"node_id": root_id, "simulated": True, "nodes": nodes}

    return {"node_id": root_id, "simulated": True, "nodes": []}


async def _browse_live_nodes(client: Any, node_id: str, limit: int = 200) -> list[dict[str, Any]]:
    target_id = (node_id or "i=85").strip()
    parent = client.get_node(to_node_id(target_id))
    children = await parent.get_children()
    nodes: list[dict[str, Any]] = []
    for ch in children[:limit]:
        try:
            bname = await ch.read_browse_name()
            dname = await ch.read_display_name()
            nclass = await ch.read_node_class()
            nid_str = ch.nodeid.to_string()
            is_var = str(nclass).endswith("Variable")
            val: Any = None
            dtype = "Folder"
            has_children = not is_var
            if is_var:
                try:
                    raw_val = await ch.read_value()
                    val = raw_val if isinstance(raw_val, (bool, int, float, str)) else str(raw_val)
                except Exception:
                    val = None
                try:
                    dt = await ch.read_data_type_as_variant_type()
                    dtype = str(dt).split(".")[-1]
                except Exception:
                    dtype = "Variant"
            nodes.append(
                {
                    "node_id": nid_str,
                    "browse_name": bname.Name if bname else nid_str,
                    "display_name": dname.Text if dname and dname.Text else (bname.Name if bname else nid_str),
                    "node_class": "Variable" if is_var else "Object",
                    "data_type": dtype,
                    "has_children": has_children,
                    "value": val,
                }
            )
        except Exception:
            continue
    return nodes


@router.get("/browse")
async def browse_opcua_nodes(
    project_id: int,
    node_id: str = Query(default="i=85"),
    simulate: bool = Query(default=False),
    allow_shadow: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _ensure_project(db, project_id)
    rt = await registry.ensure_runtime(project_id, db)
    target_id = (node_id or "i=85").strip()

    # Real live OPC UA browse when connected to an OpcUaDriver, or through the
    # dedicated OPC UA connection (e.g. when the main driver is Siemens S7).
    if not simulate:
        client = None
        if isinstance(rt.driver, OpcUaDriver) and rt.driver.is_connected() and rt.driver._client is not None:
            client = rt.driver._client
        elif allow_shadow:
            client, _dedicated, error = await get_opcua_client(db, project_id)
            if client is None:
                raise HTTPException(status_code=502, detail=error or "OPC UA no disponible.")
        if client is not None:
            try:
                nodes = await _browse_live_nodes(client, target_id)
                return {"node_id": target_id, "simulated": False, "nodes": nodes}
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"Error navegando OPC UA ({target_id}): {exc}") from exc

    # Simulated / offline virtual OPC UA tree backed by project signals
    signals = list(
        (await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.io_type, Signal.address, Signal.tag)))
        .scalars()
        .all()
    )
    actuators = list(
        (await db.execute(select(Actuator).where(Actuator.project_id == project_id).order_by(Actuator.id)))
        .scalars()
        .all()
    )
    drives = list(
        (await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.drive_category, DriveAsset.tag)))
        .scalars()
        .all()
    )
    readings, _ = await rt.polling.poll_once()
    vendor = signals[0].plc_vendor if signals else "siemens"
    return _build_virtual_tree(signals, actuators, drives, readings, vendor, node_id or "i=85")
