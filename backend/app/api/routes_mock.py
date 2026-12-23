from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.drivers.mock_driver import MockPLCDriver
from app.drivers.registry import registry
from app.schemas.control import (
    MockAnalogRequest,
    MockChatteringRequest,
    MockCrossWireRequest,
    MockCylinderRequest,
    MockDIRequest,
    MockNoiseRequest,
)

router = APIRouter(prefix="/api/projects/{project_id}/mock", tags=["mock-simulator"])


class MockAsiSlaveRequest(BaseModel):
    master: str
    node: str
    status: Literal["OK", "MISSING", "PERIPHERAL_FAULT", "CONFIG_ERROR"] = "OK"


class MockAsiAddrZeroRequest(BaseModel):
    detected: bool


class MockIOLinkPortRequest(BaseModel):
    master: str
    port: str
    status: Literal["OPERATE", "NO_DEVICE", "WRONG_DEVICE", "EVENT_WARNING"] = "OPERATE"
    event_text: str = ""
    event_code: str = ""


class MockHwFaultRequest(BaseModel):
    module_key: str
    fault: str | None = None


async def _get_mock(project_id: int, db: AsyncSession) -> MockPLCDriver:
    rt = await registry.ensure_runtime(project_id, db)
    if not isinstance(rt.driver, MockPLCDriver):
        raise HTTPException(status_code=400, detail="Este proyecto no está usando MockPLCDriver")
    return rt.driver


@router.get("/state")
async def get_mock_state(project_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    mock = await _get_mock(project_id, db)
    return mock.get_sim_state()


@router.post("/di/{signal_id}")
async def control_mock_di(
    project_id: int,
    signal_id: int,
    payload: MockDIRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    try:
        if payload.action == "set":
            if payload.value is None:
                raise HTTPException(status_code=400, detail="Falta 'value' para action='set'")
            mock.force_di(signal_id, payload.value)
            val = payload.value
        elif payload.action == "pulse":
            mock.pulse_di(signal_id, duration_sec=payload.duration_sec)
            val = None
        else:
            val = mock.toggle_di(signal_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"signal_id": signal_id, "action": payload.action, "value": val}


@router.post("/cross-wire")
async def set_mock_cross_wire(
    project_id: int,
    payload: MockCrossWireRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    try:
        mock.set_cross_wire(payload.source_signal_id, payload.target_signal_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return mock.get_sim_state()


@router.delete("/cross-wire/{source_id}")
async def clear_mock_cross_wire(
    project_id: int,
    source_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    mock.clear_cross_wire(source_id)
    return mock.get_sim_state()


@router.post("/chattering")
async def set_mock_chattering(
    project_id: int,
    payload: MockChatteringRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    try:
        mock.set_chattering(payload.signal_id, payload.enabled, payload.hz)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return mock.get_sim_state()


@router.post("/analog/{signal_id}")
async def set_mock_analog(
    project_id: int,
    signal_id: int,
    payload: MockAnalogRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    try:
        if payload.mode == "preset":
            if not payload.preset:
                raise HTTPException(status_code=400, detail="Falta 'preset'")
            raw = mock.set_analog_preset(signal_id, payload.preset)
        elif payload.mode == "raw":
            raw = mock.set_analog_raw(signal_id, float(payload.value or 0.0))
        elif payload.mode == "ma":
            raw = mock.set_analog_ma(signal_id, float(payload.value or 4.0))
        else:
            raw = mock.set_analog_eng(signal_id, float(payload.value or 0.0))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"signal_id": signal_id, "raw_value": round(raw, 2)}


@router.post("/noise")
async def set_mock_noise(
    project_id: int,
    payload: MockNoiseRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    mock.set_noise_enabled(payload.enabled)
    return mock.get_sim_state()


@router.post("/cylinder")
async def configure_mock_cylinder(
    project_id: int,
    payload: MockCylinderRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    try:
        mock.configure_cylinder(
            do_extend_id=payload.do_extend_id,
            di_retracted_id=payload.di_retracted_id,
            di_extended_id=payload.di_extended_id,
            travel_time_sec=payload.travel_time_sec,
            inverted_sensors=payload.inverted_sensors,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return mock.get_sim_state()


@router.post("/asi/slave")
async def set_mock_asi_slave(
    project_id: int,
    payload: MockAsiSlaveRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    mock.set_asi_slave_status(payload.master, payload.node, payload.status)
    return mock.get_sim_state()


@router.post("/asi/address-zero")
async def set_mock_asi_address_zero(
    project_id: int,
    payload: MockAsiAddrZeroRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    mock.set_asi_address_zero(payload.detected)
    return mock.get_sim_state()


@router.post("/iolink/port")
async def set_mock_iolink_port(
    project_id: int,
    payload: MockIOLinkPortRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    mock.set_iolink_port_status(
        payload.master,
        payload.port,
        payload.status,
        event_text=payload.event_text,
        event_code=payload.event_code,
    )
    return mock.get_sim_state()


@router.post("/hw-fault")
async def set_mock_hw_fault(
    project_id: int,
    payload: MockHwFaultRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    mock = await _get_mock(project_id, db)
    mock.set_hw_module_fault(payload.module_key, payload.fault)
    return mock.get_sim_state()
