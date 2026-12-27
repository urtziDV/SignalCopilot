"""Audit SEE Electrical PDF schematics.

The SEE Electrical PDF export contains a bookmark for every component/wire and
page text with the valve/cylinder labels.  This auditor focuses on verifiable
pneumatic rules:

* Direction of rod advance (AVANCE / AVANZAR / ADELANTE) must be identified
  with (+) and retract (RETROCESO / RETROCEDER / ATRAS) with (-).
* A double-acting valve block on a circuit sheet must have two distinct wire
  identifiers (one per output).
* The same wire identifier must not be reused by two valve blocks on one sheet.

Electrical wire-label checks are limited to the valve blocks: without the SEE
Electrical netlist, repeated wire references across sheets cannot be
distinguished safely from legitimate cross-references.
"""

from __future__ import annotations

import io
import re
import unicodedata
from typing import Any, Iterable

from pypdf import PdfReader


ADVANCE_LABELS = ("AVANCE", "AVANZAR", "ADELANTE")
RETRACT_LABELS = ("RETROCESO", "RETROCEDER", "ATRAS")
VALVE_BOOKMARK_RE = re.compile(
    r"^\s*-\s*([0-9A-Z]+(?:QC|QB|QM|YV|EV)\d*(?:\.\d+)?)\s*$",
    re.IGNORECASE,
)
COMPONENT_LINE_RE = re.compile(r"^\s*-\s*([0-9][A-Z0-9]*(?:\.\d+)?)\s*$", re.IGNORECASE)
VALVE_TAG_RE = re.compile(r"^[0-9]+(?:QC|QB|QM|YV|EV)[0-9]*(?:\.[0-9]+)?$", re.IGNORECASE)
WIRE_LINE_RE = re.compile(r"^\s*-\s*(W[0-9A-Z]+(?:\.[0-9]+)?[A-Z]?)\s*$", re.IGNORECASE)
POLARITY_RE = re.compile(r"\(\s*([+-])\s*\)")


def _bookmarks(reader: PdfReader) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []

    def walk(items: Any) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item)
                continue
            try:
                title = item.title
                page = reader.get_destination_page_number(item) + 1
            except Exception:
                continue
            found.append((str(title), page))

    try:
        outline = reader.outline
        if outline:
            walk(outline)
    except Exception:
        pass
    return found


def _find_valve_pages(bookmarks: Iterable[tuple[str, int]]) -> list[int]:
    pages = {
        page
        for title, page in bookmarks
        if VALVE_BOOKMARK_RE.match(title)
    }
    return sorted(pages)


def _fallback_pages(bookmarks: Iterable[tuple[str, int]]) -> list[int]:
    """Pages with pneumatic bookmarks when no individual valve bookmark exists."""
    pages: set[int] = set()
    for title, page in bookmarks:
        upper = title.upper()
        if any(
            keyword in upper
            for keyword in ("NEUMATICO", "NEUMATICA", "DISTRIBUIDOR SE", "GRUPO DE MANTENIMIENTO")
        ):
            pages.add(page)
    return sorted(pages)


def _valve_blocks(text: str) -> list[tuple[str, str]]:
    lines = text.splitlines()
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = COMPONENT_LINE_RE.match(line)
        if match:
            tag = match.group(1)
            if not tag.upper().startswith("W"):
                starts.append((index, tag))
    blocks: list[tuple[str, str]] = []
    for position, (start, tag) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
        blocks.append((tag, "\n".join(lines[start:end])))
    return blocks


