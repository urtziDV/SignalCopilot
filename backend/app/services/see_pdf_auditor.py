"""Audit SEE Electrical PDF schematics.

The SEE Electrical PDF export contains a bookmark for every component/wire and
page text with the valve/cylinder labels.  This auditor focuses on verifiable
pneumatic rules:

* Every pneumatic direction pair must be identified with (+)/(-):
  advance/retract, up/down, open/close, take/return, etc.  The (+) mark always
  identifies the command that extends the cylinder rod (red tube) and the (-)
  mark the command that retracts it (blue tube).  For rod advance, take-out and
  similar actions the sign order is enforced; for ambiguous mounting words such
  as SUBIR/BAJAR or ABRIR/CERRAR, both signs are required but the machine word
  alone cannot decide which physical side is the rod extension.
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


# Each pair: (side A labels, side B labels, side A must be (+) and side B (-)).
# For direction pairs whose mounting varies (SUBIR/BAJAR, ABRIR/CERRAR...),
# only the presence of one (+) and one (-) is required.
DIRECTION_PAIRS: dict[str, tuple[tuple[str, ...], tuple[str, ...], bool]] = {
    "AVANCE/RETROCESO": (
        ("AVANCE", "AVANZAR", "ADELANTE", "EXTENDER"),
        ("RETROCESO", "RETROCEDER", "ATRAS", "RETRAER"),
        True,
    ),
    "SUBIR/BAJAR": (("SUBIR", "ELEVAR"), ("BAJAR", "DESCENDER"), False),
    "ABRIR/CERRAR": (("ABRIR",), ("CERRAR",), False),
    "SACAR/RECOGER": (("SACAR", "SALIR"), ("METER", "RECOGER", "ENTRAR"), True),
}
DIRECTION_LABELS = {
    word: (pair, side)
    for pair, (a_words, b_words, _) in DIRECTION_PAIRS.items()
    for side, words in (("A", a_words), ("B", b_words))
    for word in words
}
VALVE_BOOKMARK_RE = re.compile(
    r"^\s*-\s*([0-9A-Z]+(?:QC|QB|QM|YV|EV)\d*(?:\.\d+)?)\s*$",
    re.IGNORECASE,
)
COMPONENT_LINE_RE = re.compile(r"^\s*-\s*([0-9][A-Z0-9]*(?:\.\d+)?)\s*$", re.IGNORECASE)
VALVE_TAG_RE = re.compile(r"^[0-9]+(?:QC|QB|QM|YV|EV)[0-9]*(?:\.[0-9]+)?$", re.IGNORECASE)
WIRE_LINE_RE = re.compile(r"^\s*-\s*(W[0-9A-Z]+(?:\.[0-9]+)?[A-Z]?)\s*$", re.IGNORECASE)
POLARITY_RE = re.compile(r"\(\s*([+-])\s*\)")
CABLE_ROW_RE = re.compile(r"^(\+.*?)\s+-\s*([^\s]+)\s*(.*)$")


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


def _outline_section_pages(reader: PdfReader, title_prefix: str) -> list[int]:
    """Return the pages under a top-level outline section such as 'Lista de cables'."""
    pages: set[int] = set()

    def walk(items: Any) -> None:
        for index, item in enumerate(items):
            if isinstance(item, list):
                walk(item)
                continue
            try:
                title = str(item.title).strip()
            except Exception:
                continue
            if not title.startswith(title_prefix):
                continue
            try:
                pages.add(reader.get_destination_page_number(item) + 1)
            except Exception:
                pass
            # SEE exports put the detail pages in the sibling list that follows
            # the section bookmark.
            for next_item in items[index + 1 :]:
                if isinstance(next_item, list):
                    for child in next_item:
                        if isinstance(child, list):
                            continue
                        try:
                            pages.add(reader.get_destination_page_number(child) + 1)
                        except Exception:
                            pass
                    break

    try:
        outline = reader.outline
        if outline:
            walk(outline)
    except Exception:
        pass
    return sorted(page for page in pages if page > 0)


def _cable_list_data(
    reader: PdfReader,
) -> tuple[list[int], list[dict[str, Any]], list[tuple[int, str]]]:
    pages = _outline_section_pages(reader, "Lista de cables")
    rows: list[dict[str, Any]] = []
    unparsed: list[tuple[int, str]] = []
    for page_number in pages:
        if page_number < 1 or page_number > len(reader.pages):
            continue
        try:
            text = reader.pages[page_number - 1].extract_text() or ""
        except Exception:
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("+"):
                continue
            match = CABLE_ROW_RE.match(stripped)
            if not match:
                unparsed.append((page_number, stripped[:200]))
                continue
            rows.append(
                {
                    "page": page_number,
                    "location": match.group(1).strip(),
                    "name": match.group(2).strip(),
                    "rest": match.group(3).strip(),
                }
            )
    return pages, rows, unparsed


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


def _direction_hits(flat: str) -> list[dict[str, Any]]:
    """Return every direction label with its nearest polarity marker."""
    raw: list[tuple[int, str]] = []
    for label in DIRECTION_LABELS:
        start = 0
        while True:
            index = flat.find(label, start)
            if index < 0:
                break
            raw.append((index, label))
            start = index + len(label)
    raw.sort()
    hits: list[dict[str, Any]] = []
    for position, (index, label) in enumerate(raw):
        end = raw[position + 1][0] if position + 1 < len(raw) else len(flat)
        segment = flat[index + len(label) : min(end, index + len(label) + 100)]
        match = POLARITY_RE.search(segment)
        pair, side = DIRECTION_LABELS[label]
        hits.append(
            {
                "word": label,
                "pair": pair,
                "side": side,
                "marker": match.group(1) if match else None,
            }
        )
    return hits


def _positioned_words(page: Any) -> list[tuple[float, str]]:
    """Reconstruct text tokens with their horizontal position from a PDF page."""
    chunks: list[tuple[float, float, str]] = []

    def visitor(text: str, _cm: Any, tm: Any, _font_dict: Any, _font_size: Any) -> None:
        for char in text:
            if char.strip():
                chunks.append((float(tm[4]), float(tm[5]), char))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []

    chunks.sort(key=lambda item: (-item[1], item[0]))
    words: list[tuple[float, str]] = []
    line: list[tuple[float, str]] = []
    current_y: float | None = None

    def flush_line(items: list[tuple[float, str]]) -> None:
        if not items:
            return
        items.sort(key=lambda item: item[0])
        chars: list[str] = []
        word_x: float | None = None
        last_x: float | None = None
        for x, char in items:
            if chars and last_x is not None and x - last_x > 120:
                words.append((word_x or 0.0, "".join(chars)))
                chars = []
            if not chars:
                word_x = x
            chars.append(char)
            last_x = x
        if chars:
            words.append((word_x or 0.0, "".join(chars)))

    for x, y, char in chunks:
        if current_y is None or abs(y - current_y) > 5:
            flush_line(line)
            line = []
            current_y = y
        line.append((x, char))
    flush_line(line)
    return words


def _coil_rule_message(
    tag: str,
    hits: list[dict[str, Any]],
    wires: list[str],
    positioned: list[tuple[float, str]],
) -> str | None:
    """Check that coil .1 is next to (+) and coil .2 next to (-).

    The mapping is only evaluated for a single direction pair with one hit per
    side, where the PDF's x positions unambiguously identify which wire belongs
    to which direction label.  Multi-pair manifolds and ambiguous layouts are
    skipped rather than guessed.
    """
    if len(hits) != 2:
        return None
    pair = hits[0].get("pair")
    if hits[1].get("pair") != pair:
        return None
    if {hit.get("side") for hit in hits} != {"A", "B"}:
        return None
    if any(hit.get("marker") is None for hit in hits):
        return None

    coil_wires: dict[str, str] = {}
    for coil in ("1", "2"):
        matches = [wire for wire in wires if wire.endswith(f".{coil}")]
        if len(matches) != 1:
            return None
        coil_wires[coil] = matches[0]

    def wire_x(label: str) -> float | None:
        for x, word in positioned:
            if word.lstrip("-").upper() == label:
                return x
        return None

    x1 = wire_x(coil_wires["1"])
    x2 = wire_x(coil_wires["2"])
    if x1 is None or x2 is None or abs(x1 - x2) < 100:
        return None

    marker_by_word = {hit["word"]: hit["marker"] for hit in hits}
    direction_tokens: list[tuple[float, str]] = []
    labels_by_length = sorted(DIRECTION_LABELS, key=len, reverse=True)
    for x, raw_word in positioned:
        word = _flat(raw_word)
        for label in labels_by_length:
            if word == label or word.startswith(label):
                direction_tokens.append((x, label))
                break
    if len(direction_tokens) < 2:
        return None

    def nearest(x: float) -> tuple[str, str | None] | None:
        ordered = sorted(direction_tokens, key=lambda item: abs(item[0] - x))
        if abs(ordered[0][0] - x) > 2000:
            return None
        if len(ordered) > 1 and abs(ordered[1][0] - x) == abs(ordered[0][0] - x):
            return None
        word = ordered[0][1]
        if word not in marker_by_word:
            return None
        return word, marker_by_word[word]

    first = nearest(x1)
    second = nearest(x2)
    if first is None or second is None or first[0] == second[0]:
        return None
    if first[1] == "+" and second[1] == "-":
        return None

    return (
        f"Válvula {tag}: regla de bobinas incumplida. "
        f"Bobina .1 ({coil_wires['1']}) debe ser (+) y bobina .2 ({coil_wires['2']}) debe ser (-). "
        f"Según el esquema: .1 está junto a {first[0]} ({first[1] or 'sin marca'}); "
        f".2 está junto a {second[0]} ({second[1] or 'sin marca'})."
    )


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


def _audit_cable_list(
    cable_pages: list[int],
    cable_rows: list[dict[str, Any]],
    cable_unparsed: list[tuple[int, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    by_name: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for row in cable_rows:
        name = str(row["name"]).upper()
        location = str(row["location"]).upper()
        by_name.setdefault(name, {}).setdefault(location, []).append(row)

    same_location_duplicates = 0
    cross_location_repeats = 0
    for name, locations in sorted(by_name.items()):
        for location, rows in sorted(locations.items()):
            if len(rows) > 1:
                same_location_duplicates += 1
                pages = ", ".join(str(page) for page in sorted({row["page"] for row in rows}))
                findings.append(
                    _finding(
                        "CRITICAL",
                        "ELECTRICO_CABLE_DUPLICADO",
                        name,
                        location,
                        rows[0]["page"],
                        (
                            f"Cable/hilo {name} repetido {len(rows)} veces en la misma ubicación "
                            f"{location} (hojas {pages}). Revisar duplicidad de identificación."
                        ),
                    )
                )
        if len(locations) > 1:
            cross_location_repeats += 1
            locations_text = ", ".join(sorted(locations))
            first_page = min(row["page"] for rows in locations.values() for row in rows)
            findings.append(
                _finding(
                    "WARNING",
                    "ELECTRICO_CABLE_REPETIDO",
                    name,
                    locations_text,
                    first_page,
                    (
                        f"Cable/hilo {name} aparece en varias ubicaciones: {locations_text}. "
                        "Revisar si es una reutilización válida entre armarios o un duplicado."
                    ),
                )
            )

    for page, line in cable_unparsed:
        findings.append(
            _finding(
                "WARNING",
                "ELECTRICO_CABLE_SIN_IDENTIFICAR",
                "-",
                "-",
                page,
                f"Línea de la Lista de cables no interpretable: {line[:160]}",
            )
        )

    stats = {
        "cable_list_pages": len(cable_pages),
        "cable_list_rows": len(cable_rows),
        "cable_list_locations": len({str(row["location"]).upper() for row in cable_rows}),
        "cable_same_location_duplicates": same_location_duplicates,
        "cable_cross_location_repeats": cross_location_repeats,
        "cable_unparsed_rows": len(cable_unparsed),
    }
    return findings, stats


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
        "page": page,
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
    cable_pages, cable_rows, cable_unparsed = _cable_list_data(reader)

    findings: list[dict[str, Any]] = []
    checked_valves = 0
    checked_pairs = 0
    pages_with_valves: list[int] = []
    extraction_failures = 0

    for page_number in valve_pages:
        if page_number < 1 or page_number > len(reader.pages):
            continue
        page = reader.pages[page_number - 1]
        try:
            text = page.extract_text() or ""
        except Exception:
            extraction_failures += 1
            continue
        positioned_words: list[tuple[float, str]] | None = None

        is_layout = "Lay-out de Armario" in text or "Lay-out de armario" in text
        is_circuit = "Esquemas de circuitos" in text
        page_wire_owners: dict[str, list[str]] = {}
        page_has_valve = False

        for tag, block in _valve_blocks(text):
            if not VALVE_TAG_RE.match(tag):
                continue
            flat = _flat(block)
            hits = _direction_hits(flat)
            if not hits:
                continue

            page_has_valve = True
            checked_valves += 1
            wires = _wires_for_tag(text, tag)
            block_wires = _wires(block)
            wire_address = " · ".join(wires) if wires else "sin hilos detectados"

            issues: list[tuple[str, str]] = []
            has_direction_pair = False
            for pair_name, (_, _, strict_advance) in DIRECTION_PAIRS.items():
                side_a = [hit for hit in hits if hit["pair"] == pair_name and hit["side"] == "A"]
                side_b = [hit for hit in hits if hit["pair"] == pair_name and hit["side"] == "B"]
                if not side_a or not side_b:
                    # A single direction is treated as a single-acting device
                    # (or an incomplete pair that cannot be inferred safely).
                    continue

                has_direction_pair = True
                checked_pairs += 1
                detail = ", ".join(
                    f"{hit['word']}={hit['marker'] or 'sin marca'}"
                    for hit in side_a + side_b
                )
                a_markers = [hit["marker"] for hit in side_a]
                b_markers = [hit["marker"] for hit in side_b]
                all_markers = a_markers + b_markers

                if any(marker is None for marker in all_markers):
                    issues.append(
                        (
                            "WARNING",
                            f"{pair_name}: falta la marca (+) o (-) ({detail}).",
                        )
                    )
                elif strict_advance:
                    if any(marker != "+" for marker in a_markers) or any(
                        marker != "-" for marker in b_markers
                    ):
                        if set(all_markers) == {"+"} or set(all_markers) == {"-"}:
                            issues.append(
                                (
                                    "CRITICAL",
                                    f"{pair_name}: ambas direcciones tienen la misma polaridad "
                                    f"({detail}). Debe ser avance (+) y retroceso (-).",
                                )
                            )
                        else:
                            issues.append(
                                (
                                    "CRITICAL",
                                    f"{pair_name}: polaridad neumática invertida ({detail}). "
                                    "Debe ser avance (+) y retroceso (-).",
                                )
                            )
                elif set(all_markers) != {"+", "-"}:
                    issues.append(
                        (
                            "CRITICAL",
                            f"{pair_name}: las direcciones no tienen una pareja (+)/(-) "
                            f"({detail}). El (+) corresponde a la salida del vástago (tubo rojo) "
                            "y el (-) a la recogida (tubo azul).",
                        )
                    )

            if issues:
                severity = "CRITICAL" if any(item[0] == "CRITICAL" for item in issues) else "WARNING"
                detail = " ".join(text for _, text in issues)
                findings.append(
                    _finding(
                        severity,
                        "NEUMATICA_POLARIDAD",
                        tag,
                        wire_address,
                        page_number,
                        (
                            f"Válvula {tag}: {detail} "
                            "Cada pareja de direcciones neumáticas debe tener una marca (+) "
                            "(salida del vástago, tubo rojo) y una (-) (recogida, tubo azul)."
                        ),
                    )
                )

            # Separate rule: coil .1 must command the red (+) tube and coil .2
            # the blue (-) tube.  The PDF x positions tell which direction label
            # sits next to each wire label.
            if len(hits) == 2:
                if positioned_words is None:
                    positioned_words = _positioned_words(page)
                coil_message = _coil_rule_message(tag, hits, wires, positioned_words)
                if coil_message:
                    findings.append(
                        _finding(
                            "CRITICAL",
                            "NEUMATICA_BOBINA",
                            tag,
                            wire_address,
                            page_number,
                            coil_message,
                        )
                    )

            if has_direction_pair and is_circuit and not is_layout:
                for wire in block_wires:
                    page_wire_owners.setdefault(wire, []).append(tag)
                if len(wires) < 2:
                    orphan_wires = [wire for wire in block_wires if wire not in wires]
                    if orphan_wires:
                        findings.append(
                            _finding(
                                "CRITICAL",
                                "NEUMATICA_HILO",
                                tag,
                                " · ".join(orphan_wires),
                                page_number,
                                (
                                    f"Válvula {tag}: los hilos del bloque no coinciden con la "
                                    f"identificación de la válvula ({' · '.join(orphan_wires)}). "
                                    "Revisar si los hilos pertenecen a otra válvula."
                                ),
                            )
                        )
                    else:
                        findings.append(
                            _finding(
                                "WARNING",
                                "NEUMATICA_HILO",
                                tag,
                                wire_address,
                                page_number,
                                (
                                    f"Válvula {tag}: no se han encontrado dos identificadores de hilo "
                                    "distintos para las dos direcciones neumáticas."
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

    cable_findings, cable_stats = _audit_cable_list(cable_pages, cable_rows, cable_unparsed)
    findings.extend(cable_findings)
    if not cable_pages:
        findings.append(
            _finding(
                "INFO",
                "AUDITORIA_PDF",
                "-",
                "-",
                0,
                (
                    "No se encontró la sección 'Lista de cables' en el PDF. "
                    "La auditoría eléctrica de identificadores de cable/hilo no se pudo ejecutar."
                ),
            )
        )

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
    elif checked_pairs == 0:
        findings.append(
            _finding(
                "INFO",
                "AUDITORIA_PDF",
                "-",
                "-",
                0,
                (
                    "No se han encontrado parejas de dirección neumática con etiquetas "
                    "(por ejemplo SUBIR/BAJAR, ABRIR/CERRAR o AVANCE/RETROCESO) en las páginas "
                    "con bookmarks de válvula. La regla de polaridad solo se aplica a bloques "
                    "que identifican dos direcciones."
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
            "direction_pairs_checked": checked_pairs,
            "extraction_failures": extraction_failures,
            **cable_stats,
            "scope": (
                "Lista de cables de SEE Electrical (identificadores duplicados), "
                "bloques de válvula con parejas de dirección neumática "
                "(AVANCE/RETROCESO, SUBIR/BAJAR, ABRIR/CERRAR, SACAR/RECOGER) "
                "e identificación de hilos en PDF SEE Electrical"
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
