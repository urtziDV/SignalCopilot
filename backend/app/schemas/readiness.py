from typing import Any, Literal

from pydantic import BaseModel

ReadinessStatus = Literal["OK", "PENDING", "ERROR", "NA"]


class PemReadinessCheck(BaseModel):
    key: str
    label: str
    status: ReadinessStatus
    done: int
    total: int
    missing: list[str]
    target: dict[str, Any] | None = None


class PemReadinessSection(BaseModel):
    key: str
    title: str
    description: str
    status: ReadinessStatus
    done: int
    total: int
    checks_done: int
    checks_total: int
    checks: list[PemReadinessCheck]
    target: dict[str, Any] | None = None
    in_pdf: bool = False


class PemReadinessResponse(BaseModel):
    project_id: int
    project_name: str
    generated_at: str
    ready: bool
    overall_pct: float
    sections: list[PemReadinessSection]
