import asyncio
import logging
import re
import struct
import time
from dataclasses import dataclass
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
    import snap7  # type: ignore
    from snap7.type import Areas  # type: ignore

    HAS_SNAP7 = True
except ImportError:
    snap7 = None
    Areas = None
    HAS_SNAP7 = False

BACKOFF_STEPS = (1.0, 2.0, 5.0, 10.0)
# Consecutive signals are read in one block request. The gap is bridged (unused bytes are
# simply ignored) up to this many bytes, which keeps a large I/O list to a handful of requests.
MERGE_GAP_BYTES = 256
MAX_CHUNK_BYTES = 400


@dataclass(slots=True)
class S7Address:
    area: str  # PE | PA | MK | DB
    db_number: int
    byte_offset: int
    bit_offset: int | None
    size: int  # bytes: 1, 2, or 4
    kind: str  # BOOL | INT | WORD | REAL


def parse_s7_address(address: str) -> S7Address:
    """Parse Siemens S7 classic addresses: %I0.0, %Q0.1, %M2.3, %IW64, PIW64, %QW66, DB1.DBX0.0, DB1.DBW2, DB1.DBD4."""
    raw = (address or "").strip().upper().lstrip("%")
    if not raw:
        raise ValueError("Dirección S7 vacía")

    # Bit addresses: I0.0, E0.0, Q0.0, A0.0, M0.0
    m_bit = re.match(r"^([IEQAM])(\d+)\.(\d+)$", raw)
    if m_bit:
        letter, byte_s, bit_s = m_bit.groups()
        area = "PE" if letter in ("I", "E") else "PA" if letter in ("Q", "A") else "MK"
        bit = int(bit_s)
        if not 0 <= bit <= 7:
            raise ValueError(f"Bit fuera de rango en dirección S7: {address}")
        return S7Address(area=area, db_number=0, byte_offset=int(byte_s), bit_offset=bit, size=1, kind="BOOL")

    # Word / DWord I/O/M: IW64, PIW64, QW64, PQW64, MW10, MD20
    m_word = re.match(r"^P?([IEQAM])([WD])(\d+)$", raw)
    if m_word:
        letter, width, byte_s = m_word.groups()
        area = "PE" if letter in ("I", "E") else "PA" if letter in ("Q", "A") else "MK"
        if width == "W":
            return S7Address(area=area, db_number=0, byte_offset=int(byte_s), bit_offset=None, size=2, kind="INT")
        return S7Address(area=area, db_number=0, byte_offset=int(byte_s), bit_offset=None, size=4, kind="REAL")

    # DB addresses: DB1.DBX0.0, DB1.DBW2, DB1.DBD4
    m_dbx = re.match(r"^DB(\d+)\.DBX(\d+)\.(\d+)$", raw)
    if m_dbx:
        db_n, byte_s, bit_s = m_dbx.groups()
        return S7Address(area="DB", db_number=int(db_n), byte_offset=int(byte_s), bit_offset=int(bit_s), size=1, kind="BOOL")

    m_dbw = re.match(r"^DB(\d+)\.DBW(\d+)$", raw)
    if m_dbw:
        db_n, byte_s = m_dbw.groups()
        return S7Address(area="DB", db_number=int(db_n), byte_offset=int(byte_s), bit_offset=None, size=2, kind="INT")

    m_dbd = re.match(r"^DB(\d+)\.DBD(\d+)$", raw)
    if m_dbd:
        db_n, byte_s = m_dbd.groups()
        return S7Address(area="DB", db_number=int(db_n), byte_offset=int(byte_s), bit_offset=None, size=4, kind="REAL")

    raise ValueError(f"Formato de dirección S7 no soportado: '{address}'")


def _snap7_area(area_code: str):
    if area_code == "PE":
        return Areas.PE
    if area_code == "PA":
        return Areas.PA
    if area_code == "MK":
        return Areas.MK
    return Areas.DB


