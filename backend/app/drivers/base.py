from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class DriverCapabilities:
    can_write_do: bool = True
    can_write_ao: bool = True
    can_simulate: bool = False
    supports_symbolic_tags: bool = True
    supports_subscriptions: bool = False


@dataclass(slots=True)
class DriverHealth:
    driver_type: str
    connected: bool
    latency_ms: float = 0.0
    last_error: str | None = None
    last_read_at: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SignalSpec:
    id: int
    tag: str
    address: str
    io_type: str  # DI|DO|AI|AO
    data_type: str  # BOOL|INT|WORD|REAL
    normal_state: str = "NO"
    plc_vendor: str = "siemens"
    plc_ref: str = ""
    raw_min: float = 0.0
    raw_max: float = 27648.0
    eng_min: float = 0.0
    eng_max: float = 100.0
    eng_unit: str = "%"
    wire_break_ma: float = 3.6


@dataclass(slots=True)
class SignalReading:
    signal_id: int
    tag: str
    io_type: str
    raw_value: float
    bool_value: bool | None
    eng_value: float | None
    ma_value: float | None
    percent: float | None
    fault: str | None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    # State of the PLC-program variable (PLC.IN[n].ON / PLC.OUT[n]) alongside the
    # physical I/O value. Filled by the registry's auxiliary OPC UA monitor.
    plc_bool_value: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal_id": self.signal_id,
            "tag": self.tag,
            "io_type": self.io_type,
            "raw_value": round(self.raw_value, 2),
            "bool_value": self.bool_value,
            "plc_bool_value": self.plc_bool_value,
            "eng_value": round(self.eng_value, 3) if self.eng_value is not None else None,
            "ma_value": round(self.ma_value, 3) if self.ma_value is not None else None,
            "percent": round(self.percent, 2) if self.percent is not None else None,
            "fault": self.fault,
            "timestamp": self.timestamp.isoformat(),
        }


class PLCDriver(ABC):
    driver_type: str = "abstract"

    @abstractmethod
    async def connect(self) -> None:
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        ...

    @abstractmethod
    def is_connected(self) -> bool:
        ...

    @abstractmethod
    def health(self) -> DriverHealth:
        ...

    @abstractmethod
    def capabilities(self) -> DriverCapabilities:
        ...

    @abstractmethod
    def sync_signals(self, signals: list[SignalSpec]) -> None:
        ...

    @abstractmethod
    async def read_all(self) -> dict[int, SignalReading]:
        ...

    @abstractmethod
    async def write_signal(self, signal_id: int, value: bool | float) -> None:
        ...
