import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Any

from app.db.models import Signal
from app.services.importer import detect_profile_and_vendor, parse_row_with_mapping, read_tabular_file, suggest_mapping


IO_TAG_RE = re.compile(r"\b((?:DI|DO|AI|AO)_[A-Za-z0-9_]+)\b")
ADDR_RE = re.compile(r"(%[IQ][WDXB]?\d+(?:\.\d+)?)")
ST_ASSIGN_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*:=")
L5X_WRITE_RE = re.compile(r"\b(?:OTE|OTL|OTU)\(\s*([A-Za-z_][A-Za-z0-9_.:]*)\s*\)")
L5X_MOV_RE = re.compile(r"\bMOV\(\s*[^,]+,\s*([A-Za-z_][A-Za-z0-9_.:]*)\s*\)")
L5X_READ_RE = re.compile(r"\b(?:XIC|XIO|ONS|OSR|OSF)\(\s*([A-Za-z_][A-Za-z0-9_.:]*)\s*\)")


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _norm_addr(addr: str) -> str:
    return re.sub(r"\s+", "", (addr or "").upper())


def _extract_xml_references(content: bytes) -> tuple[str, dict[str, set[str]], dict[str, set[str]]]:
    """Return (format_name, writes_by_symbol, reads_by_symbol), each mapping symbol -> set of 'Block / Net'."""
    text = content.decode("utf-8-sig", errors="replace")
    root = ET.fromstring(text)
    root_name = _strip_ns(root.tag).lower()

    is_l5x = "rslogix5000content" in root_name
    is_plcopen = "project" in root_name or any(_strip_ns(el.tag).lower() in ("pou", "pous", "body") for el in root.iter())
    is_tia = "document" in root_name or any(_strip_ns(el.tag).lower() in ("sw.blocks.fb", "sw.blocks.fc", "sw.blocks.ob", "flgnet", "compileunit") for el in root.iter())

    fmt = "rockwell_l5x" if is_l5x else "tia_openness_xml" if is_tia else "plcopen_xml" if is_plcopen else "generic_xml"
    writes: dict[str, set[str]] = defaultdict(set)
    reads: dict[str, set[str]] = defaultdict(set)

    # Track blocks and networks by walking recursively
    def walk(elem: ET.Element, block: str, network: str) -> None:
        tag = _strip_ns(elem.tag)
        tag_l = tag.lower()
        cur_block = block
        cur_net = network

        if tag_l in ("sw.blocks.fb", "sw.blocks.fc", "sw.blocks.ob", "pou", "routine"):
            cur_block = elem.attrib.get("name") or elem.attrib.get("Name") or cur_block
            for ch in elem:
                if _strip_ns(ch.tag).lower() == "attributelist":
                    for sub in ch:
                        if _strip_ns(sub.tag).lower() == "name" and sub.text:
                            cur_block = sub.text.strip()
        elif tag_l in ("sw.blocks.compileunit", "compileunit", "network", "rung"):
            cur_net = (
                elem.attrib.get("name")
                or elem.attrib.get("Name")
                or (f"Rung {elem.attrib['Number']}" if "Number" in elem.attrib else None)
                or elem.attrib.get("ID")
                or cur_net
            )
            for ch in elem:
                if _strip_ns(ch.tag).lower() == "attributelist":
                    for sub in ch:
                        if _strip_ns(sub.tag).lower() == "name" and sub.text:
                            cur_net = sub.text.strip()

        loc = f"{cur_block} / {cur_net}" if cur_net else cur_block

        # 1) TIA Openness FlgNet <Access><Symbol><Component Name="..."/></Symbol></Access>
        if tag_l == "component":
            name = elem.attrib.get("Name") or elem.attrib.get("name")
            if name:
                role = (elem.attrib.get("role") or "").lower()
                if role == "write":
                    writes[name].add(loc)
                else:
                    reads[name].add(loc)

        # 2) Explicit Coil / Write tags (custom or TIA-simplified)
        if tag_l in ("coil", "scoil", "rcoil", "output"):
            sym = elem.attrib.get("symbol") or elem.attrib.get("name") or elem.attrib.get("Name")
            if sym:
                writes[sym].add(loc)
            for sub in elem.iter():
                if _strip_ns(sub.tag).lower() == "variable" and sub.text:
                    writes[sub.text.strip()].add(loc)

        # 3) TIA FlgNet explicit <Part Name="Coil|SCoil|RCoil" Target="...">
        if tag_l == "part":
            pname = (elem.attrib.get("Name") or "").lower()
            target = elem.attrib.get("Target") or elem.attrib.get("target")
            if pname in ("coil", "scoil", "rcoil", "assign", "move") and target:
                writes[target].add(loc)

        # 4) PLCopen <variable> text
        if tag_l == "variable" and elem.text and elem.text.strip():
            reads[elem.text.strip()].add(loc)

        # 5) ST / SCL / Rockwell L5X Rung text blocks
        if tag_l in ("st", "structuredtext", "scl", "text", "xhtml") and elem.text and elem.text.strip():
            body = elem.text
            for m in ST_ASSIGN_RE.finditer(body):
                lhs = m.group(1)
                writes[lhs].add(loc)
                reads[lhs].add(loc)
            for m in L5X_WRITE_RE.finditer(body):
                sym = m.group(1)
                writes[sym].add(loc)
                reads[sym].add(loc)
            for m in L5X_MOV_RE.finditer(body):
                sym = m.group(1)
                writes[sym].add(loc)
                reads[sym].add(loc)
            for m in L5X_READ_RE.finditer(body):
                reads[m.group(1)].add(loc)
            for m in IO_TAG_RE.finditer(body):
                reads[m.group(1)].add(loc)
            for m in ADDR_RE.finditer(body):
                reads[m.group(1)].add(loc)

        for child in elem:
            walk(child, cur_block, cur_net)

    walk(root, "Main", "")
    return fmt, writes, reads


