from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


IOType = Literal["DI", "DO", "AI", "AO"]
DataType = Literal["BOOL", "INT", "WORD", "REAL"]
NormalState = Literal["NO", "NC"]
CheckStatus = Literal["PENDING", "OK", "NOK", "CROSSED"]
VendorType = Literal["siemens", "omron", "rockwell"]
BusType = Literal["HARDWIRED", "ASI", "IOLINK", "CONVEYLINX"]


class SignalCreate(BaseModel):
    tag: str = Field(..., min_length=1, max_length=200)
    address: str = ""
    io_type: IOType
    data_type: DataType = "BOOL"
    description: str = ""
    cabinet: str = ""
    module: str = ""
    channel: str = ""
    wire_number: str = ""
    plc_ref: str = ""
    normal_state: NormalState = "NO"
    is_safety: bool = False
    plc_vendor: VendorType = "siemens"
    bus_type: BusType = "HARDWIRED"
    bus_master: str = ""
    bus_node_address: str = ""
    bus_port_bit: str = ""
    device_model: str = ""
    raw_min: float = 0.0
    raw_max: float = 27648.0
    eng_min: float = 0.0
    eng_max: float = 100.0
    eng_unit: str = "%"
    wire_break_ma: float = 3.6


class SignalUpdate(BaseModel):
    address: str | None = None
    io_type: IOType | None = None
    data_type: DataType | None = None
    description: str | None = None
    cabinet: str | None = None
    module: str | None = None
    channel: str | None = None
    wire_number: str | None = None
    plc_ref: str | None = None
    normal_state: NormalState | None = None
    is_safety: bool | None = None
    plc_vendor: VendorType | None = None
    bus_type: BusType | None = None
    bus_master: str | None = None
    bus_node_address: str | None = None
    bus_port_bit: str | None = None
    device_model: str | None = None
    raw_min: float | None = None
    raw_max: float | None = None
    eng_min: float | None = None
    eng_max: float | None = None
    eng_unit: str | None = None
    wire_break_ma: float | None = None


class SignalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    tag: str
    address: str
    io_type: str
    data_type: str
    description: str
    cabinet: str
    module: str
    channel: str
    wire_number: str
    plc_ref: str = ""
    normal_state: str
    is_safety: bool = False
    plc_vendor: str
    bus_type: str = "HARDWIRED"
    bus_master: str = ""
    bus_node_address: str = ""
    bus_port_bit: str = ""
    device_model: str = ""
    raw_min: float
    raw_max: float
    eng_min: float
    eng_max: float
    eng_unit: str
    wire_break_ma: float
    check_status: str
    crossed_with_tag: str | None
    notes: str
    photo_path: str | None
    measured_0: float | None
    measured_50: float | None
    measured_100: float | None
    linearity_max_error_pct: float | None
    checked_at: datetime | None
    checked_by: str


class SignalCheckRequest(BaseModel):
    check_status: CheckStatus
    notes: str | None = None
    crossed_with_tag: str | None = None
    checked_by: str = ""
    also_mark_other_id: int | None = None


class LinearityCaptureRequest(BaseModel):
    point: Literal[0, 50, 100]
    measured_eng: float
    note: str | None = None


class CheckEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    signal_id: int | None
    event_type: str
    message: str
    details_json: str
    photo_path: str | None
    created_at: datetime


class ImportPreviewResponse(BaseModel):
    filename: str
    detected_profile: str
    detected_vendor: str
    total_rows: int
    headers: list[str]
    suggested_mapping: dict[str, str | None]
    sample_rows: list[dict[str, Any]]
    parsed_preview: list[dict[str, Any]]
    sheet_names: list[str] = []
    active_sheet: str | None = None
    is_resumen_workbook: bool = False


class ImportCommitRequest(BaseModel):
    filename: str
    vendor: VendorType = "siemens"
    mode: Literal["merge", "replace"] = "merge"
    mapping: dict[str, str | None]


class ImportCommitResponse(BaseModel):
    imported: int
    updated: int
    skipped: int
    total_project_signals: int
    warnings: list[str] = []
