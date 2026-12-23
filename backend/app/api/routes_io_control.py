from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import CheckEvent, Signal
from app.drivers.registry import registry
from app.schemas.control import AOWriteRequest, DOHoldRequest, DOPulseRequest
from app.schemas.signal import LinearityCaptureRequest, SignalRead
from app.services.analog_scaling import (
    compute_linearity_error,
    eng_to_raw,
    ma_to_raw,
    percent_to_raw,
    raw_to_eng,
    raw_to_ma,
)

router = APIRouter(prefix="/api", tags=["io-control"])


async def _get_project_signal(db: AsyncSession, project_id: int, signal_id: int, expected_type: str | None = None) -> Signal:
    sig = await db.get(Signal, signal_id)
    if sig is None or sig.project_id != project_id:
        raise HTTPException(status_code=404, detail="Señal no encontrada en este proyecto")
    if expected_type and sig.io_type != expected_type:
        raise HTTPException(status_code=400, detail=f"La señal {sig.tag} no es de tipo {expected_type}")
    return sig


@router.post("/projects/{project_id}/do/{signal_id}/pulse")
async def do_pulse(
    project_id: int,
    signal_id: int,
    payload: DOPulseRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    sig = await _get_project_signal(db, project_id, signal_id, "DO")
    if sig.is_safety:
        raise HTTPException(
            status_code=403,
            detail=f"Salida de seguridad (F-DO) {sig.tag}: el forzado directo está bloqueado por seguridad.",
        )
    await registry.ensure_runtime(project_id, db)
    res = await registry.watchdog.trigger_pulse(
        project_id=project_id,
        signal_id=signal_id,
        duration_sec=payload.duration_sec,
    )
    db.add(
        CheckEvent(
            project_id=project_id,
            signal_id=sig.id,
            event_type="DO_PULSE",
            message=f"Pulso DO {sig.tag} ({sig.address}) durante {res['duration_sec']} s",
        )
    )
    await db.commit()
    return res


@router.post("/projects/{project_id}/do/{signal_id}/hold")
async def do_hold(
    project_id: int,
    signal_id: int,
    payload: DOHoldRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    sig = await _get_project_signal(db, project_id, signal_id, "DO")
    if sig.is_safety:
        raise HTTPException(
            status_code=403,
            detail=f"Salida de seguridad (F-DO) {sig.tag}: el forzado directo está bloqueado por seguridad.",
        )
    await registry.ensure_runtime(project_id, db)
    return await registry.watchdog.start_or_renew_hold(
        project_id=project_id,
        signal_id=signal_id,
        client_id=payload.client_id,
    )


@router.post("/projects/{project_id}/do/{signal_id}/release")
async def do_release(
    project_id: int,
    signal_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_project_signal(db, project_id, signal_id, "DO")
    await registry.ensure_runtime(project_id, db)
    await registry.watchdog.release_hold(project_id, signal_id)
    return {"signal_id": signal_id, "active": False}


@router.post("/projects/{project_id}/do/stop-all")
async def do_stop_all(
    project_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await registry.ensure_runtime(project_id, db)
    reset_ids = await registry.watchdog.stop_all_do(project_id)
    db.add(
        CheckEvent(
            project_id=project_id,
            signal_id=None,
            event_type="DO_STOP_ALL",
            message=f"STOP ALL DO ejecutado ({len(reset_ids)} salidas a 0)",
        )
    )
    await db.commit()
    return {"status": "stopped", "reset_signal_ids": reset_ids, "count": len(reset_ids)}


@router.post("/projects/{project_id}/ao/{signal_id}/write")
async def ao_write(
    project_id: int,
    signal_id: int,
    payload: AOWriteRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    sig = await _get_project_signal(db, project_id, signal_id, "AO")
    rt = await registry.ensure_runtime(project_id, db)
    if payload.mode == "raw":
        raw = payload.value
    elif payload.mode == "ma":
        raw = ma_to_raw(payload.value, sig.raw_min, sig.raw_max)
    elif payload.mode == "percent":
        raw = percent_to_raw(payload.value, sig.raw_min, sig.raw_max)
    else:
        raw = eng_to_raw(payload.value, sig.raw_min, sig.raw_max, sig.eng_min, sig.eng_max)
    await rt.driver.write_signal(sig.id, raw)
    return {
        "signal_id": sig.id,
        "raw_value": round(raw, 2),
        "ma_value": round(raw_to_ma(raw, sig.raw_min, sig.raw_max), 3),
        "eng_value": round(raw_to_eng(raw, sig.raw_min, sig.raw_max, sig.eng_min, sig.eng_max), 3),
    }


@router.post("/signals/{signal_id}/linearity", response_model=SignalRead)
async def capture_linearity_point(
    signal_id: int,
    payload: LinearityCaptureRequest,
    db: AsyncSession = Depends(get_db),
) -> SignalRead:
    sig = await db.get(Signal, signal_id)
    if sig is None:
        raise HTTPException(status_code=404, detail="Señal no encontrada")
    if sig.io_type not in ("AI", "AO"):
        raise HTTPException(status_code=400, detail="Solo aplica a señales analógicas AI/AO")

    if payload.point == 0:
        sig.measured_0 = payload.measured_eng
    elif payload.point == 50:
        sig.measured_50 = payload.measured_eng
    elif payload.point == 100:
        sig.measured_100 = payload.measured_eng

    sig.linearity_max_error_pct = compute_linearity_error(
        sig.measured_0, sig.measured_50, sig.measured_100, sig.eng_min, sig.eng_max
    )
    sig.checked_at = datetime.now(timezone.utc)
    if payload.note:
        sig.notes = payload.note

    db.add(
        CheckEvent(
            project_id=sig.project_id,
            signal_id=sig.id,
            event_type="LINEARITY_CAPTURE",
            message=f"Linealidad {sig.tag} punto {payload.point}%: {payload.measured_eng:.2f} {sig.eng_unit}",
        )
    )
    await db.commit()
    await db.refresh(sig)
    read_obj = SignalRead.model_validate(sig)
    await registry.broadcast_signal_updated(sig.project_id, read_obj.model_dump(mode="json"))
    return read_obj