def _build_summary(findings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "total_findings": len(findings),
        "critical": sum(1 for f in findings if f["severity"] == "CRITICAL"),
        "warning": sum(1 for f in findings if f["severity"] == "WARNING"),
        "info": sum(1 for f in findings if f["severity"] == "INFO"),
        "by_category": {
            cat: sum(1 for f in findings if f["category"] == cat)
            for cat in sorted({f["category"] for f in findings})
        },
    }


def audit_plc_xml(filename: str, content: bytes, project_signals: list[Signal]) -> dict[str, Any]:
    fmt, writes, reads = _extract_xml_references(content)
    by_tag = {s.tag: s for s in project_signals}
    by_addr = {_norm_addr(s.address): s for s in project_signals if s.address}

    all_refs = set(writes.keys()) | set(reads.keys())
    findings: list[dict[str, Any]] = []

    # 1. Double coils on physical outputs
    for sym, locs in sorted(writes.items()):
        sig = by_tag.get(sym) or by_addr.get(_norm_addr(sym))
        is_output = (
            (sig is not None and sig.io_type in ("DO", "AO"))
            or sym.upper().startswith(("DO_", "AO_", "%Q", "%PQ", "Q_"))
        )
        if is_output and len(locs) >= 2:
            findings.append(
                {
                    "severity": "CRITICAL",
                    "category": "DOUBLE_COIL",
                    "tag": sig.tag if sig else sym,
                    "address": sig.address if sig else (sym if sym.startswith("%") else ""),
                    "locations": sorted(locs),
                    "message": f"Posible doble escritura sobre salida física en {len(locs)} ubicaciones distintas.",
                }
            )

    # 2. Declared I/O signals never referenced in logic
    for sig in project_signals:
        if sig.tag not in all_refs and _norm_addr(sig.address) not in {_norm_addr(r) for r in all_refs}:
            findings.append(
                {
                    "severity": "WARNING",
                    "category": "UNUSED_IO",
                    "tag": sig.tag,
                    "address": sig.address,
                    "locations": [],
                    "message": f"Señal {sig.io_type} declarada en la tabla del proyecto pero no referenciada en el XML.",
                }
            )
        elif not sig.description.strip() or not sig.address.strip():
            findings.append(
                {
                    "severity": "INFO",
                    "category": "MISSING_METADATA",
                    "tag": sig.tag,
                    "address": sig.address,
                    "locations": sorted(writes.get(sig.tag, set()) | reads.get(sig.tag, set())),
                    "message": "Señal usada en lógica pero le falta descripción o dirección física.",
                }
            )

    # 3. I/O-like symbols referenced in XML missing from project table
    for sym in sorted(all_refs):
        if sym in by_tag or _norm_addr(sym) in by_addr:
            continue
        if IO_TAG_RE.fullmatch(sym) or sym.startswith(("%I", "%Q")):
            locs = sorted(writes.get(sym, set()) | reads.get(sym, set()))
            findings.append(
                {
                    "severity": "WARNING",
                    "category": "UNDECLARED_TAG",
                    "tag": sym,
                    "address": sym if sym.startswith("%") else "",
                    "locations": locs,
                    "message": "Variable tipo E/S usada en la lógica XML pero ausente en la tabla de señales del proyecto.",
                }
            )

    severity_rank = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: (severity_rank.get(f["severity"], 9), f["category"], f["tag"]))

    summary = _build_summary(findings)
    summary["format"] = fmt
    summary["referenced_symbols"] = len(all_refs)
    summary["write_symbols"] = len(writes)

    return {
        "source_type": "rockwell_l5x" if fmt == "rockwell_l5x" else "tia_xml" if fmt == "tia_openness_xml" else "sysmac_xml",
        "filename": filename,
        "format": fmt,
        "summary": summary,
        "findings": findings,
    }


