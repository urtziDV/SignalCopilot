"""Auto-detect brake / thermistor presence for motor assets.

Two sources are used:
  * PDF schematic pages whose bookmarks mention the drive tag (page text via pypdf)
  * Project signals whose tag/description mentions the drive tag or a distinctive
    name token together with brake/thermal keywords.

Results are evidence only: OK/NOK verification is never persisted automatically.
"""

from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from typing import Any

from pypdf import PdfReader
from sqlalchemy import select

from app.db.models import DriveAsset, SchematicDocument, Signal

BRAKE_TERMS = ("freno", "brake")
THERMAL_TERMS = (
    "termico",
    "termistor",
    "thermal",
    "ptc",
    "kty",
    "bimetal",
    "bimetalico",
    "guardamotor",
    "guarda motor",
    "rele termico",
    "sonda termica",
)
STOP_TOKENS = {
    "servo",
    "motor",
    "motores",
    "variador",
    "variadores",
    "cinta",
    "cintas",
    "eje",
    "mesa",
    "puesto",
    "salida",
    "entrada",
    "demo",
    "principal",
    "traslacion",
}


def _fold(text: str) -> str:
    text = (text or "").lower()
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _first_term(text: str, terms: tuple[str, ...]) -> str:
    folded = _fold(text)
    for term in terms:
        if term in folded:
            return term
    return ""


def _snippet(text: str, term: str, radius: int = 70) -> str:
    folded = _fold(text)
    idx = folded.find(term)
    if idx < 0:
        return " ".join(text[: 2 * radius].split())
    raw_idx = max(0, min(len(text), idx))
    # Folded accents can change length slightly; use a generous raw window.
    start = max(0, raw_idx - radius)
    end = min(len(text), raw_idx + len(term) + radius)
    return " ".join(text[start:end].split())


def _drive_tokens(drive: dict[str, Any]) -> list[str]:
    tokens: list[str] = []
    raw_values = [drive.get("tag", ""), drive.get("plc_ref", ""), drive.get("name", "")]
    for value in raw_values:
        whole = _fold(value).replace(".", "")
        if whole:
            tokens.append(whole)
        for token in re.findall(r"[a-z0-9]+", _fold(value)):
            if len(token) >= 3 and token not in STOP_TOKENS and token not in tokens:
                tokens.append(token)
    return tokens


