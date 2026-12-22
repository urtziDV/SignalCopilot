import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

from app.drivers.base import (
    DriverCapabilities,
    DriverHealth,
    PLCDriver,
    SignalReading,
    SignalSpec,
)
from app.services.analog_scaling import (
    evaluate_analog_fault,
    raw_to_eng,
    raw_to_ma,
    raw_to_percent,
)

logger = logging.getLogger(__name__)

try:
    from pycomm3 import LogixDriver  # type: ignore

    HAS_PYCOMM3 = True
except ImportError:
    LogixDriver = None
    HAS_PYCOMM3 = False

BACKOFF_STEPS = (1.0, 2.0, 5.0, 10.0)


class RockwellLogixDriver(PLCDriver):
    """EtherNet/IP CIP symbolic tag driver for Rockwell ControlLogix / CompactLogix (via pycomm3)."""

    driver_type = "rockwell_logix"

    def __init__(self, host: str, slot: int = 0, port: int = 44818) -> None:
        self.host = host
        self.slot = slot
        self.port = port
        self.path = f"{host}/{slot}" if slot and slot > 0 else host
        self._client: Any = None
        self._connected = False
        self._last_error: str | None = None
        self._latency_ms: float = 0.0
        self._last_read_at: datetime | None = None
        self._signals: dict[int, SignalSpec] = {}
        self._retry_idx = 0
        self._next_retry_mono = 0.0

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            can_write_do=True,
            can_write_ao=True,
            can_simulate=False,
            supports_symbolic_tags=True,
            supports_subscriptions=False,
        )

    def is_connected(self) -> bool:
        return self._connected

    def health(self) -> DriverHealth:
        return DriverHealth(
            driver_type=self.driver_type,
            connected=self._connected,
            latency_ms=self._latency_ms,
            last_error=self._last_error,
            last_read_at=self._last_read_at,
            extra={
                "library_available": HAS_PYCOMM3,
                "host": self.host,
                "slot": self.slot,
                "port": self.port,
                "path": self.path,
            },
        )

    def sync_signals(self, signals: list[SignalSpec]) -> None:
        self._signals = {s.id: s for s in signals}

    def _connect_sync(self) -> None:
        client = LogixDriver(self.path)
        client.open()
        self._client = client

    async def connect(self) -> None:
        if not HAS_PYCOMM3:
            self._connected = False
            self._last_error = "Librería 'pycomm3' no instalada (pip install pycomm3)."
            return
        t0 = time.monotonic()
        try:
            await asyncio.to_thread(self._connect_sync)
            self._connected = True
            self._last_error = None
            self._retry_idx = 0
            self._latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        except Exception as exc:
            self._connected = False
            self._client = None
            self._last_error = f"Rockwell Logix connect error: {exc}"
            delay = BACKOFF_STEPS[min(self._retry_idx, len(BACKOFF_STEPS) - 1)]
            self._retry_idx += 1
            self._next_retry_mono = time.monotonic() + delay
            logger.warning("RockwellLogixDriver failed to connect to %s: %s", self.path, exc)

    async def disconnect(self) -> None:
        if self._client is not None:
            try:
                await asyncio.to_thread(self._client.close)
            except Exception:
                pass
        self._client = None
        self._connected = False

    def _read_all_sync(self) -> dict[int, SignalReading]:
        specs = list(self._signals.values())
        tag_names = [(s.address or s.tag).strip() for s in specs]
        results = self._client.read(*tag_names)
        if not isinstance(results, list):
            results = [results]
        now_utc = datetime.now(timezone.utc)
        readings: dict[int, SignalReading] = {}
        for spec, res in zip(specs, results):
            if res is None or getattr(res, "error", None):
                continue
            val = res.value
            if spec.io_type in ("DI", "DO"):
                bval = bool(val)
                readings[spec.id] = SignalReading(
                    signal_id=spec.id,
                    tag=spec.tag,
                    io_type=spec.io_type,
                    raw_value=1.0 if bval else 0.0,
                    bool_value=bval,
                    eng_value=None,
                    ma_value=None,
                    percent=None,
                    fault=None,
                    timestamp=now_utc,
                )
            else:
                raw = float(val)
                ma = raw_to_ma(raw, spec.raw_min, spec.raw_max)
                eng = raw_to_eng(raw, spec.raw_min, spec.raw_max, spec.eng_min, spec.eng_max)
                pct = raw_to_percent(raw, spec.raw_min, spec.raw_max)
                fault = (
                    evaluate_analog_fault(raw, ma, spec.raw_min, spec.raw_max, spec.wire_break_ma)
                    if spec.io_type == "AI"
                    else None
                )
                readings[spec.id] = SignalReading(
                    signal_id=spec.id,
                    tag=spec.tag,
                    io_type=spec.io_type,
                    raw_value=raw,
                    bool_value=None,
                    eng_value=eng,
                    ma_value=ma,
                    percent=pct,
                    fault=fault,
                    timestamp=now_utc,
                )
        return readings

    async def read_all(self) -> dict[int, SignalReading]:
        if not self._connected:
            if time.monotonic() < self._next_retry_mono:
                return {}
            await self.connect()
            if not self._connected:
                return {}
        if not self._signals or self._client is None:
            return {}
        t0 = time.monotonic()
        try:
            readings = await asyncio.to_thread(self._read_all_sync)
            self._latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
            self._last_read_at = datetime.now(timezone.utc)
            self._last_error = None
            return readings
        except Exception as exc:
            self._connected = False
            self._last_error = f"Logix read error: {exc}"
            delay = BACKOFF_STEPS[min(self._retry_idx, len(BACKOFF_STEPS) - 1)]
            self._retry_idx += 1
            self._next_retry_mono = time.monotonic() + delay
            return {}

    async def write_signal(self, signal_id: int, value: bool | float) -> None:
        spec = self._signals.get(signal_id)
        if spec is None:
            raise KeyError(f"Unknown signal_id={signal_id}")
        if not self._connected or self._client is None:
            raise RuntimeError(self._last_error or "Rockwell Logix no conectado")
        tag = (spec.address or spec.tag).strip()
        payload = (
            bool(value)
            if spec.io_type in ("DI", "DO")
            else int(round(float(value)))
            if spec.data_type in ("INT", "WORD")
            else float(value)
        )
        await asyncio.to_thread(self._client.write, (tag, payload))
