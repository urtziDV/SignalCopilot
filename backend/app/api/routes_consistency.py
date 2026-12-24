from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import Project
from app.services.consistency_checker import check_project_consistency

router = APIRouter(prefix="/api", tags=["consistency"])


@router.get("/projects/{project_id}/consistency/check")
async def consistency_check(project_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    try:
        return await check_project_consistency(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error en el comprobador de coherencia: {exc}") from exc
