from typing import Any, Literal
from pydantic import BaseModel, Field


class DOPulseRequest(BaseModel):
    duration_sec: float = Field(default=2.0, ge=0.1, le=10.0)


class DOHoldRequest(BaseModel):
    client_id: str = "rest"


class AOWriteRequest(BaseModel):
    mode: Literal["raw", "ma", "eng", "percent"] = "eng"
    value: float


class MockDIRequest(BaseModel):
    action: Literal["set", "toggle", "pulse"] = "toggle"
    value: bool | None = None
    duration_sec: float = Field(default=0.8, ge=0.1, le=10.0)


class MockCrossWireRequest(BaseModel):
    source_signal_id: int
    target_signal_id: int


class MockChatteringRequest(BaseModel):
    signal_id: int
    enabled: bool
    hz: float = Field(default=4.0, ge=0.5, le=20.0)


class MockAnalogRequest(BaseModel):
    mode: Literal["raw", "ma", "eng", "preset"] = "preset"
    value: float | None = None
    preset: Literal["wire_break", "0", "50", "100", "saturation"] | None = None


class MockNoiseRequest(BaseModel):
    enabled: bool


class MockCylinderRequest(BaseModel):
    do_extend_id: int
    di_retracted_id: int
    di_extended_id: int
    travel_time_sec: float = Field(default=1.2, ge=0.2, le=10.0)
    inverted_sensors: bool = False


class IOTypeStats(BaseModel):
    total: int
    ok: int
    nok: int
    crossed: int
    pending: int
    progress_pct: float


class ProjectSummaryResponse(BaseModel):
    project_id: int
    project_name: str
    customer: str
    machine_code: str
    total_signals: int
    ok_count: int
    nok_count: int
    crossed_count: int
    pending_count: int
    progress_pct: float
    by_type: dict[str, IOTypeStats]
    punch_list: list[dict[str, Any]]
    analog_summary: list[dict[str, Any]]
    recent_events: list[dict[str, Any]]
