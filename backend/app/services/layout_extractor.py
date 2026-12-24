"""Extract element positions from the LAYOUT pages of an electrical schematic PDF.

The layout sheets use the same nomenclature as the project: symbols are labelled
with tags like -406B4, -43QC1 or -3M1.  We locate those labels in the PDF text
layer (in page coordinates) and return one position per matching project node.
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from pypdf import PdfReader

BAD_LAYOUT_WORDS = (
    "ARMARIO",
    "COMUNICACION",
    "BOTONERA",
    "EXTERIOR",
    "INTERIOR",
    "PANTALLA",
)


def clean_variant(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


def layout_page_candidates(bookmarks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return machine layout sheets (not cabinet/communications layouts)."""
    pages: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    for bm in bookmarks:
        title = str(bm.get("title") or "")
        section = str(bm.get("section") or "")
        hay = f"{title} {section}".upper()
        if "LAYOUT" not in hay:
            continue
        is_install = "LAYOUT INSTALACION" in hay or "LAYOUT DE INSTALACION" in hay
        if not is_install and any(bad in hay for bad in BAD_LAYOUT_WORDS):
            continue
        try:
            page = int(bm.get("page") or 0)
        except (TypeError, ValueError):
            continue
        if page <= 0 or page in seen:
            continue
        seen.add(page)
        pages.append({"page": page, "title": title, "section": section})
    pages.sort(key=lambda p: p["page"])
    return pages


def _page_lines(reader: PdfReader, page_number: int) -> list[dict[str, Any]]:
    page = reader.pages[page_number - 1]
    chunks: list[tuple[str, float, float]] = []

    def visitor(text: str, cm: Any, tm: Any, font_dict: Any, font_size: Any) -> None:
        if not text:
            return
        for ch in text:
            if ch and not ch.isspace():
                chunks.append((ch.upper(), float(tm[4]), float(tm[5])))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []

    grouped: dict[float, list[tuple[float, str]]] = defaultdict(list)
    for ch, x, y in chunks:
        grouped[round(y, 1)].append((x, ch))

    lines: list[dict[str, Any]] = []
    for y, items in grouped.items():
        items.sort(key=lambda pair: pair[0])
        chars = "".join(ch for _x, ch in items)
        xs = [x for x, _ch in items]
        lines.append({"y": y, "chars": chars, "xs": xs, "text": chars})
    return lines


def extract_layout_positions(
    pdf_pages: list[dict[str, Any]],
    variants: dict[str, list[str]],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Extract (normalized) positions for project nodes from layout pages.

    ``pdf_pages`` items contain ``doc_id``, ``path``, ``page`` and ``title``.
    ``variants`` maps a project node_key to its candidate nomenclatures.
    Returns (positions_by_node_key, page_stats).
    """
    variant_map: dict[str, list[str]] = {}
    for node_key, raw_variants in variants.items():
        for raw in raw_variants:
            cleaned = clean_variant(raw)
            if len(cleaned) < 3:
                continue
            variant_map.setdefault(cleaned, [])
            if node_key not in variant_map[cleaned]:
                variant_map[cleaned].append(node_key)
    if not variant_map or not pdf_pages:
        return {}, []

    alternation = "|".join(sorted((re.escape(v) for v in variant_map), key=len, reverse=True))
    match_re = re.compile(rf"(?<![A-Z0-9])({alternation})(?![A-Z0-9])")

    by_doc: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for page_info in pdf_pages:
        by_doc[int(page_info["doc_id"])].append(page_info)

    page_hits: dict[tuple[int, int], dict[str, dict[str, Any]]] = {}
    page_stats: list[dict[str, Any]] = []

    for doc_id, pages in by_doc.items():
        path = Path(str(pages[0]["path"]))
        if not path.exists():
            continue
        try:
            reader = PdfReader(str(path))
        except Exception:
            continue
        for info in pages:
            page_no = int(info["page"])
            if page_no < 1 or page_no > len(reader.pages):
                continue
            hits: dict[str, dict[str, Any]] = {}
            lines = _page_lines(reader, page_no)
            for line in lines:
                text = line["chars"]
                xs = line["xs"]
                for match in match_re.finditer(text):
                    variant = match.group(1)
                    node_keys = variant_map.get(variant, [])
                    if not node_keys:
                        continue
                    start_x = xs[match.start()] if match.start() < len(xs) else 0.0
                    end_x = xs[match.end() - 1] if match.end() - 1 < len(xs) else start_x
                    position = {
                        "raw_x": (start_x + end_x) / 2.0,
                        "raw_y": line["y"],
                        "page": page_no,
                        "title": str(info.get("title") or ""),
                    }
                    for node_key in node_keys:
                        hits.setdefault(node_key, position)
            if hits:
                page_hits[(doc_id, page_no)] = hits
            page_stats.append(
                {
                    "doc_id": doc_id,
                    "page": page_no,
                    "title": str(info.get("title") or ""),
                    "matches": len(hits),
                }
            )

    # Prefer the page with the most matched tags, then the earliest page.
    ordered_pages = sorted(
        page_hits.items(),
        key=lambda kv: (-len(kv[1]), kv[0][1]),
    )
    chosen: dict[str, dict[str, Any]] = {}
    for (doc_id, page_no), hits in ordered_pages:
        for node_key, pos in hits.items():
            if node_key not in chosen:
                chosen[node_key] = {**pos, "doc_id": doc_id, "page": page_no}

    if not chosen:
        return {}, page_stats

    xs_all = [pos["raw_x"] for pos in chosen.values()]
    ys_all = [pos["raw_y"] for pos in chosen.values()]
    min_x, max_x = min(xs_all), max(xs_all)
    min_y, max_y = min(ys_all), max(ys_all)
    span_x = max(max_x - min_x, 1.0)
    span_y = max(max_y - min_y, 1.0)

    positions: dict[str, dict[str, Any]] = {}
    for node_key, pos in chosen.items():
        x_norm = 50.0 + 900.0 * ((pos["raw_x"] - min_x) / span_x)
        # PDF y grows upward in our extracted text; place top of the sheet at top
        # of the scene by reversing it.
        y_norm = 50.0 + 900.0 * ((max_y - pos["raw_y"]) / span_y)
        positions[node_key] = {
            "x": round(x_norm, 1),
            "y": round(y_norm, 1),
            "page": pos["page"],
            "doc_id": pos["doc_id"],
        }
    return positions, page_stats
