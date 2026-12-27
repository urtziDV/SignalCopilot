from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import AsyncSessionLocal
from app.db.models import ChatteringAlert, Signal


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _upsert_alert(
    db: AsyncSession,
    project_id: int,
    signal_id: int,
    tag: str,
    toggles: int,
    hz: float,
    severity: str,
    detected_at: datetime,
) -> ChatteringAlert:
    res = await db.execute(
        select(ChatteringAlert).where(
            ChatteringAlert.project_id == project_id,
            ChatteringAlert.signal_id == signal_id,
        )
    )
    alert = res.scalars().first()
    if alert is None:
        alert = ChatteringAlert(
            project_id=project_id,
            signal_id=signal_id,
            tag=tag,
            first_detected_at=detected_at,
            last_detected_at=detected_at,
            peak_toggles=toggles,
            peak_hz=hz,
            severity=severity,
        )
        db.add(alert)
    else:
        alert.tag = tag or alert.tag
        alert.last_detected_at = detected_at
        alert.peak_toggles = max(alert.peak_toggles, toggles)
        alert.peak_hz = max(alert.peak_hz, hz)
        if severity == "CRITICAL" or alert.severity == "CRITICAL":
            alert.severity = "CRITICAL"
        else:
            alert.severity = severity
    return alert


async def record_chattering_detection(
    project_id: int,
    signal_id: int,
    tag: str,
    toggles: int,
    hz: float,
    severity: str,
) -> None:
    """Persist a chattering detection from the background polling engine."""
    async with AsyncSessionLocal() as db:
        when = _now()
        await _upsert_alert(db, project_id, signal_id, tag, toggles, hz, severity, when)
        try:
            await db.commit()
        except IntegrityError:
            # A concurrent API refresh created the alert first: update it instead.
            await db.rollback()
            await _upsert_alert(db, project_id, signal_id, tag, toggles, hz, severity, when)
            await db.commit()


async def sync_and_list_chattering_alerts(
    db: AsyncSession,
    project_id: int,
    signals: list[Signal],
    current_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Upsert current detections and return all open alerts with live state."""
    now = _now()
    for item in current_items:
        await _upsert_alert(
            db,
            project_id,
            int(item["signal_id"]),
            str(item.get("tag") or ""),
            int(item.get("toggles") or 0),
            float(item.get("hz") or 0.0),
            str(item.get("severity") or "WARNING"),
            now,
        )
    try:
        await db.commit()
    except IntegrityError:
        # Background polling may have inserted the same alert first: re-apply the
        # current values and continue.
        await db.rollback()
        for item in current_items:
            await _upsert_alert(
                db,
                project_id,
                int(item["signal_id"]),
                str(item.get("tag") or ""),
                int(item.get("toggles") or 0),
                float(item.get("hz") or 0.0),
                str(item.get("severity") or "WARNING"),
                now,
            )
        await db.commit()

    res = await db.execute(
        select(ChatteringAlert)
        .where(ChatteringAlert.project_id == project_id)
        .order_by(ChatteringAlert.last_detected_at.desc(), ChatteringAlert.id.desc())
    )
    alerts = list(res.scalars().all())
    by_id = {s.id: s for s in signals}
    active_ids = {int(item["signal_id"]) for item in current_items}
    result: list[dict[str, Any]] = []
    for alert in alerts:
        sig = by_id.get(alert.signal_id)
        result.append(
            {
                "id": alert.id,
                "signal_id": alert.signal_id,
                "tag": sig.tag if sig else alert.tag,
                "address": sig.address if sig else "",
                "cabinet": sig.cabinet if sig else "",
                "bus_type": sig.bus_type if sig else "HARDWIRED",
                "bus_node_address": sig.bus_node_address if sig else "",
                "description": sig.description if sig else "",
                "toggles": alert.peak_toggles,
                "hz": alert.peak_hz,
                "severity": alert.severity,
                "first_detected_at": alert.first_detected_at.isoformat() if alert.first_detected_at else None,
                "last_detected_at": alert.last_detected_at.isoformat() if alert.last_detected_at else None,
                "active": alert.signal_id in active_ids,
            }
        )
    result.sort(key=lambda item: (item["active"], item["last_detected_at"] or ""), reverse=True)
    return result
