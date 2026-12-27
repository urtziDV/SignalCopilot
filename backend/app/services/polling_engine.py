import asyncio
import json
import logging
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket

from app.config import settings
from app.drivers.base import PLCDriver, SignalReading
from app.services.chattering_alerts import record_chattering_detection

logger = logging.getLogger(__name__)


class PollingEngine:
    """Polls a project's PLCDriver, detects DI edges/chattering hints, and broadcasts over WS."""

    def __init__(self, project_id: int, driver: PLCDriver, poll_interval_ms: int | None = None) -> None:
        self.project_id = project_id
        self.driver = driver
        self.poll_interval_sec = (poll_interval_ms or settings.POLL_INTERVAL_MS) / 1000.0
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self._subscribers: dict[str, WebSocket] = {}
        self._last_di: dict[int, bool] = {}
        self._di_toggle_times: dict[int, deque[float]] = {}
        self._last_readings: dict[int, SignalReading] = {}
        self._last_chatter_alert_check = 0.0
        # Optional OpcUaPlcStateMonitor providing PLC.IN[n].ON / PLC.OUT[n] per signal.
        self.shadow: Any = None

    @property
    def last_readings(self) -> dict[int, SignalReading]:
        return self._last_readings

    def add_subscriber(self, client_id: str, ws: WebSocket) -> None:
        self._subscribers[client_id] = ws

    def remove_subscriber(self, client_id: str) -> None:
        self._subscribers.pop(client_id, None)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(), name=f"poll-project-{self.project_id}")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def broadcast(self, payload: dict[str, Any]) -> None:
        if not self._subscribers:
            return
        text = json.dumps(payload, default=str)
        dead: list[str] = []
        for client_id, ws in list(self._subscribers.items()):
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(client_id)
        for cid in dead:
            self._subscribers.pop(cid, None)

    def _record_toggle_and_check_chatter(self, signal_id: int, now_mono: float) -> int:
        dq = self._di_toggle_times.setdefault(signal_id, deque(maxlen=120))
        dq.append(now_mono)
        cutoff = now_mono - 10.0
        while dq and dq[0] < cutoff:
            dq.popleft()
        return sum(1 for ts in dq if ts >= now_mono - 3.0)

    def get_chattering_report(self, window_sec: float = 5.0, min_toggles: int = 4) -> list[dict[str, Any]]:
        now_mono = time.monotonic()
        cutoff = now_mono - max(1.0, window_sec)
        items: list[dict[str, Any]] = []
        for sid, dq in list(self._di_toggle_times.items()):
            while dq and dq[0] < now_mono - 10.0:
                dq.popleft()
            recent = [ts for ts in dq if ts >= cutoff]
            count = len(recent)
            if count >= min_toggles:
                hz = round(count / (2.0 * max(1.0, window_sec)), 2)
                severity = "CRITICAL" if count >= 12 else "WARNING"
                reading = self._last_readings.get(sid)
                items.append(
                    {
                        "signal_id": sid,
                        "tag": reading.tag if reading else str(sid),
                        "toggles": count,
                        "window_sec": window_sec,
                        "hz": hz,
                        "severity": severity,
                    }
                )
        items.sort(key=lambda x: x["toggles"], reverse=True)
        return items

    async def poll_once(self) -> tuple[dict[int, SignalReading], list[dict[str, Any]]]:
        readings = await self.driver.read_all()
        now_mono = time.monotonic()
        edges: list[dict[str, Any]] = []

        # Attach the PLC-program variable state read by the auxiliary OPC UA monitor.
        shadow = self.shadow
        if shadow is not None:
            plc_state = shadow.values
            if plc_state:
                for sid, reading in readings.items():
                    if reading.io_type in ("DI", "DO"):
                        value = plc_state.get(sid)
                        if value is not None:
                            reading.plc_bool_value = value

        for sid, reading in readings.items():
            if reading.io_type == "DI" and reading.bool_value is not None:
                prev = self._last_di.get(sid)
                curr = reading.bool_value
                if prev is not None and prev != curr:
                    toggle_count_3s = self._record_toggle_and_check_chatter(sid, now_mono)
                    edges.append(
                        {
                            "signal_id": sid,
                            "tag": reading.tag,
                            "edge": "RISING" if curr else "FALLING",
                            "from_value": prev,
                            "to_value": curr,
                            "toggles_3s": toggle_count_3s,
                            "chattering_hint": toggle_count_3s >= 6,
                            "timestamp": reading.timestamp.isoformat(),
                        }
                    )
                self._last_di[sid] = curr

        # Prune removed signal IDs
        valid_ids = set(readings.keys())
        self._last_di = {k: v for k, v in self._last_di.items() if k in valid_ids}
        self._last_readings = readings

        # Keep rebotes registered even after the detection window passes. This runs
        # in the background so an alert is not lost when nobody has the diagnostics
        # view open. At most one persistence pass per second.
        if now_mono - self._last_chatter_alert_check >= 1.0:
            self._last_chatter_alert_check = now_mono
            for item in self.get_chattering_report(window_sec=5.0, min_toggles=4):
                try:
                    await record_chattering_detection(
                        self.project_id,
                        int(item["signal_id"]),
                        str(item["tag"]),
                        int(item["toggles"]),
                        float(item["hz"]),
                        str(item["severity"]),
                    )
                except Exception:
                    logger.exception("No se pudo registrar el aviso de rebote del proyecto %s", self.project_id)

        return readings, edges

    async def _loop(self) -> None:
        while self._running:
            t0 = time.monotonic()
            try:
                # Always call read_all(): drivers own their reconnect/backoff logic. Guarding
                # on is_connected() here prevented a driver that failed its first connect
                # from ever retrying, so the app received no readings at all.
                readings, edges = await self.poll_once()
                if self._subscribers:
                    await self.broadcast(
                        {
                            "type": "values",
                            "project_id": self.project_id,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "values": {str(sid): r.to_dict() for sid, r in readings.items()},
                        }
                    )
                    for edge in edges:
                        await self.broadcast(
                            {
                                "type": "di_edge",
                                "project_id": self.project_id,
                                "edge": edge,
                            }
                        )
            except Exception as exc:
                logger.warning("Polling error for project %s: %s", self.project_id, exc)
            elapsed = time.monotonic() - t0
            await asyncio.sleep(max(0.01, self.poll_interval_sec - elapsed))
