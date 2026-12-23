from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import Project, Signal, WatchItem
from app.drivers.registry import registry
from app.services.plc_refs import infer_signal_plc_ref

router = APIRouter(prefix="/api/projects/{project_id}/watch", tags=["watch"])


class WatchItemCreate(BaseModel):
    signal_id: int | None = None
    label: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=200)
    data_type: Literal["BOOL", "INT", "WORD", "REAL"] = "BOOL"
    plc_ref: str = Field(default="", max_length=80)
    notes: str = Field(default="", max_length=500)


class WatchWriteRequest(BaseModel):
    value: bool | int | float


async def _ensure_project(db: AsyncSession, project_id: int) -> None:
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")


@router.get("")
async def list_watch_items(project_id: int, db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    await _ensure_project(db, project_id)
    res = await db.execute(
        select(WatchItem).where(WatchItem.project_id == project_id).order_by(WatchItem.id)
    )
    items = list(res.scalars().all())
    sig_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    sigs_by_id = {s.id: s for s in sig_res.scalars().all()}

    readings = {}
    if items:
        rt = await registry.ensure_runtime(project_id, db)
        readings, _ = await rt.polling.poll_once()

    out: list[dict[str, Any]] = []
    for w in items:
        sig = sigs_by_id.get(w.signal_id) if w.signal_id else None
        r = readings.get(w.signal_id) if w.signal_id else None
        out.append(
            {
                "id": w.id,
                "project_id": w.project_id,
                "signal_id": w.signal_id,
                "label": sig.tag if sig else w.label,
                "description": sig.description if sig else w.notes,
                "address": sig.address if sig else w.address,
                "io_type": sig.io_type if sig else "",
                "data_type": sig.data_type if sig else w.data_type,
                "plc_ref": infer_signal_plc_ref(sig.tag, sig.plc_ref) if sig else w.plc_ref,
                "is_safety": bool(sig.is_safety) if sig else False,
                "notes": w.notes,
                "bool_value": r.bool_value if r is not None else None,
                "raw_value": r.raw_value if r is not None else None,
                "eng_value": r.eng_value if r is not None else None,
                "eng_unit": sig.eng_unit if sig else "",
                "ma_value": r.ma_value if r is not None else None,
                "can_write": bool(sig is not None and not (sig.io_type == "DO" and sig.is_safety)),
            }
        )
    return out


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_watch_item(
    project_id: int,
    payload: WatchItemCreate,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _ensure_project(db, project_id)
    sig: Signal | None = None
    if payload.signal_id is not None:
        sig = await db.get(Signal, payload.signal_id)
        if sig is None or sig.project_id != project_id:
            raise HTTPException(status_code=404, detail="Señal no encontrada en este proyecto")

    label = (payload.label.strip() or (sig.tag if sig else "")).strip()
    if not label:
        raise HTTPException(status_code=400, detail="Indica una señal o una etiqueta/nombre de variable")

    item = WatchItem(
        project_id=project_id,
        signal_id=sig.id if sig else None,
        label=label,
        address=(payload.address.strip() or (sig.address if sig else "")),
        data_type=sig.data_type if sig else payload.data_type,
        plc_ref=(payload.plc_ref.strip() or (infer_signal_plc_ref(sig.tag, sig.plc_ref) if sig else "")),
        notes=payload.notes.strip(),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {
        "id": item.id,
        "project_id": item.project_id,
        "signal_id": item.signal_id,
        "label": item.label,
        "description": sig.description if sig else item.notes,
        "address": item.address,
        "io_type": sig.io_type if sig else "",
        "data_type": item.data_type,
        "plc_ref": item.plc_ref,
        "is_safety": bool(sig.is_safety) if sig else False,
        "notes": item.notes,
        "bool_value": None,
        "raw_value": None,
        "eng_value": None,
        "eng_unit": sig.eng_unit if sig else "",
        "ma_value": None,
        "can_write": bool(sig is not None and not (sig.io_type == "DO" and sig.is_safety)),
    }


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_watch_item(
    project_id: int,
    item_id: int,
    db: AsyncSession = Depends(get_db),
) -> None:
    item = await db.get(WatchItem, item_id)
    if item is None or item.project_id != project_id:
        raise HTTPException(status_code=404, detail="Variable no encontrada")
    await db.delete(item)
    await db.commit()


@router.post("/{item_id}/write")
async def write_watch_item(
    project_id: int,
    item_id: int,
    payload: WatchWriteRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    item = await db.get(WatchItem, item_id)
    if item is None or item.project_id != project_id:
        raise HTTPException(status_code=404, detail="Variable no encontrada")
    if item.signal_id is None:
        raise HTTPException(
            status_code=400,
            detail="Solo se pueden escribir variables vinculadas a una señal del proyecto.",
        )
    sig = await db.get(Signal, item.signal_id)
    if sig is None:
        raise HTTPException(status_code=404, detail="Señal vinculada no encontrada")
    if sig.io_type == "DO" and sig.is_safety:
        raise HTTPException(
            status_code=403,
            detail="F-DO (Safety): escritura/forzado directo bloqueado por seguridad.",
        )

    rt = await registry.ensure_runtime(project_id, db)
    if not rt.driver.is_connected():
        raise HTTPException(status_code=503, detail="PLC no conectado")
    await rt.driver.write_signal(sig.id, payload.value)
    await rt.polling.poll_once()
    return {"ok": True, "item_id": item.id, "signal_id": sig.id, "value": payload.value}
