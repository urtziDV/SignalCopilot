import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import Project, RobotAsset, Signal
from app.services.robot_backup_importer import normalize_kawasaki_variables, parse_robot_backup
from app.services.robot_reader import close_robot_session, read_robot_live
from app.services.robot_templates import get_templates

router = APIRouter(prefix="/api", tags=["robots"])


class RobotVariable(BaseModel):
    name: str = Field(default="", max_length=200)
    role: str = Field(default="io", max_length=24)
    io_direction: str = Field(default="", max_length=16)
    address: str = Field(default="", max_length=500)
    data_type: str = Field(default="BOOL", max_length=24)
    description: str = Field(default="", max_length=300)


class RobotCreate(BaseModel):
    tag: str = Field(..., min_length=1, max_length=120)
    name: str = Field(default="", max_length=200)
    brand: str = Field(default="generic", max_length=32)
    model: str = Field(default="", max_length=120)
    controller: str = Field(default="", max_length=120)
    protocol: str = Field(default="", max_length=32)
    host: str = Field(default="", max_length=255)
    port: int = Field(default=4840, ge=1, le=65535)
    endpoint_url: str = Field(default="", max_length=500)
    username: str = Field(default="", max_length=150)
    password: str = Field(default="", max_length=255)
    plc_ref: str = Field(default="", max_length=80)
    notes: str = ""
    variables: list[RobotVariable] = Field(default_factory=list)


class RobotUpdate(BaseModel):
    tag: str | None = Field(default=None, max_length=120)
    name: str | None = None
    brand: str | None = None
    model: str | None = None
    controller: str | None = None
    protocol: str | None = None
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    endpoint_url: str | None = None
    username: str | None = None
    password: str | None = None
    plc_ref: str | None = None
    notes: str | None = None
    variables: list[RobotVariable] | None = None