def compare_with_eplan(filename: str, content: bytes, project_signals: list[Signal]) -> dict[str, Any]:
    headers, rows, _sheets, _active = read_tabular_file(filename, content)
    profile, _vendor = detect_profile_and_vendor(headers, rows)
    ecad_label = "SEE Electrical" if profile == "see_electrical" else "Eplan"
    ecad_fmt = "see_electrical_csv_xlsx" if profile == "see_electrical" else "eplan_xlsx_csv"
    mapping = suggest_mapping(headers)
    if not mapping.get("tag"):
        raise ValueError(f"El archivo {ecad_label} no contiene una columna de Tag/Mnemónico reconocible.")

    eplan_by_tag: dict[str, dict[str, Any]] = {}
    for row in rows:
        parsed = parse_row_with_mapping(row, mapping, "siemens")
        if parsed:
            eplan_by_tag[parsed["tag"]] = parsed

    plc_by_tag = {s.tag: s for s in project_signals}
    findings: list[dict[str, Any]] = []

    # Check ECAD (Eplan / SEE Electrical) -> PLC
    for tag, ep in sorted(eplan_by_tag.items()):
        plc = plc_by_tag.get(tag)
        if plc is None:
            findings.append(
                {
                    "severity": "CRITICAL",
                    "category": "MISSING_IN_PLC",
                    "tag": tag,
                    "address": ep.get("address", ""),
                    "locations": [ep.get("cabinet", "") or ecad_label],
                    "message": f"Presente en {ecad_label} ({ep.get('address') or '-'}) pero falta en la tabla PLC.",
                }
            )
            continue

        if ep.get("address") and plc.address and _norm_addr(ep["address"]) != _norm_addr(plc.address):
            findings.append(
                {
                    "severity": "CRITICAL",
                    "category": "ADDRESS_MISMATCH",
                    "tag": tag,
                    "address": f"PLC {plc.address} vs {ecad_label} {ep['address']}",
                    "locations": [plc.cabinet or ep.get("cabinet", "") or "Cruce"],
                    "message": f"Dirección distinta: PLC tiene {plc.address} y {ecad_label} tiene {ep['address']}.",
                }
            )

        if ep.get("io_type") and ep["io_type"] != plc.io_type:
            findings.append(
                {
                    "severity": "CRITICAL",
                    "category": "IOTYPE_MISMATCH",
                    "tag": tag,
                    "address": plc.address,
                    "locations": [plc.cabinet or "Cruce"],
                    "message": f"Tipo E/S distinto: PLC es {plc.io_type} y {ecad_label} es {ep['io_type']}.",
                }
            )

        if plc.io_type == "DI" and ep.get("normal_state") and ep["normal_state"] != plc.normal_state:
            findings.append(
                {
                    "severity": "WARNING",
                    "category": "LOGIC_MISMATCH",
                    "tag": tag,
                    "address": plc.address,
                    "locations": [plc.cabinet or "Cruce"],
                    "message": f"Lógica NO/NC distinta: PLC es {plc.normal_state} y {ecad_label} es {ep['normal_state']}.",
                }
            )

    # Check PLC -> ECAD
    for tag, plc in sorted(plc_by_tag.items()):
        if tag not in eplan_by_tag:
            findings.append(
                {
                    "severity": "WARNING",
                    "category": "MISSING_IN_EPLAN",
                    "tag": tag,
                    "address": plc.address,
                    "locations": [plc.cabinet or "PLC"],
                    "message": f"Presente en la tabla PLC ({plc.address}) pero no aparece en el listado eléctrico ({ecad_label}).",
                }
            )

    severity_rank = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: (severity_rank.get(f["severity"], 9), f["category"], f["tag"]))

    summary = _build_summary(findings)
    summary["eplan_rows"] = len(eplan_by_tag)
    summary["plc_signals"] = len(plc_by_tag)
    summary["ecad_profile"] = profile

    return {
        "source_type": "eplan_compare",
        "filename": filename,
        "format": ecad_fmt,
        "summary": summary,
        "findings": findings,
    }
