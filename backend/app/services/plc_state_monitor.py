"""Background OPC UA monitor for the PLC-program side of the I/O.

Signals imported from a RESUMEN sheet usually have two identities:
  * a physical address (%I1051.0 / %Q1054.0) read by the S7 driver, and
  * a PLC-program variable (PLC.IN[1].ON / PLC.OUT[1]) exposed by the PLC's
    OPC UA server.

This module keeps a lightweight OPC UA subscription for the PLC-program side so
the I/O Check can show both states side by side without slowing the S7 poll.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

from app.drivers.base import SignalSpec
from app.drivers.opcua_driver import build_opcua_node_id, to_node_id

logger = logging.getLogger(__name__)

try:
    from asyncua import Client as OpcUaClient  # type: ignore

    HAS_ASYNCUA = True
except ImportError:  # pragma: no cover - optional dependency
    OpcUaClient = None
    HAS_ASYNCUA = False


class _DataChangeHandler:
    def __init__(self, monitor: "OpcUaPlcStateMonitor") -> None:
        self.monitor = monitor

    def datachange_notification(self, node: Any, val: Any, data: Any) -> None:
        try:
            signal_id = self.monitor._node_to_signal.get(node.nodeid.to_string())
            if signal_id is not None:
                self.monitor.values[signal_id] = bool(val)
                self.monitor.last_update = datetime.now(timezone.utc)
        except Exception:  # pragma: no cover - never break the subscription
            pass

    def status_change_notification(self, status: Any) -> None:
        self.monitor.last_error = f"OPC UA estado PLC: {status}"


class OpcUaPlcStateMonitor:
    """Keeps the live boolean value of PLC.IN[n].ON / PLC.OUT[n] per signal."""

    def __init__(
        self,
        endpoint_url: str,
        vendor: str = "siemens",
        publishing_interval_ms: int = 500,
        chunk_size: int = 100,
    ) -> None:
        self.endpoint_url = endpoint_url
        self.vendor = vendor
        self.publishing_interval_ms = publishing_interval_ms
        self.chunk_size = chunk_size
        self.values: dict[int, bool] = {}
        self.last_update: datetime | None = None
        self.last_error: str | None = None
        self._targets: dict[int, str] = {}
        self._node_to_signal: dict[str, int] = {}
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self._dirty = False
        self._client: Any = None
        self._subscription: Any = None

    def sync_signals(self, specs: list[SignalSpec]) -> None:
        """Update the monitored signal set; resubscribes only when node ids change."""
        targets: dict[int, str] = {}
        for spec in specs:
            if spec.io_type not in ("DI", "DO"):
                continue
            try:
                targets[spec.id] = build_opcua_node_id(spec, self.vendor)
            except Exception:
                continue
        if targets != self._targets:
            self._targets = targets
            self._dirty = True
            if not targets:
                self.values.clear()

    async def start(self) -> None:
        if self._running:
            return
        if not HAS_ASYNCUA:
            self.last_error = "Librería 'asyncua' no instalada para leer el estado del PLC."
            return
        self._running = True
        self._task = asyncio.create_task(self._run(), name="plc-state-monitor")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
            self._task = None
        await self._cleanup()

    async def _cleanup(self) -> None:
        subscription = self._subscription
        self._subscription = None
        if subscription is not None:
            try:
                await subscription.delete()
            except Exception:
                pass
        client = self._client
        self._client = None
        if client is not None:
            try:
                await client.disconnect()
            except Exception:
                pass
        self._node_to_signal = {}

    async def _subscribe(self) -> None:
        self._client = OpcUaClient(url=self.endpoint_url, timeout=5.0)
        await self._client.connect()
        self._node_to_signal = {}
        nodes: list[Any] = []
        for signal_id, node_id in self._targets.items():
            try:
                node = self._client.get_node(to_node_id(node_id))
            except Exception:
                continue
            nodes.append(node)
            self._node_to_signal[node.nodeid.to_string()] = signal_id
        if not nodes:
            return

        handler = _DataChangeHandler(self)
        self._subscription = await self._client.create_subscription(self.publishing_interval_ms, handler)
        for start in range(0, len(nodes), self.chunk_size):
            chunk = nodes[start : start + self.chunk_size]
            try:
                await self._subscription.subscribe_data_change_many(chunk)
            except Exception:
                # Isolate a single bad node instead of losing the whole chunk.
                for node in chunk:
                    try:
                        await self._subscription.subscribe_data_change(node)
                    except Exception:
                        continue
        self.last_error = None

    async def _run(self) -> None:
        backoff = 1.0
        while self._running:
            if not self._targets:
                self._dirty = False
                await asyncio.sleep(0.5)
                continue
            try:
                self._dirty = False
                await self._subscribe()
                backoff = 1.0
                while self._running and not self._dirty:
                    await asyncio.sleep(0.25)
                await self._cleanup()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.last_error = f"OPC UA estado PLC: {exc}"
                logger.debug("PLC state monitor error: %s", exc)
                await self._cleanup()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, 10.0)
        await self._cleanup()
