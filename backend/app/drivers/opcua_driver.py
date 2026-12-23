import logging
import re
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
    from asyncua import Client as OpcUaClient  # type: ignore
    from asyncua import ua  # type: ignore

    HAS_ASYNCUA = True
except ImportError:
    OpcUaClient = None
    ua = None
    HAS_ASYNCUA = False

BACKOFF_STEPS = (1.0, 2.0, 5.0, 10.0)


_PLC_IN_TAG = re.compile(r"^IN0*(\d+)(?:[_\-\s].*)?$", re.IGNORECASE)
_PLC_OUT_TAG = re.compile(r"^OUT0*(\d+)(?:[_\-\s].*)?$", re.IGNORECASE)
_PLC_REF_RE = re.compile(r"PLC\.(IN|OUT)\s*\[\s*(\d+)\s*\]", re.IGNORECASE)


def to_node_id(node_id: Any) -> Any:
    """asyncua >= 3.x requires a ua.NodeId object; older versions accept strings."""
    if ua is None:
        return node_id
    if isinstance(node_id, ua.NodeId):
        return node_id
    return ua.NodeId.from_string(str(node_id))


def _siemens_io_array_node_id(spec: SignalSpec) -> str | None:
    """Siemens PLC programs like ULMA 2188 expose physical I/O as PLC.IN[n].ON / PLC.OUT[n].

    The importer keeps the physical address in ``spec.address`` (%I1051.0) and the
    channel number in the tag (IN001_...). For OPC UA that channel maps to the
    1-based element of the global DB arrays.
    """
    tag = (spec.tag or "").strip()
    ref = _PLC_REF_RE.search(spec.plc_ref or "")
    if ref:
        kind = ref.group(1).upper()
        index = int(ref.group(2))
        if kind == "IN" and spec.io_type == "DI":
            return f'ns=3;s="PLC"."IN"[{index}]."ON"'
        if kind == "OUT" and spec.io_type == "DO":
            return f'ns=3;s="PLC"."OUT"[{index}]'
    if spec.io_type == "DI":
        match = _PLC_IN_TAG.match(tag)
        if match:
            return f'ns=3;s="PLC"."IN"[{int(match.group(1))}]."ON"'
    if spec.io_type == "DO":
        match = _PLC_OUT_TAG.match(tag)
        if match:
            return f'ns=3;s="PLC"."OUT"[{int(match.group(1))}]'
    return None


def build_opcua_node_id(spec: SignalSpec, vendor: str = "siemens") -> str:
    addr = (spec.address or "").strip()
    if addr.startswith("ns="):
        return addr
    if addr.startswith("s=") or addr.startswith("i="):
        ns = 3 if vendor == "siemens" else 4
        return f"ns={ns};{addr}"
    if vendor == "siemens":
        mapped = _siemens_io_array_node_id(spec)
        if mapped:
            return mapped
        return f'ns=3;s="{spec.tag}"'
    return f"ns=4;s={addr or spec.tag}"


