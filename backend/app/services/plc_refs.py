"""Helpers for PLC array references (PLC.IN[X], PLC.OUT[X], PLC.EV[X], PLC.MOT[X])."""

from __future__ import annotations

import re

_TAG_IN_RE = re.compile(r"^IN0*(\d+)(?:_|$)", re.IGNORECASE)
_TAG_OUT_RE = re.compile(r"^OUT0*(\d+)(?:_|$)", re.IGNORECASE)
_CURLY_TAG_RE = re.compile(r"\b(EV|MOT)\s*\{\s*(\d+)\s*\}", re.IGNORECASE)
_INDEX_CALL_RE = re.compile(r"INDEX\s*:=\s*(\d+)", re.IGNORECASE)
_PLC_OUT_RE = re.compile(r"PLC\.OUT\s*\[\s*(\d+)\s*\]", re.IGNORECASE)
_PLC_IN_RE = re.compile(r"PLC\.IN\s*\[\s*(\d+)\s*\]", re.IGNORECASE)


def infer_signal_plc_ref(tag: str, plc_ref: str = "") -> str:
    """Return explicit plc_ref if set, otherwise infer PLC.IN[X] / PLC.OUT[X] from RESUMEN-style tag."""
    explicit = (plc_ref or "").strip()
    if explicit:
        return explicit
    t = (tag or "").strip()
    m_in = _TAG_IN_RE.match(t)
    if m_in:
        return f"PLC.IN[{int(m_in.group(1))}]"
    m_out = _TAG_OUT_RE.match(t)
    if m_out:
        return f"PLC.OUT[{int(m_out.group(1))}]"
    return ""


def format_element_plc_ref(kind: str, num: str | int | None = None, raw_tag: str = "") -> str:
    """Format EV / MOT element reference as PLC.EV[X] or PLC.MOT[X]."""
    k = (kind or "").strip().upper()
    if k not in ("EV", "MOT"):
        return ""
    if num is not None and str(num).strip():
        try:
            n = int(float(str(num).strip()))
            if n > 0:
                return f"PLC.{k}[{n}]"
        except (ValueError, TypeError):
            pass
    m = _CURLY_TAG_RE.search(raw_tag or "")
    if m:
        return f"PLC.{m.group(1).upper()}[{int(m.group(2))}]"
    return ""


def extract_io_plc_ref(sheet_name: str, raw_num: str = "", mapping_text: str = "") -> str:
    """Extract PLC.IN[X] or PLC.OUT[X] from RESUMEN sheet row number or mapping expression."""
    prefix = "IN" if (sheet_name or "").upper() == "IN" else "OUT"
    if raw_num:
        try:
            n = int(float(str(raw_num).strip()))
            if n > 0:
                return f"PLC.{prefix}[{n}]"
        except (ValueError, TypeError):
            pass
    txt = mapping_text or ""
    if prefix == "IN":
        m = _PLC_IN_RE.search(txt) or _INDEX_CALL_RE.search(txt)
        if m:
            return f"PLC.IN[{int(m.group(1))}]"
    else:
        m = _PLC_OUT_RE.search(txt)
        if m:
            return f"PLC.OUT[{int(m.group(1))}]"
    return ""