def _flat(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    normalized = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", "", normalized).upper()


def _direction_state(
    flat: str,
    labels: tuple[str, ...],
    other_labels: tuple[str, ...],
) -> tuple[bool, str | None, str | None]:
    hits = [(flat.find(label), label) for label in labels if flat.find(label) >= 0]
    if not hits:
        return False, None, None
    start, label = min(hits)
    end = len(flat)
    for other in other_labels:
        other_start = flat.find(other, start + len(label))
        if 0 <= other_start < end:
            end = other_start
    match = POLARITY_RE.search(flat[start + len(label) : end])
    return True, label, (match.group(1) if match else None)


def _wires(block: str) -> list[str]:
    wires: list[str] = []
    for line in block.splitlines():
        match = WIRE_LINE_RE.match(line)
        if match:
            wires.append(match.group(1).upper())
    return sorted(set(wires))


def _wires_for_tag(text: str, tag: str) -> list[str]:
    """Find wire labels of a valve anywhere on the sheet.

    SEE Electrical may print a component's wire labels before the valve symbol
    and its AVANCE/RETROCESO descriptions after it, so the wires must not be
    limited to the component text block.
    """
    pattern = re.compile(
        rf"-\s*(W{re.escape(tag)}(?:\.[0-9]+)?[A-Z]?)\b",
        re.IGNORECASE,
    )
    return sorted({match.group(1).upper() for match in pattern.finditer(text)})


def _finding(
    severity: str,
    category: str,
    tag: str,
    address: str,
    page: int,
    message: str,
) -> dict[str, Any]:
    return {
        "severity": severity,
        "category": category,
        "tag": tag,
        "address": address,
        "locations": [f"PDF p.{page}"] if page > 0 else ["PDF"],
        "message": message,
    }


def _summary(findings: list[dict[str, Any]], extra: dict[str, Any]) -> dict[str, Any]:
    by_category: dict[str, int] = {}
    for finding in findings:
        by_category[finding["category"]] = by_category.get(finding["category"], 0) + 1
    return {
        "total_findings": len(findings),
        "critical": sum(1 for item in findings if item["severity"] == "CRITICAL"),
        "warning": sum(1 for item in findings if item["severity"] == "WARNING"),
        "info": sum(1 for item in findings if item["severity"] == "INFO"),
        "by_category": by_category,
        **extra,
    }


def audit_see_electrical_pdf(filename: str, content: bytes) -> dict[str, Any]:
    """Audit a SEE Electrical PDF export and return an AuditReport-compatible dict."""
    if not content.startswith(b"%PDF"):
        raise ValueError("El archivo no es un PDF válido.")

    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError("El PDF está protegido y no se puede analizar.") from exc

    bookmarks = _bookmarks(reader)
    valve_pages = _find_valve_pages(bookmarks)
    if not valve_pages:
        valve_pages = _fallback_pages(bookmarks)

    findings: list[dict[str, Any]] = []
    checked_valves = 0
    pages_with_valves: list[int] = []
    extraction_failures = 0

    for page_number in valve_pages:
        if page_number < 1 or page_number > len(reader.pages):
            continue
        try:
            text = reader.pages[page_number - 1].extract_text() or ""
        except Exception:
            extraction_failures += 1
            continue

        is_layout = "Lay-out de Armario" in text or "Lay-out de armario" in text
        is_circuit = "Esquemas de circuitos" in text
        page_wire_owners: dict[str, list[str]] = {}
        page_has_valve = False

        for tag, block in _valve_blocks(text):
            if not VALVE_TAG_RE.match(tag):
                continue
            flat = _flat(block)
            has_avance, avance_label, avance_polarity = _direction_state(
                flat, ADVANCE_LABELS, RETRACT_LABELS
            )
            has_retroceso, retroceso_label, retroceso_polarity = _direction_state(
                flat, RETRACT_LABELS, ADVANCE_LABELS
            )
            if not has_avance and not has_retroceso:
                continue

            page_has_valve = True
            checked_valves += 1
            wires = _wires_for_tag(text, tag)
            block_wires = _wires(block)
            wire_address = " · ".join(wires) if wires else "sin hilos detectados"

            # A double-acting valve must identify both directions with the
            # correct polarity.  A block with only one direction is treated as
            # a different (e.g. single-acting) device and is not forced.
            if has_avance and has_retroceso:
                if avance_polarity != "+" or retroceso_polarity != "-":
                    if avance_polarity is None or retroceso_polarity is None:
                        findings.append(
                            _finding(
                                "WARNING",
                                "NEUMATICA_POLARIDAD",
                                tag,
                                wire_address,
                                page_number,
                                (
                                    f"Válvula {tag}: la dirección neumática no está identificada con (+)/(-). "
                                    f"{avance_label or 'AVANCE'}={avance_polarity or 'sin marca'}, "
                                    f"{retroceso_label or 'RETROCESO'}={retroceso_polarity or 'sin marca'}. "
                                    "Debe ser avance (+) y retroceso (-)."
                                ),
                            )
                        )
                    elif avance_polarity == retroceso_polarity:
                        findings.append(
                            _finding(
                                "CRITICAL",
                                "NEUMATICA_POLARIDAD",
                                tag,
                                wire_address,
                                page_number,
                                (
                                    f"Válvula {tag}: {avance_label or 'AVANCE'} y "
                                    f"{retroceso_label or 'RETROCESO'} tienen la misma polaridad "
                                    f"({avance_polarity} / {retroceso_polarity}). "
                                    "Debe ser avance (+) y retroceso (-)."
                                ),
                            )
                        )
                    else:
                        findings.append(
                            _finding(
                                "CRITICAL",
                                "NEUMATICA_POLARIDAD",
                                tag,
                                wire_address,
                                page_number,
                                (
                                    f"Válvula {tag}: polaridad neumática invertida. "
                                    f"{avance_label or 'AVANCE'}={avance_polarity}, "
                                    f"{retroceso_label or 'RETROCESO'}={retroceso_polarity}. "
                                    "Debe ser avance (+) y retroceso (-)."
                                ),
                            )
                        )

                if is_circuit and not is_layout:
                    for wire in block_wires:
                        page_wire_owners.setdefault(wire, []).append(tag)
                    if len(wires) < 2:
                        findings.append(
                            _finding(
                                "WARNING",
                                "NEUMATICA_HILO",
                                tag,
                                wire_address,
                                page_number,
                                (
                                    f"Válvula {tag}: no se han encontrado dos identificadores de hilo "
                                    "distintos para las salidas AVANCE y RETROCESO."
                                ),
                            )
                        )

        # Duplicate valve-output wire on the same circuit sheet.
        for wire, owners in page_wire_owners.items():
            if len(owners) > 1:
                findings.append(
                    _finding(
                        "CRITICAL",
                        "NEUMATICA_HILO_DUPLICADO",
                        wire,
                        ",".join(owners),
                        page_number,
                        (
                            f"El hilo {wire} aparece asociado a varias salidas de válvula en la misma hoja: "
                            f"{', '.join(owners)}."
                        ),
                    )
                )

        if page_has_valve:
            pages_with_valves.append(page_number)

    if not valve_pages:
        findings.append(
            _finding(
                "INFO",
                "AUDITORIA_PDF",
                "-",
                "-",
                0,
                (
                    "No se han encontrado bookmarks de válvulas neumáticas en el PDF. "
                    "El esquema debe exportarse desde SEE Electrical con bookmarks de componentes."
                ),
            )
        )
    elif checked_valves == 0:
        findings.append(
            _finding(
                "INFO",
                "AUDITORIA_PDF",
                "-",
                "-",
                0,
                (
                    "No se han encontrado bloques de válvula con etiquetas AVANCE/RETROCESO "
                    "en las páginas con bookmarks de válvula. La regla de polaridad solo se aplica "
                    "cuando el esquema utiliza esa nomenclatura."
                ),
            )
        )

    summary = _summary(
        findings,
        {
            "page_count": len(reader.pages),
            "bookmark_count": len(bookmarks),
            "valve_page_count": len(valve_pages),
            "valve_pages_with_labels": len(pages_with_valves),
            "checked_valves": checked_valves,
            "extraction_failures": extraction_failures,
            "scope": (
                "Bloques de válvula con direcciones AVANCE/AVANZAR/ADELANTE y "
                "RETROCESO/RETROCEDER/ATRAS, e identificación de hilos en PDF SEE Electrical"
            ),
        },
    )
    return {
        "source_type": "see_pdf",
        "filename": filename,
        "format": "SEE Electrical PDF",
        "summary": summary,
        "findings": findings,
    }
