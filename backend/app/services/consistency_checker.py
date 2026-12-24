"""Cross-check imported RESUMEN data against indexed schematic PDF bookmarks."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DriveAsset, Project, SchematicDocument, Signal

# Schematic module/card sheet titles, e.g.
#   "0815 +C1 MODULO E/S CONFIGURABLE 16I/O"
#   "0837 +C1 MÓDULO 1 E/S CONFIG DI"
#   "0825 +C3 MÓDULO DE CONTAJE"
MODULE_SHEET_RE = re.compile(
    r"^(?P<code>\d{3,4})\b.*\b(?:M[ÓO]DULO|MODULO|TARJETA)\b.*(?:E/S|CONTAJE)",
    re.IGNORECASE,
)
# Direct standalone tag bookmarks such as "-815A1" or "-550A1".
DIRECT_TAG_RE = re.compile(r"^[-+]?([A-Z0-9][A-Z0-9_.-]*)$", re.IGNORECASE)
# Card/module identifiers e.g. 815A1, 550A2, 837P1.
CARD_TAG_RE = re.compile(r"^\d{3,4}[A-Z]\d{1,2}$", re.IGNORECASE)


def _norm_space(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def _norm_address(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").strip().upper()).lstrip("%")


def _contains_token(haystack: str, token: str) -> bool:
    if not token:
        return False
    return bool(re.search(rf"(?<![A-Z0-9]){re.escape(token)}(?![A-Z0-9])", haystack))


def _bookmarks(docs: list[SchematicDocument]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for doc in docs:
        try:
            rows = json.loads(doc.bookmarks_json or "[]")
        except Exception:
            rows = []
        for row in rows:
            title = _norm_space(str(row.get("title", "")))
            if not title:
                continue
            section = _norm_space(str(row.get("section", "")))
            result.append(
                {
                    "doc_id": doc.id,
                    "filename": doc.filename,
                    "page": int(row.get("page", 1) or 1),
                    "title": title,
                    "title_up": title.upper(),
                    "section": section,
                    "section_up": section.upper(),
                    "sheet_code": str(row.get("sheet_code", "") or ""),
                    "sheet_num": row.get("sheet_num"),
                }
            )
    return result


def _find_sheet_reference(
    bookmarks: list[dict[str, Any]],
    tag: str,
    leading_num: int | None = None,
) -> dict[str, Any] | None:
    """Find the best bookmark page for a device tag or its IEC leading sheet number."""
    tag_up = (tag or "").strip().upper()
    best: tuple[int, dict[str, Any]] | None = None
    for bm in bookmarks:
        hay = f"{bm['title_up']} {bm['section_up']}"
        score = 0
        if tag_up and _contains_token(hay, tag_up):
            score = 120
            if bm["title_up"].strip().lstrip("+-") == tag_up:
                score += 30
        elif leading_num is not None and bm.get("sheet_num") == leading_num:
            score = 80
        if not score:
            continue
        # Prefer leaf sheet titles with a concrete sheet code.
        if bm.get("sheet_code"):
            score += 10
        if best is None or score > best[0]:
            best = (score, bm)
    return best[1] if best else None


def _module_sheets(
    bookmarks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return module/card sheet headings with direct card tags found on the same page."""
    headings: dict[tuple[int, int, str], dict[str, Any]] = {}
    tags_by_page: dict[tuple[int, int], set[str]] = defaultdict(set)

    for bm in bookmarks:
        title = bm["title"]
        match = MODULE_SHEET_RE.match(title)
        if match and "BLOQUE" not in title.upper() and "MAESTRO WIFI" not in title.upper():
            code = bm.get("sheet_code") or match.group("code")
            key = (bm["doc_id"], bm["page"], code)
            headings.setdefault(key, {**bm, "sheet_code": code})

        direct = DIRECT_TAG_RE.match(title)
        if direct:
            core = direct.group(1).upper()
            if CARD_TAG_RE.match(core):
                tags_by_page[(bm["doc_id"], bm["page"])].add(core)

    modules: list[dict[str, Any]] = []
    for (doc_id, page, code), heading in headings.items():
        digits = re.sub(r"\D", "", code)
        prefix = str(int(digits)) if digits else ""
        if not prefix:
            continue
        tags = sorted(
            tag
            for tag in tags_by_page.get((doc_id, page), set())
            if tag.startswith(prefix)
        )
        if not tags:
            continue
        modules.append({**heading, "card_tags": tags})
    return modules