class OpcUaDriver(PLCDriver):
    driver_type = "opcua"

    def __init__(
        self,
        endpoint_url: str,
        vendor: str = "siemens",
        timeout_sec: float = 4.0,
        username: str = "",
        password: str = "",
    ) -> None:
        self.endpoint_url = endpoint_url or "opc.tcp://192.168.0.1:4840"
        self.vendor = vendor
        self.timeout_sec = timeout_sec
        self.username = username
        self.password = password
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
            supports_subscriptions=True,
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
                "library_available": HAS_ASYNCUA,
                "endpoint_url": self.endpoint_url,
                "vendor": self.vendor,
                "auth_mode": "username_password" if self.username else "anonymous",
                "username": self.username,
            },
        )

    def sync_signals(self, signals: list[SignalSpec]) -> None:
        self._signals = {s.id: s for s in signals}

    async def connect(self) -> None:
        if not HAS_ASYNCUA:
            self._connected = False
            self._last_error = "Librería 'asyncua' no instalada (pip install asyncua)."
            return
        t0 = time.monotonic()
        try:
            self._client = OpcUaClient(url=self.endpoint_url, timeout=self.timeout_sec)
            if self.username:
                self._client.set_user(self.username)
                self._client.set_password(self.password)
            await self._client.connect()
            self._connected = True
            self._last_error = None
            self._retry_idx = 0
            self._latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        except Exception as exc:
            self._connected = False
            self._client = None
            self._last_error = f"OPC UA connect error: {exc}"
            delay = BACKOFF_STEPS[min(self._retry_idx, len(BACKOFF_STEPS) - 1)]
            self._retry_idx += 1
            self._next_retry_mono = time.monotonic() + delay
            logger.warning("OpcUaDriver failed to connect to %s: %s", self.endpoint_url, exc)

    async def disconnect(self) -> None:
        if self._client is not None:
            try:
                await self._client.disconnect()
            except Exception:
                pass
        self._client = None
        self._connected = False

    async def _maybe_reconnect(self) -> bool:
        if self._connected:
            return True
        if time.monotonic() < self._next_retry_mono:
            return False
        await self.connect()
        return self._connected

    def _to_reading(self, spec: SignalSpec, val: Any, now_utc: datetime) -> SignalReading:
        if spec.io_type in ("DI", "DO"):
            bval = bool(val)
            return SignalReading(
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
        raw = float(val) if val is not None else spec.raw_min
        ma = raw_to_ma(raw, spec.raw_min, spec.raw_max)
        eng = raw_to_eng(raw, spec.raw_min, spec.raw_max, spec.eng_min, spec.eng_max)
        pct = raw_to_percent(raw, spec.raw_min, spec.raw_max)
        fault = (
            evaluate_analog_fault(raw, ma, spec.raw_min, spec.raw_max, spec.wire_break_ma)
            if spec.io_type == "AI"
            else None
        )
        return SignalReading(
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

    async def read_all(self) -> dict[int, SignalReading]:
        if not await self._maybe_reconnect():
            return {}
        if not self._signals or self._client is None:
            return {}

        t0 = time.monotonic()
        now_utc = datetime.now(timezone.utc)
        specs: list[SignalSpec] = []
        nodes: list[Any] = []
        for spec in self._signals.values():
            try:
                nodes.append(self._client.get_node(to_node_id(build_opcua_node_id(spec, self.vendor))))
                specs.append(spec)
            except Exception:
                # Invalid NodeId for this signal: leave it out instead of breaking the whole poll.
                continue
        if not specs:
            return {}

        readings: dict[int, SignalReading] = {}
        errors = 0
        first_batch_error: str | None = None
        chunk_size = 100
        for start in range(0, len(specs), chunk_size):
            chunk_specs = specs[start : start + chunk_size]
            chunk_nodes = nodes[start : start + chunk_size]
            try:
                values = await self._client.read_values(chunk_nodes)
                for spec, val in zip(chunk_specs, values):
                    readings[spec.id] = self._to_reading(spec, val, now_utc)
                continue
            except Exception as batch_exc:
                if first_batch_error is None:
                    first_batch_error = str(batch_exc)
            # Fallback per node so one bad signal does not blank the whole chunk.
            for spec, node in zip(chunk_specs, chunk_nodes):
                try:
                    val = await node.read_value()
                    readings[spec.id] = self._to_reading(spec, val, now_utc)
                except Exception:
                    errors += 1

        self._latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        if errors == len(specs):
            self._connected = False
            self._last_error = f"OPC UA read error: {first_batch_error or 'ningún nodo legible'}"
            delay = BACKOFF_STEPS[min(self._retry_idx, len(BACKOFF_STEPS) - 1)]
            self._retry_idx += 1
            self._next_retry_mono = time.monotonic() + delay
        else:
            self._last_read_at = now_utc
            self._last_error = (
                f"OPC UA: {errors} de {len(specs)} señales no legibles ({first_batch_error})"
                if errors
                else None
            )
        return readings

    async def write_signal(self, signal_id: int, value: bool | float) -> None:
        spec = self._signals.get(signal_id)
        if spec is None:
            raise KeyError(f"Unknown signal_id={signal_id}")
        if not self._connected or self._client is None:
            raise RuntimeError(self._last_error or "OPC UA no conectado")
        node = self._client.get_node(to_node_id(build_opcua_node_id(spec, self.vendor)))
        if spec.io_type in ("DI", "DO"):
            await node.write_value(bool(value))
        elif spec.data_type in ("INT", "WORD"):
            await node.write_value(int(round(float(value))))
        else:
            await node.write_value(float(value))
