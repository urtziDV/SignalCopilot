import asyncio
import json
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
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

class WireCheckPair(BaseModel):
    do_signal_id: int
    di_signal_id: int


class WireCheckRequest(BaseModel):
    pairs: list[WireCheckPair] = Field(..., min_length=1, max_length=64)
    pulse_ms: int = Field(default=1200, ge=300, le=5000)
    stop_on_fail: bool = False


@router.post("/projects/{project_id}/wiring-check/run")
async def run_wiring_check(
    project_id: int,
    payload: WireCheckRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Pulse each DO with the safety watchdog and verify its paired DI reacts."""
    validated = []
    for pair in payload.pairs:
        do_sig = await _get_project_signal(db, project_id, pair.do_signal_id, "DO")
        di_sig = await _get_project_signal(db, project_id, pair.di_signal_id, "DI")
        if do_sig.is_safety:
            raise HTTPException(
                status_code=403,
                detail=f"Salida de seguridad (F-DO) {do_sig.tag}: el auto-chequeo esta bloqueado por seguridad.",
            )
        validated.append((do_sig, di_sig))

    rt = await registry.ensure_runtime(project_id, db)
    if not rt.driver.is_connected():
        raise HTTPException(
            status_code=400,
            detail="PLC no conectado. El auto-chequeo de cableado necesita el driver conectado.",
        )

    results: list[dict] = []
    for do_sig, di_sig in validated:
        before_reading = rt.polling.last_readings.get(di_sig.id)
        before_val = before_reading.bool_value if before_reading is not None else None
        if before_val:
            result = {
                "do_signal_id": do_sig.id,
                "do_tag": do_sig.tag,
                "do_address": do_sig.address,
                "di_signal_id": di_sig.id,
                "di_tag": di_sig.tag,
                "di_address": di_sig.address,
                "status": "ALREADY_ON",
                "response_ms": None,
                "di_before": before_val,
                "di_after": before_val,
                "detail": "La entrada ya estaba activa antes del pulso; no se puede validar el cableado.",
            }
            results.append(result)
            continue

        t0 = time.monotonic()
        try:
            pulse = await registry.watchdog.trigger_pulse(
                project_id=project_id,
                signal_id=do_sig.id,
                duration_sec=payload.pulse_ms / 1000.0,
                owner_client_id="wiring-check",
            )
        except Exception as exc:
            results.append(
                {
                    "do_signal_id": do_sig.id,
                    "do_tag": do_sig.tag,
                    "do_address": do_sig.address,
                    "di_signal_id": di_sig.id,
                    "di_tag": di_sig.tag,
                    "di_address": di_sig.address,
                    "status": "ERROR",
                    "response_ms": None,
                    "di_before": before_val,
                    "di_after": None,
                    "detail": str(exc),
                }
            )
            continue

        deadline = t0 + float(pulse.get("duration_sec") or payload.pulse_ms / 1000.0)
        changed_at = None
        while time.monotonic() < deadline:
            reading = rt.polling.last_readings.get(di_sig.id)
            if reading is not None and reading.bool_value:
                changed_at = time.monotonic()
                break
            await asyncio.sleep(0.03)
        try:
            await registry.watchdog.release_hold(project_id, do_sig.id)
        except Exception:
            pass
        await asyncio.sleep(0.15)
        after_reading = rt.polling.last_readings.get(di_sig.id)
        after_val = after_reading.bool_value if after_reading is not None else None
        status = "OK" if changed_at is not None else "NOK"
        result = {
            "do_signal_id": do_sig.id,
            "do_tag": do_sig.tag,
            "do_address": do_sig.address,
            "di_signal_id": di_sig.id,
            "di_tag": di_sig.tag,
            "di_address": di_sig.address,
            "status": status,
            "response_ms": round((changed_at - t0) * 1000.0, 1) if changed_at is not None else None,
            "di_before": before_val,
            "di_after": after_val,
            "detail": (
                f"DI {di_sig.tag} activada en {round((changed_at - t0) * 1000.0, 1)} ms"
                if changed_at is not None
                else f"DI {di_sig.tag} no responde al pulso de {do_sig.tag}"
            ),
        }
        results.append(result)
        db.add(
            CheckEvent(
                project_id=project_id,
                signal_id=di_sig.id,
                event_type="WIRE_CHECK",
                message=f"Auto-cableado {do_sig.tag} -> {di_sig.tag}: {status}",
                details_json=json.dumps(
                    {
                        "do_signal_id": do_sig.id,
                        "do_tag": do_sig.tag,
                        "di_signal_id": di_sig.id,
                        "di_tag": di_sig.tag,
                        "status": status,
                        "response_ms": result["response_ms"],
                    }
                ),
            )
        )
        await db.commit()
        if payload.stop_on_fail and status != "OK":
            break

    ok_count = sum(1 for r in results if r["status"] == "OK")
    nok_count = sum(1 for r in results if r["status"] == "NOK")
    return {
        "project_id": project_id,
        "pulse_ms": payload.pulse_ms,
        "results": results,
        "ok_count": ok_count,
        "nok_count": nok_count,
    }