def _signal_evidence(drive: dict[str, Any], signals: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    tokens = _drive_tokens(drive)
    brake: list[dict[str, Any]] = []
    thermal: list[dict[str, Any]] = []
    if not tokens:
        return {"brake": brake, "thermal": thermal}
    tag_fold = _fold(drive.get("tag", ""))
    for sig in signals:
        text = f"{sig.get('tag', '')} {sig.get('description', '')}"
        folded = _fold(text)
        if not (tag_fold and tag_fold in folded) and not any(t in folded for t in tokens):
            continue
        source = {
            "type": "signal",
            "signal_id": sig.get("id"),
            "tag": sig.get("tag", ""),
            "description": sig.get("description", ""),
            "evidence": text.strip(),
        }
        if _first_term(text, BRAKE_TERMS) and len(brake) < 4:
            brake.append(source)
        if _first_term(text, THERMAL_TERMS) and len(thermal) < 4:
            thermal.append(source)
    return {"brake": brake, "thermal": thermal}


def _collect_bookmarks(docs: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    result: dict[int, list[dict[str, Any]]] = {}
    for doc in docs:
        try:
            bms = json.loads(doc.get("bookmarks_json") or "[]")
            result[int(doc["id"])] = bms if isinstance(bms, list) else []
        except Exception:
            result[int(doc["id"])] = []
    return result


def _bookmark_matches(tag: str, bookmarks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tag_fold = _fold(tag)
    if not tag_fold:
        return []
    matches: list[dict[str, Any]] = []
    for bm in bookmarks:
        title = str(bm.get("title") or "")
        if tag_fold not in _fold(title):
            continue
        matches.append(
            {
                "title": title,
                "page": int(bm.get("page") or 1),
                "sheet_code": bm.get("sheet_code") or "",
                "section": bm.get("section") or "",
            }
        )
    return matches


class _PdfTextCache:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = {int(d["id"]): d for d in docs}
        self.readers: dict[int, Any] = {}
        self.texts: dict[tuple[int, int], str] = {}

    def page_text(self, doc_id: int, page: int) -> str:
        key = (doc_id, page)
        if key in self.texts:
            return self.texts[key]
        if doc_id not in self.readers:
            doc = self.docs.get(doc_id) or {}
            try:
                self.readers[doc_id] = PdfReader(str(doc.get("stored_path") or ""))
            except Exception:
                self.readers[doc_id] = None
        reader = self.readers.get(doc_id)
        text = ""
        if reader is not None:
            try:
                if 1 <= page <= len(reader.pages):
                    text = reader.pages[page - 1].extract_text() or ""
            except Exception:
                text = ""
        self.texts[key] = text
        return text


def _link_rank(tag: str, match: dict[str, Any]) -> tuple[int, int]:
    """Lower is better: prefer the component page, not cable lists or graphic lists."""
    title = _fold(match.get("title") or "")
    section = _fold(match.get("section") or "")
    tag_fold = _fold(tag)
    is_list = "planodecables" in section or "listagrafica" in section or "listagra" in section
    is_component_symbol = title.startswith(f"-{tag_fold}") or f"-{tag_fold}" in title.split()
    if is_component_symbol and not is_list:
        rank = 0
    elif not is_list:
        rank = 1
    else:
        rank = 2
    return (rank, int(match.get("page") or 1))


def _detect_sync(
    drives: list[dict[str, Any]],
    signals: list[dict[str, Any]],
    docs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    bookmarks_by_doc = _collect_bookmarks(docs)
    cache = _PdfTextCache(docs)
    results: list[dict[str, Any]] = []

    for drive in drives:
        tag = drive.get("tag", "")
        evidence = _signal_evidence(drive, signals)
        matches: list[dict[str, Any]] = []
        for doc in docs:
            doc_id = int(doc["id"])
            for match in _bookmark_matches(tag, bookmarks_by_doc.get(doc_id, [])):
                matches.append(
                    {
                        **match,
                        "doc_id": doc_id,
                        "filename": doc.get("filename") or "",
                    }
                )

        # Explore only pages whose bookmarks mention the drive tag, best component page first.
        seen_pages: set[tuple[int, int]] = set()
        page_matches: list[dict[str, Any]] = []
        for match in sorted(matches, key=lambda m: (_link_rank(tag, m), m.get("doc_id") or 0)):
            key = (int(match["doc_id"]), int(match["page"]))
            if key in seen_pages:
                continue
            seen_pages.add(key)
            page_matches.append(match)
            if len(page_matches) >= 3:
                break

        detected_pages: list[tuple[str, dict[str, Any]]] = []
        for match in page_matches:
            text = cache.page_text(int(match["doc_id"]), int(match["page"]))
            if not text:
                continue
            brake_term = _first_term(text, BRAKE_TERMS)
            if brake_term and len(evidence["brake"]) < 4:
                evidence["brake"].append(
                    {
                        "type": "schematic",
                        "doc_id": match["doc_id"],
                        "filename": match["filename"],
                        "page": match["page"],
                        "title": match["title"],
                        "evidence": _snippet(text, brake_term),
                    }
                )
                detected_pages.append(("brake", match))
            thermal_term = _first_term(text, THERMAL_TERMS)
            if thermal_term and len(evidence["thermal"]) < 4:
                evidence["thermal"].append(
                    {
                        "type": "schematic",
                        "doc_id": match["doc_id"],
                        "filename": match["filename"],
                        "page": match["page"],
                        "title": match["title"],
                        "evidence": _snippet(text, thermal_term),
                    }
                )
                detected_pages.append(("thermal", match))

        # Link to the page with the best detection evidence, otherwise to the best component bookmark.
        link_source = None
        if detected_pages:
            link_source = min(detected_pages, key=lambda pair: _link_rank(tag, pair[1]))[1]
        elif matches:
            link_source = sorted(matches, key=lambda m: _link_rank(tag, m))[0]

        hints: list[str] = []
        if drive.get("vertical_axis") and not evidence["brake"]:
            hints.append("Eje vertical: revisa el freno de retención en el esquema (no detectado automáticamente).")

        results.append(
            {
                "drive_id": drive.get("id"),
                "tag": tag,
                "schematic": (
                    {
                        "doc_id": link_source["doc_id"],
                        "filename": link_source["filename"],
                        "page": link_source["page"],
                        "title": link_source["title"],
                        "sheet_code": link_source.get("sheet_code") or "",
                        "section": link_source.get("section") or "",
                    }
                    if link_source
                    else None
                ),
                "brake": {
                    "detected": bool(evidence["brake"]),
                    "confidence": (
                        "high"
                        if any(s.get("type") == "schematic" for s in evidence["brake"])
                        else "medium"
                        if evidence["brake"]
                        else "none"
                    ),
                    "sources": evidence["brake"],
                    "hints": hints,
                },
                "thermal": {
                    "detected": bool(evidence["thermal"]),
                    "confidence": (
                        "high"
                        if any(s.get("type") == "schematic" for s in evidence["thermal"])
                        else "medium"
                        if evidence["thermal"]
                        else "none"
                    ),
                    "sources": evidence["thermal"],
                    "hints": [],
                },
            }
        )
    return results


async def detect_drive_features(db, project_id: int) -> dict[str, Any]:
    drive_rows = list(
        (await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id).order_by(DriveAsset.tag)))
        .scalars()
        .all()
    )
    signal_rows = list(
        (await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.id)))
        .scalars()
        .all()
    )
    doc_rows = list(
        (
            await db.execute(
                select(SchematicDocument)
                .where(SchematicDocument.project_id == project_id)
                .order_by(SchematicDocument.id)
            )
        )
        .scalars()
        .all()
    )
    drives = [
        {
            "id": d.id,
            "tag": d.tag,
            "name": d.name,
            "plc_ref": d.plc_ref,
            "vertical_axis": bool(d.vertical_axis),
            "drive_category": d.drive_category,
        }
        for d in drive_rows
    ]
    signals = [
        {"id": s.id, "tag": s.tag, "description": s.description, "plc_ref": s.plc_ref}
        for s in signal_rows
    ]
    docs = [
        {
            "id": d.id,
            "filename": d.filename,
            "stored_path": d.stored_path,
            "bookmarks_json": d.bookmarks_json,
        }
        for d in doc_rows
    ]
    drives_result = await asyncio.to_thread(_detect_sync, drives, signals, docs)
    return {
        "drives": drives_result,
        "schematic_document_count": len(docs),
    }