def _parse_variables(raw: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(raw or "[]")
        if isinstance(data, list):
            return [v for v in data if isinstance(v, dict)]
    except json.JSONDecodeError:
        pass
    return []


def _robot_to_dict(robot: RobotAsset) -> dict[str, Any]:
    variables = _parse_variables(robot.variables_json)
    return {
        "id": robot.id,
        "project_id": robot.project_id,
        "tag": robot.tag,
        "name": robot.name,
        "brand": robot.brand,
        "model": robot.model,
        "controller": robot.controller,
        "protocol": robot.protocol,
        "host": robot.host,
        "port": robot.port,
        "endpoint_url": robot.endpoint_url,
        "username": robot.username,
        "password": robot.password,
        "plc_ref": robot.plc_ref,
        "notes": robot.notes,
        "variables": variables,
        "variable_count": len(variables),
        "created_at": robot.created_at.isoformat() if robot.created_at else None,
        "updated_at": robot.updated_at.isoformat() if robot.updated_at else None,
    }


async def _get_project(db: AsyncSession, project_id: int) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return project


async def _get_robot(db: AsyncSession, robot_id: int) -> RobotAsset:
    robot = await db.get(RobotAsset, robot_id)
    if robot is None:
        raise HTTPException(status_code=404, detail="Robot no encontrado")
    return robot


@router.get("/robots/templates")
async def robot_templates() -> dict[str, Any]:
    return {"templates": get_templates()}


_SAMPLE_BACKUP_DIR = Path(__file__).resolve().parents[2] / "samples" / "robots"
_SAMPLE_BACKUPS = [
    ("abb", "abb", "ABB · EIO.cfg", "abb_eio_example.cfg"),
    ("kuka", "kuka", "KUKA · config.dat", "kuka_config_example.dat"),
    ("fanuc", "fanuc", "Fanuc · I/O .ls", "fanuc_io_example.ls"),
    ("kawasaki", "kawasaki", "Kawasaki · varini .as", "kawasaki_varini_example.as"),
]


@router.get("/robots/sample-backups")
async def robot_sample_backups() -> dict[str, Any]:
    """Example backups bundled with the app, used by the demo/import preview buttons."""
    samples: list[dict[str, Any]] = []
    for sample_id, brand, label, filename in _SAMPLE_BACKUPS:
        path = _SAMPLE_BACKUP_DIR / filename
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        samples.append(
            {
                "id": sample_id,
                "brand": brand,
                "label": label,
                "filename": filename,
                "content": content,
            }
        )
    return {"samples": samples}


@router.get("/projects/{project_id}/robots")
async def list_robots(project_id: int, db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    await _get_project(db, project_id)
    result = await db.execute(select(RobotAsset).where(RobotAsset.project_id == project_id).order_by(RobotAsset.tag))
    return [_robot_to_dict(r) for r in result.scalars().all()]


@router.post("/projects/{project_id}/robots", status_code=status.HTTP_201_CREATED)
async def create_robot(
    project_id: int, payload: RobotCreate, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    await _get_project(db, project_id)
    brand = (payload.brand or "generic").strip().lower()
    template = next((tpl for tpl in get_templates() if tpl.get("id") == brand), None)
    default_protocol = (template or {}).get("default_protocol") or (
        "ethernet_ip" if brand == "kawasaki" else "opcua"
    )
    protocol = (payload.protocol or "").strip().lower() or default_protocol
    port = payload.port
    if port == 4840 and protocol != "opcua":
        port = int((template or {}).get("default_port") or (23 if brand == "kawasaki" else 44818))
    variables = [v.model_dump() for v in payload.variables]
    if brand == "kawasaki":
        normalize_kawasaki_variables(variables)
    robot = RobotAsset(
        project_id=project_id,
        tag=payload.tag.strip(),
        name=payload.name,
        brand=brand,
        model=payload.model,
        controller=payload.controller,
        protocol=protocol,
        host=payload.host,
        port=port,
        endpoint_url=payload.endpoint_url,
        username=payload.username,
        password=payload.password,
        plc_ref=payload.plc_ref,
        notes=payload.notes,
        variables_json=json.dumps(variables, ensure_ascii=False),
    )
    db.add(robot)
    await db.commit()
    await db.refresh(robot)
    return _robot_to_dict(robot)


@router.get("/robots/{robot_id}")
async def get_robot(robot_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return _robot_to_dict(await _get_robot(db, robot_id))


@router.patch("/robots/{robot_id}")
async def update_robot(
    robot_id: int, payload: RobotUpdate, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    robot = await _get_robot(db, robot_id)
    data = payload.model_dump(exclude_unset=True)
    variables = data.pop("variables", None)
    connection_changed = any(
        k in data and data[k] is not None and data[k] != getattr(robot, k, None)
        for k in ("protocol", "host", "port", "endpoint_url", "username", "password")
    )
    for key, value in data.items():
        if value is not None:
            setattr(robot, key, value)
    if variables is not None:
        if (robot.brand or "").lower() == "kawasaki":
            normalize_kawasaki_variables(variables)
        robot.variables_json = json.dumps(variables, ensure_ascii=False)
    elif (robot.brand or "").lower() == "kawasaki":
        current_variables = _parse_variables(robot.variables_json)
        if normalize_kawasaki_variables(current_variables):
            robot.variables_json = json.dumps(current_variables, ensure_ascii=False)
    await db.commit()
    await db.refresh(robot)
    if connection_changed or variables is not None:
        await close_robot_session(robot_id)
    return _robot_to_dict(robot)


@router.delete("/robots/{robot_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_robot(robot_id: int, db: AsyncSession = Depends(get_db)) -> None:
    robot = await _get_robot(db, robot_id)
    await close_robot_session(robot_id)
    await db.delete(robot)
    await db.commit()


@router.post("/projects/{project_id}/robots/import-backup-preview")
async def import_robot_backup_preview(
    project_id: int,
    files: list[UploadFile] = File(...),
    brand: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _get_project(db, project_id)
    uploaded: list[tuple[str, bytes]] = []
    for f in files:
        raw = await f.read()
        if len(raw) > 60 * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"{f.filename}: archivo demasiado grande")
        uploaded.append((f.filename or "backup", raw))
    result = await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.id))
    signals = list(result.scalars().all())
    return parse_robot_backup(uploaded, signals, brand_hint=brand)


@router.get("/robots/{robot_id}/live")
async def robot_live(robot_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    robot = await _get_robot(db, robot_id)
    return await read_robot_live(robot, _parse_variables(robot.variables_json))
