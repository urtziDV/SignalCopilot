"""Automatic pneumatic actuator & solenoid valve (EV) detection from PLC signals.

Groups single- and double-acting valve DO coils (e.g., 43QC1, 51QC2, 55QB1, 402X1/402X2,
DO_Cyl01_Extend) and pairs them with their corresponding end-of-stroke DI detectors
(e.g., 43BM5/43BM6, 51BM7/51BM8, 56BM1/56BM3, 402BM2, DI_Cyl01_Retracted/Extended).
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Actuator, Signal
from app.services.plc_refs import format_element_plc_ref

VALVE_CODE_RE = re.compile(r"(?<![A-Z0-9])(\d+)(QC|QB|QM|YV|EV)(\d+)(?![A-Z0-9])", re.IGNORECASE)
LEADING_NUM_RE = re.compile(r"(?:^(?:OUT|IN)\d+[_-])?(\d{2,4})[A-Z]", re.IGNORECASE)
TRA_CYL_RE = re.compile(r"\b(TRA\d+|CYL\d+|CIL\d+)\b", re.IGNORECASE)

DOOR_OR_CONTACTOR_RE = re.compile(r"\b(PTA|PUERTA|CORREDERA|DESHABILITAR|PERMISO)\b", re.IGNORECASE)
CONTACTOR_CODE_RE = re.compile(r"(?<![A-Z0-9])\d+KM?\d+(?![A-Z0-9])", re.IGNORECASE)

PNEUMATIC_DO_KEYWORDS = (
    "CIL",
    "CILINDRO",
    "ELECTROV",
    "VALV",
    "VÁLV",
    "TOPE",
    "DESVIADOR",
    "REFERENCIADOR",
    "VENTOSA",
    "PALA",
    "PINZA",
    "EMPUJADOR",
    "STOPPER",
    "CYL",
    "SOLENOID",
)

DETECTOR_DI_KEYWORDS = (
    "DET",
    "FINAL DE CARRERA",
    "RETRA",
    "AVANZ",
    "EXTEND",
    "ARRIBA",
    "ABAJO",
    "FUERA",
    "DENTRO",
    "ATRAS",
    "ATRÁS",
    "ADELANTE",
    "CYL",
    "CIL",
    "TOPE",
    "DESVIADOR",
    "DESIADOR",
    "REFERENCIADOR",
)

STRIP_TOKENS = {
    "EV",
    "DET",
    "CIL",
    "CILINDRO",
    "CYL",
    "ELECTROVALVULA",
    "VALV",
    "VALVULA",
    "ADELANTE",
    "ATRAS",
    "AVANCE",
    "AVANZAR",
    "RETROCESO",
    "RETROCEDER",
    "RETRAIDO",
    "RETRACTED",
    "AVANZADO",
    "EXTEND",
    "EXTENDED",
    "RETRACT",
    "SUBIR",
    "BAJAR",
    "ARRIBA",
    "ABAJO",
    "ABRIR",
    "CERRAR",
    "FUERA",
    "DENTRO",
    "OPEN",
    "CLOSE",
    "EN",
    "DE",
    "LA",
    "EL",
    "UN",
    "VACIO",
    "CARGA",
    "FINAL",
    "CARRERA",
    "POSICION",
    "MAGNETICO",
    "INDUCTIVO",
    "DO",
    "DI",
    "BM",
    "QC",
    "QB",
}

VERTICAL_WORDS = ("SUBIR", "BAJAR", "ARRIBA", "ABAJO", "ELEVA")
HORIZONTAL_WORDS = ("AVANC", "AVANZ", "ADELANT", "RETRO", "ATRAS", "FUERA", "DENTRO", "DESVIAD", "DESIAD", "REFERENC")


def _normalize_text(text: str) -> str:
    up = (text or "").upper()
    for src, dst in (("Á", "A"), ("É", "E"), ("Í", "I"), ("Ó", "O"), ("Ú", "U"), ("Ñ", "N")):
        up = up.replace(src, dst)
    return up


def _extract_valve_code(sig: Signal) -> str:
    for field in (sig.wire_number, sig.tag):
        m = VALVE_CODE_RE.search(field or "")
        if m:
            return f"{m.group(1)}{m.group(2).upper()}{m.group(3)}"
    return ""


def _extract_sheet_number(sig: Signal) -> int | None:
    for field in (sig.wire_number, sig.tag):
        s = (field or "").strip()
        if not s:
            continue
        m = LEADING_NUM_RE.search(s)
        if m:
            return int(m.group(1))
    return None


def _extract_unit_ids(text: str) -> set[str]:
    return {m.group(1).upper() for m in TRA_CYL_RE.finditer(text or "")}


def _tokenize_stem(text: str) -> list[str]:
    norm = _normalize_text(text)
    norm = norm.replace("(+)", " ").replace("(-)", " ")
    tokens = re.findall(r"[A-Z0-9]+", norm)
    out: list[str] = []
    for t in tokens:
        if t in STRIP_TOKENS:
            continue
        if len(t) < 3:
            continue
        if t.isdigit():
            continue
        out.append(t)
    return out


def _detect_axis(text: str) -> str:
    norm = _normalize_text(text)
    is_v = any(w in norm for w in VERTICAL_WORDS)
    is_h = any(w in norm for w in HORIZONTAL_WORDS)
    if is_v and not is_h:
        return "V"
    if is_h and not is_v:
        return "H"
    return ""


def _clean_description(desc: str) -> str:
    s = (desc or "").strip()
    s = re.sub(r"\(\s*[+-]\s*\)", "", s)
    s = re.sub(
        r"\b(SUBIR|BAJAR|AVANCE|AVANZAR|RETROCESO|RETROCEDER|ADELANTE|ATRAS|ATRÁS|FUERA|DENTRO|EN VACIO|EN CARGA)\b",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"^[\s\-_.:]+|[\s\-_.:]+$", "", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()


def _signal_polarity(sig: Signal) -> str | None:
    """Return 'extend', 'retract', or None for a DO or DI signal."""
    norm = _normalize_text(f"{sig.tag} {sig.description}")
    if "(+)" in norm:
        return "extend"
    if "(-)" in norm:
        return "retract"
    if any(k in norm for k in ("EXTEND", "EXTENDED", "AVANC", "AVANZ", "ADELANT", "FUERA", "OPEN", "ABRIR", "CARGA")):
        return "extend"
    if any(k in norm for k in ("RETRACT", "RETRACTED", "RETRA", "RETRO", "ATRAS", "DENTRO", "CLOSE", "CERRAR", "VACIO")):
        return "retract"
    return None


def _is_candidate_do(sig: Signal, ev_hint_keys: set[str]) -> tuple[bool, str]:
    if sig.io_type != "DO":
        return False, ""
    valve_code = _extract_valve_code(sig)
    if valve_code:
        return True, valve_code

    tag_up = (sig.tag or "").upper()
    wire_up = (sig.wire_number or "").upper()
    if wire_up and wire_up in ev_hint_keys:
        return True, wire_up
    for hk in ev_hint_keys:
        if hk and len(hk) >= 4 and hk in tag_up:
            return True, hk

    desc_norm = _normalize_text(f"{sig.tag} {sig.description}")
    # Exclude safety doors and motor contactors unless explicitly tagged as QC/QB/YV/EV or in ev_hints
    if DOOR_OR_CONTACTOR_RE.search(desc_norm):
        return False, ""
    if CONTACTOR_CODE_RE.search(wire_up or tag_up) and not any(k in desc_norm for k in ("CIL", "VALV", "ELECTROV", "TOPE")):
        return False, ""

    if "(+)" in desc_norm or "(-)" in desc_norm:
        return True, ""
    if any(k in desc_norm for k in PNEUMATIC_DO_KEYWORDS):
        return True, ""
    return False, ""


def _is_candidate_di(sig: Signal) -> bool:
    if sig.io_type != "DI":
        return False
    code_up = f"{sig.tag} {sig.wire_number}".upper()
    if "BM" in code_up:
        return True
    desc_norm = _normalize_text(f"{sig.tag} {sig.description}")
    if "(+)" in desc_norm or "(-)" in desc_norm:
        return True
    return any(k in desc_norm for k in DETECTOR_DI_KEYWORDS)


def _token_overlap_score(do_tokens: set[str], di_tokens: set[str]) -> int:
    score = 0
    matched_di: set[str] = set()
    for dt in do_tokens:
        if dt in di_tokens:
            score += 25
            matched_di.add(dt)
            continue
        if len(dt) >= 5:
            best_tok = None
            best_ratio = 0.0
            for it in di_tokens:
                if it in matched_di or len(it) < 5:
                    continue
                ratio = SequenceMatcher(None, dt, it).ratio()
                if ratio >= 0.78 and ratio > best_ratio:
                    best_ratio = ratio
                    best_tok = it
            if best_tok is not None:
                score += 15
                matched_di.add(best_tok)
    return score


def _build_ev_hint_map(
    ev_hints: list[dict[str, str]] | None,
) -> tuple[set[str], dict[str, str], dict[str, str], dict[str, str]]:
    keys: set[str] = set()
    desc_map: dict[str, str] = {}
    ref_map: dict[str, str] = {}
    prefix_ref_map: dict[str, str] = {}
    for item in ev_hints or []:
        name = (item.get("name") or item.get("tag") or "").strip().upper()
        desc = (item.get("description") or "").strip()
        plc_ref = (item.get("plc_ref") or "").strip() or format_element_plc_ref("EV", item.get("num"), item.get("tag") or "")
        if not name:
            continue
        keys.add(name)
        if desc:
            desc_map[name] = desc
        if plc_ref:
            ref_map[name] = plc_ref
            m = re.match(r"^(\d+)", name)
            if m and m.group(1) not in prefix_ref_map:
                prefix_ref_map[m.group(1)] = plc_ref
    return keys, desc_map, ref_map, prefix_ref_map


def detect_actuators_from_signals(
    signals: list[Signal],
    ev_hints: list[dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Detect single- and double-acting actuators/EVs and pair their DI detectors."""
    hint_keys, hint_descs, hint_refs, prefix_refs = _build_ev_hint_map(ev_hints)

    # 1. Group candidate DOs
    groups: dict[str, list[tuple[Signal, str]]] = {}
    for sig in signals:
        ok, valve_code = _is_candidate_do(sig, hint_keys)
        if not ok:
            continue
        if valve_code:
            gkey = f"VC:{valve_code}"
        else:
            sheet = _extract_sheet_number(sig)
            stem_tokens = _tokenize_stem(sig.description or sig.tag)
            stem = "_".join(sorted(set(stem_tokens))) if stem_tokens else sig.tag.upper()
            gkey = f"ST:{sheet if sheet is not None else 'X'}:{stem}"
        groups.setdefault(gkey, []).append((sig, valve_code))

    # 2. Build actuator stubs from DO groups
    actuators: list[dict[str, Any]] = []
    for gkey, members in groups.items():
        # Sort stably by address then id
        members.sort(key=lambda pair: (pair[0].address or "", pair[0].id))
        do_list = [m[0] for m in members]
        valve_code = next((m[1] for m in members if m[1]), "")

        do_ext: Signal | None = None
        do_ret: Signal | None = None
        if len(do_list) == 1:
            do_ext = do_list[0]
            act_type = "cylinder_single"
        else:
            # Pick best extend / retract pair (if >2, take first two by polarity)
            for s in do_list:
                pol = _signal_polarity(s)
                if pol == "extend" and do_ext is None:
                    do_ext = s
                elif pol == "retract" and do_ret is None:
                    do_ret = s
            for s in do_list:
                if do_ext is None and s is not do_ret:
                    do_ext = s
                elif do_ret is None and s is not do_ext:
                    do_ret = s
            act_type = "cylinder_double" if (do_ext is not None and do_ret is not None) else "cylinder_single"

        if do_ext is None:
            continue

        label_code = valve_code or (do_ext.wire_number or do_ext.tag).strip()
        raw_desc = " ".join(filter(None, [do_ext.description, do_ret.description if do_ret else ""]))
        clean_desc = _clean_description(do_ext.description or (do_ret.description if do_ret else ""))
        hint_desc = hint_descs.get(valve_code.upper(), "") if valve_code else ""
        plc_ref = hint_refs.get(valve_code.upper(), "") if valve_code else ""
        if not plc_ref and label_code:
            m_pref = re.match(r"^(\d+)", label_code.upper())
            if m_pref:
                plc_ref = prefix_refs.get(m_pref.group(1), "")
        display_desc = clean_desc or hint_desc
        if display_desc and label_code and label_code.upper() not in display_desc.upper():
            name = f"{label_code} — {display_desc}"[:200]
        else:
            name = (display_desc or label_code)[:200]

        sheet_num = _extract_sheet_number(do_ext)
        module = (do_ext.module or "").strip().upper()
        stem_tokens = set(_tokenize_stem(f"{raw_desc} {do_ext.tag}"))
        unit_ids = _extract_unit_ids(raw_desc)
        axis = _detect_axis(raw_desc)

        actuators.append(
            {
                "name": name,
                "plc_ref": plc_ref,
                "actuator_type": act_type,
                "do_extend_id": do_ext.id,
                "do_retract_id": do_ret.id if do_ret is not None else None,
                "di_retracted_id": None,
                "di_extended_id": None,
                "timeout_sec": 5.0,
                "_meta": {
                    "sheet": sheet_num,
                    "module": module,
                    "tokens": stem_tokens,
                    "unit_ids": unit_ids,
                    "axis": axis,
                    "do_ext_tag": do_ext.tag,
                    "do_ext_desc": do_ext.description,
                },
            }
        )

    # 3. Score candidate DIs against actuators and assign greedily 1-to-1
    candidate_dis = [s for s in signals if _is_candidate_di(s)]
    scored_pairs: list[tuple[int, int, str, int]] = []  # (score, act_idx, polarity, di_id)

    for act_idx, act in enumerate(actuators):
        meta = act["_meta"]
        for di in candidate_dis:
            di_sheet = _extract_sheet_number(di)
            score = 0
            if meta["sheet"] is not None and di_sheet is not None:
                if meta["sheet"] == di_sheet:
                    score += 60
                elif abs(meta["sheet"] - di_sheet) == 1:
                    score += 20
                else:
                    # Different distant electrical sheets don't share sensors unless unit_ids match
                    pass
            di_mod = (di.module or "").strip().upper()
            if meta["module"] and di_mod and meta["module"] == di_mod:
                score += 15

            di_tokens = set(_tokenize_stem(f"{di.description} {di.tag}"))
            score += _token_overlap_score(meta["tokens"], di_tokens)

            di_units = _extract_unit_ids(f"{di.description} {di.tag}")
            if meta["unit_ids"] and di_units and (meta["unit_ids"] & di_units):
                score += 35

            di_axis = _detect_axis(f"{di.description} {di.tag}")
            if meta["axis"] and di_axis and meta["axis"] == di_axis:
                score += 15

            # Only allow ambiguous-polarity detectors to auto-pair on exact sheet or shared unit ID
            if score >= 40:
                pol = _signal_polarity(di) or "unknown"
                same_sheet = meta["sheet"] is not None and di_sheet is not None and meta["sheet"] == di_sheet
                same_unit = bool(meta["unit_ids"] and di_units and (meta["unit_ids"] & di_units))
                if pol == "unknown" and not (same_sheet or same_unit):
                    continue
                scored_pairs.append((score, act_idx, pol, di.id))

    scored_pairs.sort(key=lambda x: (-x[0], x[1], x[3]))
    used_dis: set[int] = set()
    for score, act_idx, pol, di_id in scored_pairs:
        if di_id in used_dis:
            continue
        act = actuators[act_idx]
        if pol == "extend" and act["di_extended_id"] is None:
            act["di_extended_id"] = di_id
            used_dis.add(di_id)
        elif pol == "retract" and act["di_retracted_id"] is None:
            act["di_retracted_id"] = di_id
            used_dis.add(di_id)
        elif pol == "unknown":
            if act["di_retracted_id"] is None:
                act["di_retracted_id"] = di_id
                used_dis.add(di_id)
            elif act["di_extended_id"] is None:
                act["di_extended_id"] = di_id
                used_dis.add(di_id)

    # Strip internal metadata and sort cleanly by name
    cleaned: list[dict[str, Any]] = []
    for act in actuators:
        cleaned.append(
            {
                "name": act["name"],
                "plc_ref": act["plc_ref"],
                "actuator_type": act["actuator_type"],
                "do_extend_id": act["do_extend_id"],
                "do_retract_id": act["do_retract_id"],
                "di_retracted_id": act["di_retracted_id"],
                "di_extended_id": act["di_extended_id"],
                "timeout_sec": act["timeout_sec"],
            }
        )
    cleaned.sort(key=lambda a: a["name"])
    return cleaned