class SiemensS7Driver(PLCDriver):
    driver_type = "siemens_s7"

    def __init__(self, host: str, rack: int = 0, slot: int = 1, port: int = 102) -> None:
        self.host = host
        self.rack = rack
        self.slot = slot
        self.port = port
        self._client: Any = None
        self._connected = False
        self._last_error: str | None = None
        self._latency_ms: float = 0.0
        self._last_read_at: datetime | None = None
        self._signals: dict[int, SignalSpec] = {}
        self._retry_idx = 0
        self._next_retry_mono = 0.0
        self._max_chunk = MAX_CHUNK_BYTES

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            can_write_do=True,
            can_write_ao=True,
            can_simulate=False,
            supports_symbolic_tags=False,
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
                "library_available": HAS_SNAP7,
                "host": self.host,
                "rack": self.rack,
                "slot": self.slot,
                "port": self.port,
            },
        )

    def sync_signals(self, signals: list[SignalSpec]) -> None:
        self._signals = {s.id: s for s in signals}

    def _connect_sync(self) -> None:
        client = snap7.client.Client()
        client.connect(self.host, self.rack, self.slot, self.port)
        self._client = client
        try:
            pdu = int(client.get_pdu_length())
            # Leave room for the S7 header; never go below one word.
            self._max_chunk = max(32, min(MAX_CHUNK_BYTES, pdu - 32))
        except Exception:
            self._max_chunk = MAX_CHUNK_BYTES

    async def connect(self) -> None:
        if not HAS_SNAP7:
            self._connected = False
            self._last_error = "Librería 'python-snap7' no instalada (pip install python-snap7)."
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
            self._last_error = f"Siemens S7 connect error: {exc}"
            delay = BACKOFF_STEPS[min(self._retry_idx, len(BACKOFF_STEPS) - 1)]
            self._retry_idx += 1
            self._next_retry_mono = time.monotonic() + delay
            logger.warning("SiemensS7Driver failed to connect to %s: %s", self.host, exc)

    async def disconnect(self) -> None:
        if self._client is not None:
            try:
                await asyncio.to_thread(self._client.disconnect)
            except Exception:
                pass
        self._client = None
        self._connected = False

    def _to_reading(self, spec: SignalSpec, addr: S7Address, data: bytes, now_utc: datetime) -> SignalReading:
        if addr.kind == "BOOL" and addr.bit_offset is not None:
            bval = bool((data[0] >> addr.bit_offset) & 1)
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
        if addr.size == 2:
            raw = float(struct.unpack(">h", data[:2])[0])
        else:
            raw = float(struct.unpack(">f", data[:4])[0])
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

    def _read_all_sync(self) -> dict[int, SignalReading]:
        now_utc = datetime.now(timezone.utc)
        readings: dict[int, SignalReading] = {}

        # Group by area/DB, then merge nearby addresses into contiguous read blocks.
        groups: dict[tuple[str, int], list[tuple[SignalSpec, S7Address]]] = {}
        for spec in self._signals.values():
            try:
                addr = parse_s7_address(spec.address)
            except ValueError:
                continue
            groups.setdefault((addr.area, addr.db_number), []).append((spec, addr))

        assert self._client is not None
        for (area, db_number), items in groups.items():
            items.sort(key=lambda pair: (pair[1].byte_offset, pair[1].size))
            spans: list[dict[str, Any]] = []
            for spec, addr in items:
                end = addr.byte_offset + addr.size
                if spans and addr.byte_offset <= spans[-1]["end"] + MERGE_GAP_BYTES:
                    spans[-1]["end"] = max(spans[-1]["end"], end)
                    spans[-1]["items"].append((spec, addr))
                else:
                    spans.append({"start": addr.byte_offset, "end": end, "items": [(spec, addr)]})

            for span in spans:
                buffer = bytearray()
                cursor = span["start"]
                while cursor < span["end"]:
                    size = min(self._max_chunk, span["end"] - cursor)
                    data = self._client.read_area(_snap7_area(area), db_number, cursor, size)
                    if len(data) != size:
                        raise RuntimeError(
                            f"Lectura S7 incompleta en {area} {cursor}+{size}: {len(data)} bytes"
                        )
                    buffer.extend(data)
                    cursor += size
                for spec, addr in span["items"]:
                    offset = addr.byte_offset - span["start"]
                    readings[spec.id] = self._to_reading(
                        spec, addr, bytes(buffer[offset : offset + addr.size]), now_utc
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
            self._last_error = f"S7 read error: {exc}"
            delay = BACKOFF_STEPS[min(self._retry_idx, len(BACKOFF_STEPS) - 1)]
            self._retry_idx += 1
            self._next_retry_mono = time.monotonic() + delay
            return {}

    def _write_sync(self, spec: SignalSpec, value: bool | float) -> None:
        addr = parse_s7_address(spec.address)
        area = _snap7_area(addr.area)
        if addr.kind == "BOOL" and addr.bit_offset is not None:
            buf = bytearray(self._client.read_area(area, addr.db_number, addr.byte_offset, 1))
            if bool(value):
                buf[0] |= 1 << addr.bit_offset
            else:
                buf[0] &= ~(1 << addr.bit_offset)
            self._client.write_area(area, addr.db_number, addr.byte_offset, bytes(buf))
        elif addr.size == 2:
            packed = struct.pack(">h", int(round(float(value))))
            self._client.write_area(area, addr.db_number, addr.byte_offset, packed)
        else:
            packed = struct.pack(">f", float(value))
            self._client.write_area(area, addr.db_number, addr.byte_offset, packed)

    async def write_signal(self, signal_id: int, value: bool | float) -> None:
        spec = self._signals.get(signal_id)
        if spec is None:
            raise KeyError(f"Unknown signal_id={signal_id}")
        if not self._connected or self._client is None:
            raise RuntimeError(self._last_error or "Siemens S7 no conectado")
        await asyncio.to_thread(self._write_sync, spec, value)
