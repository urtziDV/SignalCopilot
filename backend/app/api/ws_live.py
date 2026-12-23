import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.db.database import AsyncSessionLocal
from app.db.models import Project
from app.drivers.registry import registry

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/live/{project_id}")
async def ws_live(websocket: WebSocket, project_id: int) -> None:
    await websocket.accept()
    client_id = uuid.uuid4().hex[:12]

    async with AsyncSessionLocal() as db:
        project = await db.get(Project, project_id)
        if project is None:
            await websocket.send_text(json.dumps({"type": "error", "message": "Proyecto no encontrado"}))
            await websocket.close(code=1008)
            return
        rt = await registry.ensure_runtime(project_id, db)

    rt.polling.add_subscriber(client_id, websocket)
    try:
        mode = registry.get_connection_mode(project_id, rt.driver.driver_type)
        h = rt.driver.health()
        if mode == "disconnected":
            readings = {}
        else:
            readings, _ = await rt.polling.poll_once()
        await websocket.send_text(
            json.dumps(
                {
                    "type": "snapshot",
                    "project_id": project_id,
                    "client_id": client_id,
                    "driver_type": rt.driver.driver_type,
                    "can_simulate": False if mode == "disconnected" else rt.driver.capabilities().can_simulate,
                    "plc_connected": False if mode == "disconnected" else h.connected,
                    "plc_error": h.last_error,
                    "connection_mode": mode,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "values": {str(sid): r.to_dict() for sid, r in readings.items()},
                    "leases": registry.watchdog.get_active_leases(project_id),
                },
                default=str,
            )
        )

        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            mtype = msg.get("type")
            if mtype == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
            elif mtype == "do_hold":
                sid = msg.get("signal_id")
                if isinstance(sid, int):
                    try:
                        await registry.watchdog.start_or_renew_hold(project_id, sid, client_id)
                    except Exception as exc:
                        await websocket.send_text(json.dumps({"type": "error", "message": str(exc)}))
            elif mtype == "do_release":
                sid = msg.get("signal_id")
                if isinstance(sid, int):
                    await registry.watchdog.release_hold(project_id, sid)
            elif mtype == "stop_all_do":
                await registry.watchdog.stop_all_do(project_id)
    except WebSocketDisconnect:
        pass
    finally:
        rt.polling.remove_subscriber(client_id)
        # Safety guarantee: release any DO deadman holds owned by this client immediately.
        await registry.watchdog.on_client_disconnect(project_id, client_id)