async def sync_actuators_from_project(
    db: AsyncSession,
    project_id: int,
    ev_hints: list[dict[str, str]] | None = None,
) -> tuple[int, list[Actuator]]:
    """Detect and insert missing Actuator rows for a project (idempotent)."""
    sig_res = await db.execute(
        select(Signal).where(Signal.project_id == project_id).order_by(Signal.io_type, Signal.address, Signal.id)
    )
    signals = list(sig_res.scalars().all())

    act_res = await db.execute(
        select(Actuator).where(Actuator.project_id == project_id).order_by(Actuator.id)
    )
    existing = list(act_res.scalars().all())
    by_do_ext = {a.do_extend_id: a for a in existing}
    used_do_ids: set[int] = set()
    for a in existing:
        used_do_ids.add(a.do_extend_id)
        if a.do_retract_id is not None:
            used_do_ids.add(a.do_retract_id)

    detected = detect_actuators_from_signals(signals, ev_hints=ev_hints)
    added = 0
    updated_refs = 0
    for item in detected:
        if item["do_extend_id"] in used_do_ids:
            ex = by_do_ext.get(item["do_extend_id"])
            if ex is not None and not ex.plc_ref and item.get("plc_ref"):
                ex.plc_ref = item["plc_ref"]
                updated_refs += 1
            continue
        if item["do_retract_id"] is not None and item["do_retract_id"] in used_do_ids:
            continue
        act = Actuator(project_id=project_id, **item)
        db.add(act)
        used_do_ids.add(item["do_extend_id"])
        if item["do_retract_id"] is not None:
            used_do_ids.add(item["do_retract_id"])
        added += 1

    if added > 0 or updated_refs > 0:
        await db.commit()
    refreshed = await db.execute(
        select(Actuator).where(Actuator.project_id == project_id).order_by(Actuator.id)
    )
    return added, list(refreshed.scalars().all())
