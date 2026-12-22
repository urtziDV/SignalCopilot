import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.drivers.base import PLCDriver

logger = logging.getLogger(__name__)


@dataclass
class DOLease:
    project_id: int
    signal_id: int
    mode: str  # "pulse" | "hold"
    owner_client_id: str
    expires_at: float
    duration_sec: float


DriverResolver = Callable[[int], PLCDriver | None]
AllDOIdsResolver = Callable[[int], list[int]]
StateCallback = Callable[[int, list[dict[str, Any]]], Awaitable[None]]


class SafetyWatchdog:
    """Backend deadman/lease watchdog ensuring no DO stays forced if a browser disconnects."""

    def __init__(
        self,
        driver_resolver: DriverResolver,
        all_do_ids_resolver: AllDOIdsResolver | None = None,
        on_state_change: StateCallback | None = None,
        tick_ms: int | None = None,
    ) -> None:
        self._resolve_driver = driver_resolver
        self._resolve_all_do_ids = all_do_ids_resolver
        self._on_state_change = on_state_change
        self._tick_sec = (tick_ms or settings.WATCHDOG_TICK_MS) / 1000.0
        self._leases: dict[tuple[int, int], DOLease] = {}
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop(), name="safety-watchdog")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        # Safety: reset all active leases on shutdown.
        async with self._lock:
            keys = list(self._leases.keys())
            for project_id, signal_id in keys:
                await self._safe_write_false(project_id, signal_id)
            self._leases.clear()

    async def _safe_write_false(self, project_id: int, signal_id: int) -> None:
        driver = self._resolve_driver(project_id)
        if driver is not None and driver.is_connected():
            try:
                await driver.write_signal(signal_id, False)
            except Exception as exc:
                logger.warning("Failed to reset DO %s on project %s: %s", signal_id, project_id, exc)

    def get_active_leases(self, project_id: int) -> list[dict[str, Any]]:
        now = time.monotonic()
        items: list[dict[str, Any]] = []
        for (pid, sid), lease in self._leases.items():
            if pid != project_id:
                continue
            remaining_ms = max(0.0, (lease.expires_at - now) * 1000.0)
            items.append(
                {
                    "signal_id": sid,
                    "mode": lease.mode,
                    "owner_client_id": lease.owner_client_id,
                    "remaining_ms": round(remaining_ms, 0),
                    "duration_ms": round(lease.duration_sec * 1000.0, 0),
                }
            )
        return items

    async def _notify(self, project_id: int) -> None:
        if self._on_state_change is not None:
            await self._on_state_change(project_id, self.get_active_leases(project_id))

    async def trigger_pulse(
        self,
        project_id: int,
        signal_id: int,
        duration_sec: float | None = None,
        owner_client_id: str = "rest",
    ) -> dict[str, Any]:
        dur = duration_sec if duration_sec is not None else settings.DO_DEFAULT_PULSE_SEC
        dur = max(0.1, min(float(dur), settings.DO_MAX_PULSE_SEC))
        driver = self._resolve_driver(project_id)
        if driver is None or not driver.is_connected():
            raise RuntimeError("PLC driver not connected")

        async with self._lock:
            await driver.write_signal(signal_id, True)
            self._leases[(project_id, signal_id)] = DOLease(
                project_id=project_id,
                signal_id=signal_id,
                mode="pulse",
                owner_client_id=owner_client_id,
                expires_at=time.monotonic() + dur,
                duration_sec=dur,
            )
        await self._notify(project_id)
        return {"signal_id": signal_id, "mode": "pulse", "duration_sec": dur, "active": True}

    async def start_or_renew_hold(
        self,
        project_id: int,
        signal_id: int,
        client_id: str,
        timeout_ms: int | None = None,
    ) -> dict[str, Any]:
        dur_sec = (timeout_ms or settings.DO_DEADMAN_TIMEOUT_MS) / 1000.0
        driver = self._resolve_driver(project_id)
        if driver is None or not driver.is_connected():
            raise RuntimeError("PLC driver not connected")

        async with self._lock:
            await driver.write_signal(signal_id, True)
            self._leases[(project_id, signal_id)] = DOLease(
                project_id=project_id,
                signal_id=signal_id,
                mode="hold",
                owner_client_id=client_id,
                expires_at=time.monotonic() + dur_sec,
                duration_sec=dur_sec,
            )
        await self._notify(project_id)
        return {"signal_id": signal_id, "mode": "hold", "timeout_ms": round(dur_sec * 1000), "active": True}

    async def release_hold(self, project_id: int, signal_id: int) -> None:
        async with self._lock:
            self._leases.pop((project_id, signal_id), None)
            await self._safe_write_false(project_id, signal_id)
        await self._notify(project_id)

    async def on_client_disconnect(self, project_id: int, client_id: str) -> list[int]:
        released: list[int] = []
        async with self._lock:
            to_release = [
                (pid, sid)
                for (pid, sid), lease in self._leases.items()
                if pid == project_id and lease.mode == "hold" and lease.owner_client_id == client_id
            ]
            for pid, sid in to_release:
                self._leases.pop((pid, sid), None)
                await self._safe_write_false(pid, sid)
                released.append(sid)
        if released:
            await self._notify(project_id)
        return released

    async def stop_all_do(self, project_id: int, extra_do_ids: list[int] | None = None) -> list[int]:
        target_ids: set[int] = set(extra_do_ids or [])
        if self._resolve_all_do_ids is not None:
            target_ids.update(self._resolve_all_do_ids(project_id))

        async with self._lock:
            for (pid, sid) in list(self._leases.keys()):
                if pid == project_id:
                    target_ids.add(sid)
                    self._leases.pop((pid, sid), None)
            for sid in sorted(target_ids):
                await self._safe_write_false(project_id, sid)
        await self._notify(project_id)
        return sorted(target_ids)

    async def expire_due(self) -> list[tuple[int, int]]:
        """Expire overdue leases immediately (also callable directly in tests)."""
        now = time.monotonic()
        expired: list[tuple[int, int]] = []
        affected_projects: set[int] = set()
        async with self._lock:
            for key, lease in list(self._leases.items()):
                if now >= lease.expires_at:
                    self._leases.pop(key, None)
                    expired.append(key)
                    affected_projects.add(key[0])
                    await self._safe_write_false(key[0], key[1])
        for pid in affected_projects:
            await self._notify(pid)
        return expired

    async def _run_loop(self) -> None:
        while self._running:
            try:
                await self.expire_due()
            except Exception as exc:
                logger.exception("SafetyWatchdog loop error: %s", exc)
            await asyncio.sleep(self._tick_sec)
