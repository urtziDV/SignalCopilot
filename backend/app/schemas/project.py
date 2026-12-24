from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


DriverType = Literal["mock", "opcua", "siemens_s7", "omron_cip", "rockwell_logix"]
VendorType = Literal["siemens", "omron", "rockwell"]


class PLCConnectionBase(BaseModel):
    name: str = "PLC Principal"
    driver_type: DriverType = "mock"
    vendor: VendorType = "siemens"
    host: str = "192.168.0.1"
    port: int = 102
    rack: int = 0
    slot: int = 1
    endpoint_url: str = ""
    username: str = ""
    password: str = ""
    is_active: bool = True
    config_json: str = "{}"


class PLCConnectionCreate(PLCConnectionBase):
    pass


class PLCConnectionRead(PLCConnectionBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    customer: str = ""
    machine_code: str = ""
    connection: PLCConnectionCreate | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    customer: str | None = None
    machine_code: str | None = None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    customer: str
    machine_code: str
    created_at: datetime
    updated_at: datetime
    connections: list[PLCConnectionRead] = []
    signal_count: int = 0
    checked_count: int = 0


class NetworkInterfaceInfo(BaseModel):
    name: str
    description: str = ""
    ip: str
    url: str
    status: str = ""
    label: str = ""


class NetworkInfo(BaseModel):
    hostname: str
    port: int
    addresses: list[str]
    urls: list[str]
    interfaces: list[NetworkInterfaceInfo] = Field(default_factory=list)
