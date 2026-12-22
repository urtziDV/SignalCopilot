import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.db.models import SchematicDocument


SHEET_CODE_RE = re.compile(r"^\s*(\d{1,5}(?:\.[A-Za-z0-9]+)?)\b")
TAG_SHEET_NUM_RE = re.compile(r"(?:^|[_\-\s])(\d{1,4})[A-Z]{1,4}\d*", re.IGNORECASE)
PURE_NUM_RE = re.compile(r"^\d{1,5}$")


def _clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", (title or "").strip()).strip("\x00")


def _extract_sheet_code(title: str) -> tuple[str, int | None]:
    m = SHEET_CODE_RE.match(title)
    if not m:
        return "", None
    code = m.group(1)
    head = code.split(".", 1)[0]
    try:
        return code, int(head)
    except ValueError:
        return code, None


def index_schematic_pdf(pdf_path: Path) -> dict[str, Any]:
    """Read a schematic PDF and extract page count plus flattened bookmark index."""
    reader = PdfReader(str(pdf_path))
    page_count = len(reader.pages)
    bookmarks: list[dict[str, Any]] = []

    def _walk(items: Any, parent_section: str = "", level: int = 0) -> None:
        if not items:
            return
        last_title = parent_section
        for item in items:
            if isinstance(item, list):
                _walk(item, parent_section=last_title, level=level + 1)
                continue
            title = _clean_title(getattr(item, "title", "") or (item.get("/Title", "") if isinstance(item, dict) else ""))
            if not title:
                continue
            page_num = 1
            try:
                p_idx = reader.get_destination_page_number(item)
                if p_idx is not None and p_idx >= 0:
                    page_num = p_idx + 1
            except Exception:
                page_num = 1

            sheet_code, sheet_num = _extract_sheet_code(title)
            bookmarks.append(
                {
                    "title": title,
                    "page": page_num,
                    "sheet_code": sheet_code,
                    "sheet_num": sheet_num,
                    "section": parent_section,
                    "level": level,
                }
            )
            last_title = title

    try:
        outline = reader.outline
    except Exception:
        outline = []

    _walk(outline)

    return {
        "page_count": page_count,
        "bookmark_count": len(bookmarks),
        "bookmarks": bookmarks,
    }


def _extract_candidate_terms(query: str, wire_number: str = "") -> tuple[list[str], list[int]]:
    """Return (text_terms_upper, candidate_sheet_numbers) derived from signal/drive tags."""
    raw_sources = [query or "", wire_number or ""]
    text_terms: list[str] = []
    sheet_nums: list[int] = []

    for src in raw_sources:
        cleaned = src.strip()
        if not cleaned:
            continue
        up = cleaned.upper()
        if up not in text_terms:
            text_terms.append(up)

        # Split compound tags like "IN001_59S1" or "C1 - 316M1"
        for tok in re.split(r"[\s_/\\\-]+", up):
            tok = tok.strip()
            if not tok or tok in ("IN", "OUT"):
                continue
            if re.match(r"^(?:IN|OUT)\d{2,4}$", tok):
                continue
            if len(tok) >= 2 and tok not in text_terms:
                text_terms.append(tok)
            if PURE_NUM_RE.match(tok):
                n = int(tok)
                if 0 < n < 10000 and n not in sheet_nums:
                    sheet_nums.append(n)

        for m in TAG_SHEET_NUM_RE.finditer(up):
            try:
                n = int(m.group(1))
            except ValueError:
                continue
            if 0 < n < 10000 and n not in sheet_nums:
                sheet_nums.append(n)

    return text_terms, sheet_nums


def lookup_schematic_matches(
    docs: list[SchematicDocument],
    query: str = "",
    wire_number: str = "",
    bus_type: str = "",
    bus_node: str = "",
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Score and return best matching schematic bookmark pages across project PDFs."""
    text_terms, sheet_nums = _extract_candidate_terms(query, wire_number)
    bus_up = (bus_type or "").strip().upper()
    node_up = (bus_node or "").strip().upper()

    bus_keywords: list[str] = []
    if bus_up == "ASI":
        bus_keywords = ["NODOS ASI", "AS-I", "ASI"]
    elif bus_up == "IOLINK":
        bus_keywords = ["IO-LINK", "IO LINK", "IOLINK", "LAYOUT COMUNICACIONES"]
    elif bus_up == "CONVEYLINX":
        bus_keywords = ["CONVEYLINX", "PULSEROLLER", "LAYOUT COMUNICACIONES"]

    results: list[dict[str, Any]] = []
    seen_keys: set[tuple[int, int, str]] = set()

    for doc in docs:
        try:
            bookmarks = json.loads(doc.bookmarks_json or "[]")
        except Exception:
            bookmarks = []

        for bm in bookmarks:
            title = str(bm.get("title", ""))
            section = str(bm.get("section", ""))
            title_up = title.upper()
            section_up = section.upper()
            hay = f"{title_up} {section_up}"
            page = int(bm.get("page", 1) or 1)
            sheet_code = str(bm.get("sheet_code", ""))
            sheet_num = bm.get("sheet_num")

            score = 0
            reasons: list[str] = []

            # Exact query phrase match
            q_up = (query or "").strip().upper()
            if q_up and q_up in title_up:
                score += 120
                reasons.append(f"Coincidencia '{query.strip()}'")
            elif q_up and q_up in section_up:
                score += 75
                reasons.append(f"Sección '{query.strip()}'")

            # Token matches
            for term in text_terms:
                if term == q_up:
                    continue
                if len(term) >= 3 and term in title_up:
                    score += 55
                    reasons.append(f"Tag '{term}'")
                elif len(term) >= 3 and term in section_up:
                    score += 25
                    reasons.append(f"Sección '{term}'")

            # IEC leading sheet number inference (e.g., 316M1 -> 0316, IN001_59S1 -> 0059)
            if isinstance(sheet_num, int) and sheet_num in sheet_nums:
                if sheet_nums and sheet_num == sheet_nums[0]:
                    score += 95
                else:
                    score += 70
                reasons.append(f"Hoja IEC {sheet_code or sheet_num}")

            # Bus keyword boost
            for kw in bus_keywords:
                if kw in title_up:
                    score += 45 if not text_terms else 25
                    reasons.append(f"Red {bus_up}")
                    break

            if node_up and len(node_up) >= 2 and node_up in hay:
                score += 35
                reasons.append(f"Nodo {node_up}")

            if score <= 0:
                continue

            # Slightly prefer leaf sheets (with numeric sheet_code) over generic parent headings
            if sheet_code:
                score += 10

            dedup_key = (doc.id, page, title_up)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            results.append(
                {
                    "doc_id": doc.id,
                    "filename": doc.filename,
                    "title": title,
                    "page": page,
                    "sheet_code": sheet_code,
                    "section": section,
                    "match_reason": " · ".join(dict.fromkeys(reasons))[:120],
                    "score": score,
                    "file_url": f"/api/schematics/{doc.id}/file",
                }
            )

    results.sort(key=lambda r: (-r["score"], r["page"]))
    return results[: max(1, min(limit, 50))]
