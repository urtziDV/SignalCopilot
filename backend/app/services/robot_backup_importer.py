"""Extract robot I/O signals from controller backups and cross-check them with the PLC list.

Supported patterns (best effort, text-based, no vendor SDK required):
  * ABB RAPID / EIO.cfg: -Name "x" -Type "DI", SIGNAL declarations
  * KUKA KRL: SIGNAL name $IN[n] / $OUT[n] / $ANIN[n] / $ANOUT[n]
  * Fanuc: DI[n], DO[n], RI[n], RO[n], UI[n], UO[n], GI[n], GO[n] references
  * Kawasaki AS: SIGNAL name[,number] declarations
  * Generic: any of the above patterns
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any

from app.services.robot_templates import BRAND_TEMPLATES, suggest_role

MAX_FILES = 500
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 40 * 1024 * 1024

TEXT_EXTENSIONS = {
    ".txt", ".cfg", ".mod", ".sys", ".dat", ".src", ".ls", ".kl", ".vr",
    ".as", ".pg", ".csv", ".xml", ".prg", ".sub", ".ini", ".log", "",
}

IO_KINDS = ("DI", "DO", "RI", "RO", "UI", "UO", "GI", "GO", "AI", "AO")

_KUKA_DECL_RE = re.compile(
    r"\bSIGNAL\s+([A-Za-z_]\w*)\s+\$(IN|OUT|ANIN|ANOUT)\s*\[\s*(\d+)\s*\]", re.IGNORECASE
)
_KUKA_REF_RE = re.compile(r"\$(IN|OUT|ANIN|ANOUT)\s*\[\s*(\d+)\s*\]", re.IGNORECASE)
_FANUC_REF_RE = re.compile(
    r"\b(DI|DO|RI|RO|UI|UO|GI|GO|AI|AO)\s*\[\s*(\d+)\s*\]", re.IGNORECASE
)
_KAWASAKI_SIGNAL_RE = re.compile(r"\bSIGNAL\s+([A-Za-z_]\w*)\s*(?:,\s*(\d+))?", re.IGNORECASE)
_KAWASAKI_PROGRAM_RE = re.compile(r"^\s*[.\-]\s*PROGRAM\s+([A-Za-z_][\w.]*)", re.IGNORECASE)
_KAWASAKI_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_]\w*(?:\[[^\]]*\])?)\s*=\s*(-?\d+)\s*(?:;(.*))?$")
_KAWASAKI_SIGNAL_NUM_RE = re.compile(r"\bSIGNAL\s+(-?\d+)\b", re.IGNORECASE)
_KAWASAKI_SIG_READ_RE = re.compile(r"\bSIG\s*\(\s*(\d+)\s*\)", re.IGNORECASE)
_KAWASAKI_SIG_NAME_RE = re.compile(r"\b(?:SIG|SIGNAL)\s*\(\s*([A-Za-z_]\w*)\s*\)", re.IGNORECASE)
_ABB_TYPE_RE = re.compile(r"-\s*(?:Type|SignalType)\s+\"([A-Za-z]+)\"", re.IGNORECASE)
_ABB_NAME_RE = re.compile(r"-\s*Name\s+\"([^\"]+)\"", re.IGNORECASE)
_ABB_SIGNAL_RE = re.compile(r"\bSIGNAL\s+([A-Za-z_]\w*)", re.IGNORECASE)


def _decode(raw: bytes) -> str:
    # Never try UTF-16 blindly: a single non-UTF-8 byte in a mostly ASCII backup
    # would otherwise decode the whole file as UTF-16 gibberish.
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except Exception:
            pass
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig")
        except Exception:
            pass
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def _read_uploaded_files(files: list[tuple[str, bytes]]) -> tuple[list[tuple[str, str]], list[str]]:
    """Expand ZIP backups and return (filename, text) entries plus warnings."""
    entries: list[tuple[str, str]] = []
    warnings: list[str] = []
    total = 0
    for name, raw in files:
        name = (name or "backup").strip()
        if name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        if info.file_size > MAX_FILE_BYTES:
                            warnings.append(f"{info.filename}: omitido (demasiado grande)")
                            continue
                        total += info.file_size
                        if total > MAX_TOTAL_BYTES:
                            warnings.append("Backup demasiado grande: se han omitido archivos restantes.")
                            break
                        try:
                            data = zf.read(info)
                        except Exception as exc:
                            warnings.append(f"{info.filename}: no se pudo leer ({exc})")
                            continue
                        entries.append((info.filename, _decode(data)))
            except zipfile.BadZipFile:
                warnings.append(f"{name}: ZIP no válido")
            continue
        if len(raw) > MAX_FILE_BYTES:
            warnings.append(f"{name}: omitido (demasiado grande)")
            continue
        entries.append((name, _decode(raw)))
    if len(entries) > MAX_FILES:
        warnings.append(f"Se han limitado los archivos analizados a {MAX_FILES}.")
        entries = entries[:MAX_FILES]
    return entries, warnings


def detect_brand(entries: list[tuple[str, str]]) -> str:
    scores = {k: 0 for k in BRAND_TEMPLATES if k != "generic"}
    for name, text in entries:
        low = name.lower()
        t = text or ""
        tl = t.lower()
        if low.endswith("eio.cfg") or ("-name " in tl and "-type " in tl and '"di"' in tl):
            scores["abb"] += 6
        if low.endswith((".mod", ".sys")) and ("module " in tl or "endmodule" in tl):
            scores["abb"] += 2
        if "$in[" in tl or "$out[" in tl or "$motor_on" in tl or "$prog_info" in tl:
            scores["kuka"] += 4
        if re.search(r"\bsignal\s+[a-z_]\w*\s+\$(in|out|anin|anout)\s*\[", t, re.IGNORECASE):
            scores["kuka"] += 5
        if low.endswith((".ls", ".kl", ".vr")) and re.search(r"\b(di|do|ri|ro|ui|uo|gi|go)\s*\[\s*\d+\s*\]", t, re.IGNORECASE):
            scores["fanuc"] += 5
        if low.endswith((".as", ".pg")):
            scores["kawasaki"] += 4
        if low.endswith((".as", ".pg")) and re.search(r"\bsignal\s+[a-z_]\w*", t, re.IGNORECASE):
            scores["kawasaki"] += 2
    best = max(scores.items(), key=lambda kv: kv[1])
    return best[0] if best[1] > 0 else "generic"


def kawasaki_io_type(name: str, io_type: str) -> str:
    """Kawasaki _b0 group signals are GI/GO; other i_/o_ aliases stay DI/DO."""
    low = (name or "").strip().lower()
    if low.endswith("_b0"):
        if low.startswith("i_"):
            return "GI"
        if low.startswith("o_"):
            return "GO"
    if not io_type:
        if low.startswith("i_"):
            return "DI"
        if low.startswith("o_"):
            return "DO"
    return io_type


def normalize_kawasaki_variables(variables: list[dict[str, Any]]) -> bool:
    """Fix already imported Kawasaki variables (direction + group data type)."""
    changed = False
    for variable in variables:
        if not isinstance(variable, dict):
            continue
        current = str(variable.get("io_direction") or "").upper()
        target = kawasaki_io_type(str(variable.get("name") or ""), current)
        if not target:
            continue
        if current != target:
            variable["io_direction"] = target
            changed = True
        if target in ("GI", "GO") and str(variable.get("data_type") or "").upper() != "INT":
            variable["data_type"] = "INT"
            changed = True
    return changed


def _add_signal(
    store: dict[tuple[str, str, str], dict[str, Any]],
    name: str,
    io_type: str,
    address: str,
    index: int | None,
    source: str,
    brand: str,
    description: str = "",
) -> None:
    clean_name = (name or "").strip()
    clean_io = (io_type or "").strip().upper()
    if not clean_name:
        return
    if not clean_io:
        clean_io = "IO"
    clean_addr = (address or clean_name).strip()
    key = (clean_name.lower(), clean_io, clean_addr.lower())
    if key in store:
        return
    store[key] = {
        "name": clean_name,
        "io_type": clean_io,
        "address": clean_addr,
        "index": index,
        "source_file": source,
        "description": (description or "").strip()[:300],
        "inferred_role": suggest_role(clean_name, clean_io, brand),
    }


def _parse_abb(
    entries: list[tuple[str, str]], store: dict[tuple[str, str, str], dict[str, Any]], brand: str
) -> None:
    for filename, text in entries:
        for line in text.splitlines():
            low = line.lower()
            if "-name" in low or "-type" in low or "-signaltype" in low:
                nm = _ABB_NAME_RE.search(line)
                tp = _ABB_TYPE_RE.search(line)
                if nm and tp:
                    io = tp.group(1).upper()
                    if io in IO_KINDS or io in ("BOOL", "INT", "REAL", "WORD"):
                        io = "DI" if io in ("BOOL",) else ("AI" if io in ("INT", "WORD", "REAL") else io)
                    _add_signal(store, nm.group(1), io, nm.group(1), None, filename, brand)
                    continue
            for m in _ABB_SIGNAL_RE.finditer(line):
                name = m.group(1)
                prefix = name.lower()[:3]
                io = "DI" if prefix.startswith(("di_", "din")) else "DO" if prefix.startswith(("do_", "dout")) else ""
                _add_signal(store, name, io, name, None, filename, brand)


def _parse_kuka(
    entries: list[tuple[str, str]], store: dict[tuple[str, str, str], dict[str, Any]], brand: str
) -> None:
    io_map = {"IN": "DI", "OUT": "DO", "ANIN": "AI", "ANOUT": "AO"}
    for filename, text in entries:
        declared: set[tuple[str, str]] = set()
        for m in _KUKA_DECL_RE.finditer(text):
            name, kind, idx = m.group(1), m.group(2).upper(), int(m.group(3))
            addr = f"${kind}[{idx}]"
            declared.add((name.lower(), addr.lower()))
            _add_signal(store, name, io_map.get(kind, "IO"), addr, idx, filename, brand)
        for m in _KUKA_REF_RE.finditer(text):
            kind, idx = m.group(1).upper(), int(m.group(2))
            addr = f"${kind}[{idx}]"
            if any(a == addr.lower() for (_n, a) in declared):
                continue
            _add_signal(store, addr, io_map.get(kind, "IO"), addr, idx, filename, brand)


def _parse_fanuc(
    entries: list[tuple[str, str]], store: dict[tuple[str, str, str], dict[str, Any]], brand: str
) -> None:
    for filename, text in entries:
        for m in _FANUC_REF_RE.finditer(text):
            kind, idx = m.group(1).upper(), int(m.group(2))
            addr = f"{kind}[{idx}]"
            _add_signal(store, addr, kind, addr, idx, filename, brand)


def _parse_kawasaki(
    entries: list[tuple[str, str]], store: dict[tuple[str, str, str], dict[str, Any]], brand: str
) -> None:
    """Kawasaki AS backup.

    The usual house style declares every I/O alias inside ``.PROGRAM varini``:
        i_motor_on = 1065    ; Dedicadas. MOTOR ON   (input to robot)
        o_motor_on = 65      ; DEDICADAS. ESTADO MOTOR (output from robot)
    Other backups use ``SIGNAL name,index`` or raw references; those are kept as fallback.
    """
    for filename, text in entries:
        lines = text.splitlines()
        in_varini = False
        varini_found = False
        added_from_varini = False
        for line in lines:
            program_match = _KAWASAKI_PROGRAM_RE.match(line)
            if program_match:
                in_varini = program_match.group(1).strip().lower() == "varini"
                varini_found = varini_found or in_varini
                continue
            if not in_varini:
                continue
            assign = _KAWASAKI_ASSIGN_RE.match(line)
            if not assign:
                continue
            name = assign.group(1).strip()
            try:
                number = int(assign.group(2))
            except ValueError:
                continue
            comment = (assign.group(3) or "").strip()
            low = name.lower()
            if low.startswith("i_"):
                io = "DI"
                address = f"$IN[{number}]"
            elif low.startswith("o_"):
                io = "DO"
                address = f"$OUT[{number}]"
            else:
                # Other variables (recipe limits, always_0/1, etc.) are not E/S.
                continue
            io = kawasaki_io_type(name, io)
            _add_signal(store, name, io, address, number, filename, brand, description=comment)
            added_from_varini = True

        if added_from_varini:
            continue

        # Fallback for other Kawasaki backup styles.
        before = len(store)
        for m in _KAWASAKI_SIGNAL_RE.finditer(text):
            name = m.group(1)
            idx = int(m.group(2)) if m.group(2) else None
            low = name.lower()
            if low.startswith(("do", "out", "o_")):
                io = "DO"
            elif low.startswith(("in", "di", "i_")):
                io = "DI"
            else:
                io = "IO"
            io = kawasaki_io_type(name, io)
            _add_signal(store, name, io, name, idx, filename, brand)
        for m in _KAWASAKI_SIG_NAME_RE.finditer(text):
            sig_name = m.group(1)
            low = sig_name.lower()
            io = "DO" if low.startswith("o_") else "DI"
            io = kawasaki_io_type(sig_name, io)
            _add_signal(store, sig_name, io, sig_name, None, filename, brand)
        for m in _KAWASAKI_SIG_READ_RE.finditer(text):
            idx = int(m.group(1))
            _add_signal(store, f"IN[{idx}]", "DI", f"$IN[{idx}]", idx, filename, brand)
        for m in _KAWASAKI_SIGNAL_NUM_RE.finditer(text):
            idx = int(m.group(1))
            _add_signal(store, f"OUT[{abs(idx)}]", "DO", f"$OUT[{abs(idx)}]", abs(idx), filename, brand)
        if len(store) == before and varini_found:
            continue


def _extract_kawasaki_programs(entries: list[tuple[str, str]]) -> list[str]:
    programs: list[str] = []
    for _filename, text in entries:
        for line in text.splitlines():
            m = _KAWASAKI_PROGRAM_RE.match(line)
            if not m:
                continue
            name = m.group(1).strip()
            if name and name not in programs:
                programs.append(name)
    return programs


def _parse_generic(
    entries: list[tuple[str, str]], store: dict[tuple[str, str, str], dict[str, Any]], brand: str
) -> None:
    _parse_abb(entries, store, brand)
    _parse_kuka(entries, store, brand)
    _parse_fanuc(entries, store, brand)
    _parse_kawasaki(entries, store, brand)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _core(text: str) -> str:
    # Kawasaki varini aliases use i_ / o_ prefixes (i_motor_on, o_error); drop them
    # before comparing with PLC tags/descriptions.
    raw = re.sub(r"^[io]_", "", (text or "").strip(), flags=re.IGNORECASE)
    n = _norm(raw)
    n = re.sub(r"^(di|do|ai|ao|gi|go|ri|ro|ui|uo|in|out)\d*", "", n)
    return n


def _match_signal(
    signal: dict[str, Any], plc_signals: list[Any]
) -> tuple[Any | None, int, str]:
    name = signal.get("name") or ""
    n_name = _norm(name)
    c_name = _core(name)
    best = None
    best_score = 0
    for sig in plc_signals:
        n_tag = _norm(sig.tag)
        n_ref = _norm(sig.plc_ref)
        c_tag = _core(sig.tag)
        n_desc = _norm(getattr(sig, "description", "") or "")
        score = 0
        if n_name and (n_name == n_tag or n_name == n_ref):
            score = 100
        elif c_name and c_tag and c_name == c_tag:
            score = 88
        elif c_name and c_tag and len(c_name) >= 4 and len(c_tag) >= 4 and (c_name in c_tag or c_tag in c_name):
            score = 72
        elif c_name and len(c_name) >= 4 and n_desc and c_name in n_desc:
            score = 68
        elif n_name and len(n_name) >= 4 and n_desc and n_name in n_desc:
            score = 66
        # Numeric I/O references (DO[2], $IN[4], ...) can be paired by index/type.
        if score == 0 and signal.get("index") is not None:
            sig_io = (getattr(sig, "io_type", "") or "").upper()
            sig_kind = (signal.get("io_type") or "").upper()
            if sig_io == sig_kind and sig_io in ("DI", "DO", "AI", "AO"):
                ref_match = re.search(r"\[\s*(\d+)\s*\]", sig.plc_ref or "")
                if ref_match and int(ref_match.group(1)) == int(signal["index"]):
                    score = 78
        if score > best_score:
            best_score = score
            best = sig
    if best is None or best_score == 0:
        return None, 0, "UNMATCHED"
    if best_score >= 85:
        return best, best_score, "MATCHED"
    if best_score >= 60:
        return best, best_score, "PARTIAL"
    return None, best_score, "UNMATCHED"


def parse_robot_backup(
    files: list[tuple[str, bytes]],
    plc_signals: list[Any],
    brand_hint: str = "",
) -> dict[str, Any]:
    """Parse robot backup files and match their I/O against project PLC signals."""
    entries, warnings = _read_uploaded_files(files)
    brand = (brand_hint or "").strip().lower()
    if brand in ("", "auto", "detect"):
        brand = detect_brand(entries)
    brand = brand if brand in BRAND_TEMPLATES else "generic"

    store: dict[tuple[str, str, str], dict[str, Any]] = {}
    if brand == "abb":
        _parse_abb(entries, store, brand)
    elif brand == "kuka":
        _parse_kuka(entries, store, brand)
    elif brand == "fanuc":
        _parse_fanuc(entries, store, brand)
    elif brand == "kawasaki":
        _parse_kawasaki(entries, store, brand)
    else:
        _parse_generic(entries, store, brand)
    programs = _extract_kawasaki_programs(entries) if brand == "kawasaki" else []
    if not store:
        # Fall back to all patterns: backups often mix vendor formats.
        _parse_generic(entries, store, brand)

    signals = list(store.values())
    for s in signals:
        best, score, status = _match_signal(s, plc_signals)
        s["match_score"] = score
        s["match_status"] = status
        s["matched_signal_id"] = getattr(best, "id", None) if best is not None else None
        s["matched_tag"] = getattr(best, "tag", "") if best is not None else ""
        s["matched_plc_ref"] = getattr(best, "plc_ref", "") if best is not None else ""
        s["matched_plc_io_type"] = getattr(best, "io_type", "") if best is not None else ""

    # Detect duplicate names / addresses within the robot list.
    dup_names = len(signals) - len({_norm(s["name"]) for s in signals if s["name"]})
    dup_addrs = len(signals) - len({_norm(s["address"]) for s in signals if s["address"]})
    matched = sum(1 for s in signals if s["match_status"] == "MATCHED")
    partial = sum(1 for s in signals if s["match_status"] == "PARTIAL")
    unmatched = len(signals) - matched - partial

    if not entries:
        warnings.append("No se encontraron archivos de texto en el backup.")
    if not signals:
        warnings.append("No se detectaron señales de E/S en los archivos subidos.")

    return {
        "brand": brand,
        "brand_label": BRAND_TEMPLATES.get(brand, BRAND_TEMPLATES["generic"])["label"],
        "files": [name for name, _ in entries],
        "file_count": len(entries),
        "programs": programs,
        "signals": signals,
        "summary": {
            "robot_signals": len(signals),
            "matched": matched,
            "partial": partial,
            "unmatched": unmatched,
            "duplicate_names": dup_names,
            "duplicate_addresses": dup_addrs,
            "plc_signals": len(plc_signals),
        },
        "warnings": warnings,
    }