def _finding(
    code: str,
    severity: str,
    title: str,
    detail: str,
    *,
    items: list[str] | None = None,
    page: int | None = None,
    doc_id: int | None = None,
    filename: str | None = None,
    sheet_code: str | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "title": title,
        "detail": detail,
        "items": items or [],
        "count": len(items or []),
        "page": page,
        "doc_id": doc_id,
        "filename": filename,
        "sheet_code": sheet_code,
    }


async def check_project_consistency(db: AsyncSession, project_id: int) -> dict[str, Any]:
    project = await db.get(Project, project_id)
    if project is None:
        raise ValueError("Proyecto no encontrado")

    signals = list(
        (
            await db.execute(
                select(Signal).where(Signal.project_id == project_id).order_by(Signal.io_type, Signal.address, Signal.tag)
            )
        )
        .scalars()
        .all()
    )
    drives = list(
        (
            await db.execute(
                select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.tag)
            )
        )
        .scalars()
        .all()
    )
    docs = list(
        (
            await db.execute(
                select(SchematicDocument)
                .where(SchematicDocument.project_id == project_id)
                .order_by(SchematicDocument.created_at)
            )
        )
        .scalars()
        .all()
    )
    bookmarks = _bookmarks(docs)
    findings: list[dict[str, Any]] = []

    # 1) Duplicated addresses / PLC array references in the imported signals.
    by_address: dict[tuple[str, str], list[Signal]] = defaultdict(list)
    for sig in signals:
        addr = _norm_address(sig.address)
        if addr:
            by_address[(sig.io_type, addr)].append(sig)
    duplicate_addresses = {key: group for key, group in by_address.items() if len(group) > 1}
    if duplicate_addresses:
        items = [
            f"{io_type} {addr}: " + ", ".join(f"{s.tag} ({s.description or 'sin descripción'})" for s in group)
            for (io_type, addr), group in sorted(duplicate_addresses.items())
        ]
        findings.append(
            _finding(
                "duplicate_signal_address",
                "warning",
                "Señales con la misma dirección",
                f"{len(duplicate_addresses)} dirección(es) de E/S están repetidas en las señales importadas.",
                items=items,
            )
        )

    by_plc_ref: dict[str, list[Signal]] = defaultdict(list)
    for sig in signals:
        ref = _norm_space(sig.plc_ref).upper()
        if ref:
            by_plc_ref[ref].append(sig)
    duplicate_refs = {key: group for key, group in by_plc_ref.items() if len(group) > 1}
    if duplicate_refs:
        items = [
            f"{ref}: " + ", ".join(f"{s.tag} ({s.description or 'sin descripción'})" for s in group)
            for ref, group in sorted(duplicate_refs.items())
        ]
        findings.append(
            _finding(
                "duplicate_plc_ref",
                "warning",
                "Señales con la misma referencia PLC",
                f"{len(duplicate_refs)} referencia(s) PLC.IN/OUT se usan en más de una señal importada.",
                items=items,
            )
        )

    by_drive_tag: dict[str, list[DriveAsset]] = defaultdict(list)
    for drive in drives:
        tag = _norm_space(drive.tag).upper()
        if tag:
            by_drive_tag[tag].append(drive)
    duplicate_drives = {key: group for key, group in by_drive_tag.items() if len(group) > 1}
    if duplicate_drives:
        items = [
            f"{tag}: " + ", ".join(f"{d.name or 'sin nombre'} ({d.vendor or '?'})" for d in group)
            for tag, group in sorted(duplicate_drives.items())
        ]
        findings.append(
            _finding(
                "duplicate_drive_tag",
                "warning",
                "Servos/variadores duplicados",
                f"{len(duplicate_drives)} tag(s) de servo/variador están repetidos en el proyecto.",
                items=items,
            )
        )

    # 2) Schematic module/card sheets with no reference in the RESUMEN signals/drives.
    if docs:
        haystack = " ".join(
            [
                *(f"{s.tag} {s.description} {s.module} {s.wire_number} {s.plc_ref} {s.notes}" for s in signals),
                *(f"{d.tag} {d.name} {d.model} {d.reference} {d.ip_address}" for d in drives),
            ]
        ).upper()
        modules = _module_sheets(bookmarks)
        for module in modules:
            if any(_contains_token(haystack, tag) for tag in module["card_tags"]):
                continue
            tags_text = ", ".join(module["card_tags"])
            findings.append(
                _finding(
                    "module_without_resumen",
                    "warning",
                    f"Módulo/tarjeta {module['sheet_code']} del esquema sin referencia en el RESUMEN",
                    f"Hoja {module['sheet_code']} «{module['title']}». Ninguna de las tarjetas {tags_text} aparece en las señales o variadores importados.",
                    items=[tags_text],
                    page=module["page"],
                    doc_id=module["doc_id"],
                    filename=module["filename"],
                    sheet_code=module["sheet_code"],
                )
            )

    # 3) Servos/VFDs in the imported data without a schematic sheet/bookmark.
    missing_drives: list[str] = []
    missing_drive_refs: list[dict[str, Any]] = []
    for drive in drives:
        tag = _norm_space(drive.tag)
        if not tag:
            continue
        leading = re.match(r"^(\d+)", tag)
        leading_num = int(leading.group(1)) if leading else None
        ref = _find_sheet_reference(bookmarks, tag, leading_num)
        if ref is None:
            missing_drives.append(f"{tag} — {drive.name or 'sin descripción'} ({drive.drive_category})")
            missing_drive_refs.append(
                {
                    "tag": tag,
                    "name": drive.name or "",
                    "category": drive.drive_category,
                }
            )
    if missing_drives:
        findings.append(
            _finding(
                "drive_without_sheet",
                "warning",
                "Servos/variadores sin hoja en el esquema",
                f"{len(missing_drives)} servo(s)/variador(es) del RESUMEN no tienen una hoja o marcador localizable en el esquema PDF.",
                items=missing_drives,
            )
        )

    # 4) Basic source availability, so an empty result is not silent.
    if not docs:
        findings.append(
            _finding(
                "no_schematic",
                "info",
                "No hay esquema eléctrico PDF indexado",
                "Sube el PDF del esquema en la pestaña Proyectos para poder cruzar tarjetas, hojas y servos.",
            )
        )
    if not drives:
        findings.append(
            _finding(
                "no_drives",
                "info",
                "No hay servos/variadores importados",
                "Importa el RESUMEN o crea los variadores para comprobar sus hojas en el esquema.",
            )
        )

    counts = {
        "signals": len(signals),
        "drives": len(drives),
        "schematic_docs": len(docs),
        "bookmarks": len(bookmarks),
        "findings": len(findings),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
        "modules_checked": len(_module_sheets(bookmarks)) if docs else 0,
        "module_findings": sum(1 for f in findings if f["code"] == "module_without_resumen"),
        "drive_findings": sum(1 for f in findings if f["code"] == "drive_without_sheet"),
        "duplicate_findings": sum(
            1 for f in findings if f["code"] in ("duplicate_signal_address", "duplicate_plc_ref", "duplicate_drive_tag")
        ),
    }
    return {
        "project_id": project_id,
        "project_name": project.name,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "findings": findings,
    }
