import asyncio
import json
import re
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Actuator, CheckEvent, DriveAsset, NetworkDevice, PLCConnection, Project, Signal
from app.drivers.base import PLCDriver, SignalReading
from app.drivers.mock_driver import MockPLCDriver
from app.services.polling_engine import PollingEngine
from app.services.plc_refs import infer_signal_plc_ref
from app.services.safety_watchdog import SafetyWatchdog


def run_nc_rest_check(signals: list[Signal], readings: dict[int, SignalReading]) -> dict[str, Any]:
    nc_signals = [s for s in signals if s.io_type == "DI" and s.normal_state.upper() == "NC"]
    items: list[dict[str, Any]] = []
    healthy_count = 0
    for s in nc_signals:
        r = readings.get(s.id)
        val = r.bool_value if r is not None else None
        healthy = bool(val is True)
        if healthy:
            healthy_count += 1
        items.append(
            {
                "signal_id": s.id,
                "tag": s.tag,
                "address": s.address,
                "description": s.description,
                "cabinet": s.cabinet,
                "wire_number": s.wire_number,
                "bus_type": s.bus_type,
                "bus_node_address": s.bus_node_address,
                "live_value": val,
                "healthy": healthy,
            }
        )
    total = len(nc_signals)
    fault_count = total - healthy_count
    return {
        "total_nc": total,
        "healthy_count": healthy_count,
        "fault_count": fault_count,
        "all_ok": fault_count == 0,
        "items": items,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def get_chattering_diagnostics(
    signals: list[Signal],
    polling: PollingEngine,
    window_sec: float = 5.0,
    min_toggles: int = 4,
) -> dict[str, Any]:
    by_id = {s.id: s for s in signals}
    raw_items = polling.get_chattering_report(window_sec=window_sec, min_toggles=min_toggles)
    enriched: list[dict[str, Any]] = []
    for item in raw_items:
        sig = by_id.get(item["signal_id"])
        enriched.append(
            {
                **item,
                "address": sig.address if sig else "",
                "cabinet": sig.cabinet if sig else "",
                "bus_type": sig.bus_type if sig else "HARDWIRED",
                "bus_node_address": sig.bus_node_address if sig else "",
                "description": sig.description if sig else "",
            }
        )
    return {
        "window_sec": window_sec,
        "min_toggles": min_toggles,
        "count": len(enriched),
        "items": enriched,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def get_fieldbus_diagnostics(
    signals: list[Signal],
    readings: dict[int, SignalReading],
    driver: PLCDriver | None,
) -> dict[str, Any]:
    is_mock = isinstance(driver, MockPLCDriver)

    # --- Group AS-Interface (ASi) slaves ---
    asi_groups: dict[tuple[str, str], dict[str, Any]] = {}
    for s in signals:
        if s.bus_type != "ASI":
            continue
        master = s.bus_master or "ASi-Master"
        node = s.bus_node_address or "?"
        key = (master, node)
        grp = asi_groups.setdefault(
            key,
            {
                "master": master,
                "node": node,
                "device_model": s.device_model,
                "status": driver.get_asi_slave_status(master, node) if is_mock else "OK",
                "signals": [],
            },
        )
        if not grp["device_model"] and s.device_model:
            grp["device_model"] = s.device_model
        r = readings.get(s.id)
        grp["signals"].append(
            {
                "signal_id": s.id,
                "tag": s.tag,
                "address": s.address,
                "io_type": s.io_type,
                "bus_port_bit": s.bus_port_bit,
                "bool_value": r.bool_value if r else None,
                "check_status": s.check_status,
            }
        )

    asi_slaves = sorted(asi_groups.values(), key=lambda x: (x["master"], x["node"]))
    asi_address_zero = driver._asi_address_zero if is_mock else False
    asi_faults = sum(1 for sl in asi_slaves if sl["status"] != "OK") + (1 if asi_address_zero else 0)

    # --- Group IO-Link ports ---
    iol_groups: dict[tuple[str, str], dict[str, Any]] = {}
    for s in signals:
        if s.bus_type != "IOLINK":
            continue
        master = s.bus_master or "IOL-Master"
        port = s.bus_node_address or "?"
        key = (master, port)
        st = (
            driver.get_iolink_port_status(master, port)
            if is_mock
            else {"status": "OPERATE", "event_code": "", "event_text": ""}
        )
        grp = iol_groups.setdefault(
            key,
            {
                "master": master,
                "port": port,
                "device_model": s.device_model,
                "mode": "IO-Link",
                "status": st["status"],
                "event_code": st["event_code"],
                "event_text": st["event_text"],
                "signals": [],
            },
        )
        if not grp["device_model"] and s.device_model:
            grp["device_model"] = s.device_model
        r = readings.get(s.id)
        grp["signals"].append(
            {
                "signal_id": s.id,
                "tag": s.tag,
                "address": s.address,
                "io_type": s.io_type,
                "bus_port_bit": s.bus_port_bit,
                "bool_value": r.bool_value if r else None,
                "eng_value": round(r.eng_value, 3) if r and r.eng_value is not None else None,
                "eng_unit": s.eng_unit,
                "ma_value": round(r.ma_value, 3) if r and r.ma_value is not None else None,
                "fault": r.fault if r else None,
                "check_status": s.check_status,
            }
        )

    iol_ports = sorted(iol_groups.values(), key=lambda x: (x["master"], x["port"]))
    iol_faults = sum(1 for p in iol_ports if p["status"] != "OPERATE")

    return {
        "asi": {
            "total_slaves": len(asi_slaves),
            "fault_count": asi_faults,
            "address_zero_detected": asi_address_zero,
            "slaves": asi_slaves,
        },
        "iolink": {
            "total_ports": len(iol_ports),
            "fault_count": iol_faults,
            "ports": iol_ports,
        },
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


async def run_cylinder_cycle(
    db: AsyncSession,
    project_id: int,
    actuator: Actuator,
    driver: PLCDriver,
    watchdog: SafetyWatchdog,
) -> Actuator:
    """Safely executes an extend+retract test cycle, measuring travel times and detecting inverted sensors."""
    extend_ms: float | None = None
    retract_ms: float | None = None
    result = "OK"
    message = ""
    timeout = max(0.5, min(float(actuator.timeout_sec), 60.0))
    lease_window_sec = 3.0
    lease_renew_sec = 1.5

    def _read_bool(readings: dict[int, SignalReading], sid: int | None) -> bool | None:
        if sid is None:
            return None
        r = readings.get(sid)
        return r.bool_value if r is not None else None

    try:
        r0 = await driver.read_all()
        ret0 = _read_bool(r0, actuator.di_retracted_id)
        ext0 = _read_bool(r0, actuator.di_extended_id)

        if ret0 is True and ext0 is True:
            result = "BOTH_SENSORS_ON"
            message = "Ambos finales de carrera (retraído y avanzado) están activos simultáneamente."
        else:
            initially_inverted = bool(
                actuator.di_retracted_id is not None
                and actuator.di_extended_id is not None
                and ret0 is False
                and ext0 is True
            )

            # Command extend (renew short lease safely so slow 10-60s cylinders stay energized)
            await watchdog.trigger_pulse(project_id, actuator.do_extend_id, duration_sec=lease_window_sec)
            t_start = time.monotonic()
            t_last_renew = t_start
            reached_ext = False
            saw_ret_appear = False

            while (time.monotonic() - t_start) <= timeout:
                await asyncio.sleep(0.04)
                now = time.monotonic()
                if (now - t_last_renew) >= lease_renew_sec:
                    await watchdog.trigger_pulse(project_id, actuator.do_extend_id, duration_sec=lease_window_sec)
                    t_last_renew = now
                r = await driver.read_all()
                ret_now = _read_bool(r, actuator.di_retracted_id)
                ext_now = _read_bool(r, actuator.di_extended_id)
                if actuator.di_extended_id is not None and ext_now is True and not initially_inverted:
                    extend_ms = round((time.monotonic() - t_start) * 1000.0, 1)
                    reached_ext = True
                    break
                if initially_inverted and ret_now is True:
                    saw_ret_appear = True
                    extend_ms = round((time.monotonic() - t_start) * 1000.0, 1)
                    break

            await watchdog.release_hold(project_id, actuator.do_extend_id)

            if saw_ret_appear:
                result = "SENSORS_INVERTED"
                message = (
                    "Sensores o tubos neumáticos invertidos: al activar avance se activó el final de carrera "
                    f"de RETRAÍDO ({extend_ms} ms)."
                )
            elif actuator.di_extended_id is not None and not reached_ext:
                result = "TIMEOUT_EXTEND"
                message = f"Timeout de avance ({timeout:.1f} s): no se activó el detector de posición avanzada."
            else:
                # Command retract
                t_ret = time.monotonic()
                t_ret_renew = t_ret
                if actuator.do_retract_id is not None:
                    await watchdog.trigger_pulse(project_id, actuator.do_retract_id, duration_sec=lease_window_sec)
                reached_ret = actuator.di_retracted_id is None
                while not reached_ret and (time.monotonic() - t_ret) <= timeout:
                    await asyncio.sleep(0.04)
                    now = time.monotonic()
                    if actuator.do_retract_id is not None and (now - t_ret_renew) >= lease_renew_sec:
                        await watchdog.trigger_pulse(project_id, actuator.do_retract_id, duration_sec=lease_window_sec)
                        t_ret_renew = now
                    r = await driver.read_all()
                    if _read_bool(r, actuator.di_retracted_id) is True:
                        retract_ms = round((time.monotonic() - t_ret) * 1000.0, 1)
                        reached_ret = True
                        break
                if actuator.do_retract_id is not None:
                    await watchdog.release_hold(project_id, actuator.do_retract_id)

                if not reached_ret:
                    result = "TIMEOUT_RETRACT"
                    message = f"Timeout de retroceso ({timeout:.1f} s): no volvió al sensor de posición retraída."
                else:
                    result = "OK"
                    message = f"Ciclo correcto — Avance: {extend_ms or 0:.0f} ms · Retroceso: {retract_ms or 0:.0f} ms."
    except Exception as exc:
        result = "ERROR"
        message = f"Error ejecutando ciclo: {exc}"
    finally:
        await watchdog.release_hold(project_id, actuator.do_extend_id)
        if actuator.do_retract_id is not None:
            await watchdog.release_hold(project_id, actuator.do_retract_id)

    actuator.last_extend_ms = extend_ms
    actuator.last_retract_ms = retract_ms
    actuator.last_result = result
    actuator.last_message = message
    actuator.last_tested_at = datetime.now(timezone.utc)

    db.add(
        CheckEvent(
            project_id=project_id,
            signal_id=actuator.do_extend_id,
            event_type="CHECK_OK" if result == "OK" else "CHECK_NOK",
            message=f"Actuador '{actuator.name}': {result} — {message}",
            details_json=json.dumps({"extend_ms": extend_ms, "retract_ms": retract_ms}),
        )
    )
    await db.commit()
    await db.refresh(actuator)
    return actuator


def evaluate_interlock_tree(
    tree_dict: dict[str, Any],
    signals_by_id: dict[int, Signal],
    readings: dict[int, SignalReading],
) -> dict[str, Any]:
    blocking: list[dict[str, Any]] = []

    def _eval(node: dict[str, Any]) -> dict[str, Any]:
        # Leaf node referencing a signal
        if "signal_id" in node and node["signal_id"] is not None:
            sid = int(node["signal_id"])
            expected = bool(node.get("expected_value", True))
            sig = signals_by_id.get(sid)
            r = readings.get(sid)
            actual = r.bool_value if r is not None else None
            passing = actual is expected
            out = {
                "id": node.get("id", f"sig-{sid}"),
                "label": node.get("label") or (sig.description if sig else f"Señal {sid}"),
                "signal_id": sid,
                "tag": sig.tag if sig else str(sid),
                "plc_ref": infer_signal_plc_ref(sig.tag, sig.plc_ref) if sig else "",
                "address": sig.address if sig else "",
                "bus_type": sig.bus_type if sig else "HARDWIRED",
                "bus_node_address": sig.bus_node_address if sig else "",
                "expected_value": expected,
                "actual_value": actual,
                "passing": passing,
            }
            if not passing:
                blocking.append(out)
            return out

        op = str(node.get("op", "AND")).upper()
        children_raw = node.get("children", [])
        children = [_eval(c) for c in children_raw]
        if not children:
            passing = True
        elif op == "OR":
            passing = any(c["passing"] for c in children)
        else:
            passing = all(c["passing"] for c in children)
        return {
            "id": node.get("id", "group"),
            "label": node.get("label", op),
            "op": op,
            "passing": passing,
            "children": children,
        }

    root = _eval(tree_dict)
    return {
        "root": root,
        "can_start": bool(root["passing"]),
        "blocking_count": len(blocking),
        "blocking_signals": blocking,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }


_ILK_SAFETY_RE = re.compile(
    r"SETA|EMERG|E-?STOP|PARO.*EMERG|\bEDM\b|RELE.*SEGUR|F-?DI",
    re.IGNORECASE,
)
_ILK_DOORS_RE = re.compile(
    r"PUERTA|\bPTA\b|ACCESO|VALLA|BARRERA|CORTINA|DOOR|GUARD|LIGHT.?CURTAIN",
    re.IGNORECASE,
)
_ILK_PNEU_ELEC_RE = re.compile(
    r"AIRE|PRESOSTAT|PRESION|NEUM|PNEU|VACIO|TERMIC|DISYUNT|MAGNETO|GUARDAMOT|FUSIB|TENSION|OVERLOAD|BREAKER|\bAIR\b|PRESSURE",
    re.IGNORECASE,
)
_ILK_READY_RE = re.compile(
    r"READY|LISTO|\bOK\b|SANO|MARCHA|FALLO|FAULT|ALARM|AVERIA",
    re.IGNORECASE,
)
_ILK_FAULT_NEG_RE = re.compile(r"FALLO|FAULT|ALARM|AVERIA", re.IGNORECASE)


def build_auto_interlock_tree(signals: list[Signal], max_per_group: int = 25) -> tuple[dict[str, Any], int]:
    """Infer a practical 'Permisivos de arranque' interlock tree from project DI signals."""
    di_signals = [s for s in signals if s.io_type == "DI"]

    def _sort_key(s: Signal) -> tuple:
        ref = infer_signal_plc_ref(s.tag, s.plc_ref)
        m = re.search(r"\[(\d+)\]", ref or "")
        return (0, int(m.group(1)), _natural_key(s.address)) if m else (1, 0, _natural_key(s.address or s.tag))

    di_signals.sort(key=_sort_key)

    used_ids: set[int] = set()
    groups: list[tuple[str, str, list[dict[str, Any]]]] = [
        ("grp-safety", "Setas de Emergencia & EDM", []),
        ("grp-doors", "Puertas, Accesos & Barreras", []),
        ("grp-pneu-elec", "Neumática & Protecciones Eléctricas", []),
        ("grp-ready", "Permisivos & Estados OK", []),
    ]

    def _make_leaf(s: Signal, expected_val: bool) -> dict[str, Any]:
        return {
            "id": f"sig-{s.id}",
            "label": (s.description or s.tag).strip(),
            "signal_id": s.id,
            "expected_value": expected_val,
        }

    for s in di_signals:
        if s.id in used_ids:
            continue
        hay = f"{s.tag} {s.description} {s.module} {s.wire_number}"
        is_nc = (s.normal_state or "").upper() == "NC"

        if (_ILK_SAFETY_RE.search(hay) or (s.is_safety and is_nc)) and not _ILK_DOORS_RE.search(hay):
            if len(groups[0][2]) < max_per_group:
                groups[0][2].append(_make_leaf(s, True))
                used_ids.add(s.id)
        elif _ILK_DOORS_RE.search(hay):
            if len(groups[1][2]) < max_per_group:
                groups[1][2].append(_make_leaf(s, True))
                used_ids.add(s.id)
        elif _ILK_PNEU_ELEC_RE.search(hay):
            if len(groups[2][2]) < max_per_group:
                groups[2][2].append(_make_leaf(s, True))
                used_ids.add(s.id)
        elif _ILK_READY_RE.search(hay):
            if len(groups[3][2]) < max_per_group:
                exp = False if (_ILK_FAULT_NEG_RE.search(hay) and not is_nc) else True
                groups[3][2].append(_make_leaf(s, exp))
                used_ids.add(s.id)

    children = [
        {"id": gid, "label": label, "op": "AND", "children": items}
        for gid, label, items in groups
        if items
    ]

    # Fallback: include all NC digital inputs if no keyword matched
    if not children:
        nc_items = [
            _make_leaf(s, True)
            for s in di_signals
            if (s.normal_state or "").upper() == "NC"
        ][:max_per_group]
        if nc_items:
            children.append(
                {"id": "grp-nc", "label": "Entradas NC en reposo", "op": "AND", "children": nc_items}
            )

    total = sum(len(c["children"]) for c in children)
    root = {
        "id": "root-auto",
        "label": "Permisivos generales de arranque",
        "op": "AND",
        "children": children,
    }
    return root, total


_NATURAL_NUM_RE = re.compile(r"(\d+)")


def _natural_key(text: str) -> tuple:
    parts = _NATURAL_NUM_RE.split((text or "").upper())
    return tuple(int(p) if p.isdigit() else p for p in parts if p)


def _addr_byte_key(address: str) -> tuple[int, int, str]:
    m = re.search(r"(\d+)(?:\.(\d+))?", address or "")
    if m:
        return (int(m.group(1)), int(m.group(2) or 0), address or "")
    return (999999, 0, address or "")


def _address_range(signals: list[Signal]) -> str:
    addrs = sorted([s.address for s in signals if s.address], key=_addr_byte_key)
    if not addrs:
        return "-"
    if len(addrs) == 1:
        return addrs[0]
    return f"{addrs[0]} .. {addrs[-1]}"


def _infer_module_type(signals: list[Signal], bus_type: str = "HARDWIRED") -> str:
    io_types = {s.io_type for s in signals}
    if bus_type == "ASI":
        return "ASI_SLAVE"
    if bus_type == "IOLINK":
        return "IOLINK_PORT"
    if bus_type == "CONVEYLINX":
        return "CONVEYLINX"
    if io_types == {"DI"}:
        return "DI"
    if io_types == {"DO"}:
        return "DO"
    if io_types <= {"AI"}:
        return "AI"
    if io_types <= {"AO"}:
        return "AO"
    if io_types <= {"AI", "AO"}:
        return "AI/AO"
    return "DI/DO" if io_types <= {"DI", "DO"} else "MIXED"


def _match_net_device(
    net_devices: list[NetworkDevice],
    ip: str = "",
    tag: str = "",
    category: str | None = None,
) -> NetworkDevice | None:
    ip_clean = (ip or "").strip()
    tag_up = (tag or "").strip().upper()
    if ip_clean:
        for d in net_devices:
            if d.ip_address.strip() == ip_clean:
                return d
    if tag_up:
        for d in net_devices:
            if d.tag.strip().upper() == tag_up or (d.name and tag_up in d.name.upper()):
                return d
    if category:
        for d in net_devices:
            if d.category == category:
                return d
    return None


def _build_channel_list(signals: list[Signal], readings: dict[int, SignalReading]) -> tuple[list[dict[str, Any]], list[str], list[str], int, int, int]:
    channels: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    ok_count = 0
    nok_count = 0
    crossed_count = 0
    nc_tripped = 0
    analog_faults = 0

    for idx, s in enumerate(sorted(signals, key=lambda x: (_addr_byte_key(x.address), x.tag))):
        r = readings.get(s.id)
        bool_val = r.bool_value if r is not None else None
        eng_val = round(r.eng_value, 2) if r is not None and r.eng_value is not None else None
        ma_val = round(r.ma_value, 2) if r is not None and r.ma_value is not None else None
        fault = r.fault if r is not None else None
        nc_fault = bool(s.io_type == "DI" and s.normal_state.upper() == "NC" and bool_val is False)
        if nc_fault:
            nc_tripped += 1
        if fault:
            analog_faults += 1
        if s.check_status == "OK":
            ok_count += 1
        elif s.check_status == "NOK":
            nok_count += 1
        elif s.check_status == "CROSSED":
            crossed_count += 1

        channels.append(
            {
                "signal_id": s.id,
                "channel": s.channel or s.bus_port_bit or f"CH{idx}",
                "tag": s.tag,
                "address": s.address,
                "io_type": s.io_type,
                "normal_state": s.normal_state,
                "is_safety": bool(s.is_safety),
                "description": s.description,
                "wire_number": s.wire_number,
                "plc_ref": infer_signal_plc_ref(s.tag, s.plc_ref),
                "bool_value": bool_val,
                "ma_value": ma_val,
                "eng_value": eng_val,
                "eng_unit": s.eng_unit,
                "fault": fault,
                "nc_fault": nc_fault,
                "check_status": s.check_status,
            }
        )

    if analog_faults > 0:
        errors.append(f"{analog_faults} canal(es) analógico(s) con fallo (rotura/saturación)")
    if nok_count > 0:
        errors.append(f"{nok_count} señal(es) marcadas NOK en I/O Check")
    if crossed_count > 0:
        errors.append(f"{crossed_count} señal(es) con cruce de cables registrado")
    if nc_tripped > 0:
        warnings.append(f"{nc_tripped} entrada(s) NC abierta(s) / en disparo")

    return channels, errors, warnings, ok_count, nok_count, crossed_count


def _finalize_module(
    *,
    module_key: str,
    slot: int,
    label: str,
    subtitle: str,
    cabinet: str,
    module_type: str,
    is_safety: bool,
    bus_type: str,
    bus_node: str,
    address_range: str,
    ip_address: str,
    device_model: str,
    errors: list[str],
    warnings: list[str],
    simulated_fault: bool,
    ok_count: int,
    nok_count: int,
    crossed_count: int,
    channels: list[dict[str, Any]],
) -> dict[str, Any]:
    if errors:
        status = "ERROR"
    elif warnings:
        status = "WARNING"
    else:
        status = "OK"
    return {
        "module_key": module_key,
        "slot": slot,
        "label": label,
        "subtitle": subtitle,
        "cabinet": cabinet,
        "module_type": module_type,
        "is_safety": is_safety,
        "bus_type": bus_type,
        "bus_node": bus_node,
        "address_range": address_range,
        "ip_address": ip_address,
        "device_model": device_model,
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "simulated_fault": simulated_fault,
        "channel_count": len(channels),
        "ok_count": ok_count,
        "nok_count": nok_count,
        "crossed_count": crossed_count,
        "channels": channels,
    }


def get_hardware_config(
    project: Project,
    conn: PLCConnection | None,
    signals: list[Signal],
    drives: list[DriveAsset],
    net_devices: list[NetworkDevice],
    readings: dict[int, SignalReading],
    driver: PLCDriver | None,
    plc_connected: bool,
    plc_error: str | None,
) -> dict[str, Any]:
    is_mock = isinstance(driver, MockPLCDriver)
    vendor = (conn.vendor if conn else None) or (signals[0].plc_vendor if signals else "siemens")
    racks: list[dict[str, Any]] = []

    def _apply_mock_fault(module_key: str, errors: list[str]) -> bool:
        if not is_mock:
            return False
        mf = driver.get_hw_module_fault(module_key)
        if mf:
            errors.insert(0, mf)
            return True
        return False

    # --- RACK 0: PLC Principal / Bastidor Local ---
    main_modules: list[dict[str, Any]] = []
    cpu_key = "rack0|slot0|CPU"
    cpu_errors: list[str] = []
    cpu_warnings: list[str] = []
    cpu_ip = conn.host if conn else ""
    cpu_net = _match_net_device(net_devices, ip=cpu_ip, tag="PLC", category="plc")
    if plc_error:
        cpu_errors.append(f"Error PLC: {plc_error}")
    if cpu_net is not None:
        if cpu_net.last_status == "OFFLINE":
            cpu_errors.append(f"Sin conexión de red con PLC ({cpu_net.ip_address})")
        elif cpu_net.last_status == "DEGRADED":
            cpu_warnings.append(cpu_net.last_error or f"Conexión degradada con PLC ({cpu_net.ip_address})")
    if not is_mock and not plc_connected and not plc_error:
        cpu_warnings.append("PLC real desconectado")
    cpu_sim = _apply_mock_fault(cpu_key, cpu_errors)
    main_modules.append(
        _finalize_module(
            module_key=cpu_key,
            slot=0,
            label=(conn.name if conn and conn.name else "PLC Principal"),
            subtitle=f"{vendor.upper()} · {(conn.driver_type.upper() if conn else 'MOCK')}",
            cabinet="",
            module_type="CPU",
            is_safety=any(s.is_safety for s in signals),
            bus_type="HARDWIRED",
            bus_node="",
            address_range="-",
            ip_address=cpu_ip,
            device_model=(cpu_net.model if cpu_net and cpu_net.model else (conn.name if conn else "")),
            errors=cpu_errors,
            warnings=cpu_warnings,
            simulated_fault=cpu_sim,
            ok_count=0,
            nok_count=0,
            crossed_count=0,
            channels=[],
        )
    )

    hw_groups: dict[tuple[str, str], list[Signal]] = {}
    for s in signals:
        if s.bus_type == "HARDWIRED":
            cab = s.cabinet or ""
            mod = s.module or "MOD_LOCAL"
            hw_groups.setdefault((cab, mod), []).append(s)

    sorted_hw = sorted(
        hw_groups.items(),
        key=lambda kv: (min((_addr_byte_key(x.address) for x in kv[1]), default=(999999, 0, "")), kv[0][0], kv[0][1]),
    )
    for slot_idx, ((cab, mod), sigs) in enumerate(sorted_hw, start=1):
        m_key = f"rack0|{cab}|{mod}"
        ch, errs, warns, ok_c, nok_c, cr_c = _build_channel_list(sigs, readings)
        net_m = _match_net_device(net_devices, tag=mod)
        if net_m is not None:
            if net_m.last_status == "OFFLINE":
                errs.insert(0, f"Módulo offline en red ({net_m.ip_address})")
            elif net_m.last_status == "DEGRADED":
                warns.append(net_m.last_error or f"Módulo degradado ({net_m.ip_address})")
        sim_f = _apply_mock_fault(m_key, errs)
        m_type = _infer_module_type(sigs, "HARDWIRED")
        main_modules.append(
            _finalize_module(
                module_key=m_key,
                slot=slot_idx,
                label=mod,
                subtitle=f"{cab + ' · ' if cab else ''}{len(sigs)} canales",
                cabinet=cab,
                module_type=m_type,
                is_safety=any(x.is_safety for x in sigs),
                bus_type="HARDWIRED",
                bus_node="",
                address_range=_address_range(sigs),
                ip_address=net_m.ip_address if net_m else "",
                device_model=sigs[0].device_model if sigs else "",
                errors=errs,
                warnings=warns,
                simulated_fault=sim_f,
                ok_count=ok_c,
                nok_count=nok_c,
                crossed_count=cr_c,
                channels=ch,
            )
        )

    racks.append(
        {
            "id": "rack-main",
            "name": "PLC Principal / Bastidor Local",
            "kind": "plc_main",
            "vendor": vendor,
            "master_ip": cpu_ip,
            "error_count": sum(1 for m in main_modules if m["status"] == "ERROR"),
            "warning_count": sum(1 for m in main_modules if m["status"] == "WARNING"),
            "modules": main_modules,
        }
    )

    # --- FIELDBUS RACKS (ASi, IO-Link, ConveyLinx) ---
    fb_by_master: dict[tuple[str, str], list[Signal]] = {}
    for s in signals:
        if s.bus_type in ("ASI", "IOLINK", "CONVEYLINX"):
            master = s.bus_master or f"{s.bus_type}-Master"
            fb_by_master.setdefault((s.bus_type, master), []).append(s)

    for (bus_type, master), sigs in sorted(fb_by_master.items(), key=lambda kv: (kv[0][0], _natural_key(kv[0][1]))):
        fb_modules: list[dict[str, Any]] = []
        master_key = f"fb|{bus_type}|{master}|SLOT0"
        m_net = _match_net_device(net_devices, tag=master.split(" ")[0])
        m_errors: list[str] = []
        m_warnings: list[str] = []
        if bus_type == "ASI" and is_mock and driver._asi_address_zero:
            m_errors.append("Esclavo ASi sin direccionar detectado en Dirección 0")
        if m_net is not None:
            if m_net.last_status == "OFFLINE":
                m_errors.append(f"Cabecera/pasarela offline ({m_net.ip_address})")
            elif m_net.last_status == "DEGRADED":
                m_warnings.append(m_net.last_error or f"Cabecera degradada ({m_net.ip_address})")
        m_sim = _apply_mock_fault(master_key, m_errors)
        head_type = "ASI_GW" if bus_type == "ASI" else ("IOL_MASTER" if bus_type == "IOLINK" else "CYX_CTRL")
        fb_modules.append(
            _finalize_module(
                module_key=master_key,
                slot=0,
                label=master,
                subtitle=f"Cabecera {bus_type}",
                cabinet="",
                module_type=head_type,
                is_safety=any(s.is_safety for s in sigs),
                bus_type=bus_type,
                bus_node="0",
                address_range=_address_range(sigs),
                ip_address=m_net.ip_address if m_net else "",
                device_model=m_net.model if m_net else "",
                errors=m_errors,
                warnings=m_warnings,
                simulated_fault=m_sim,
                ok_count=0,
                nok_count=0,
                crossed_count=0,
                channels=[],
            )
        )

        # Group slaves/ports/nodes on this master
        node_groups: dict[str, list[Signal]] = {}
        for s in sigs:
            node_label = (s.module or s.bus_node_address or "NODO").strip()
            node_groups.setdefault(node_label, []).append(s)

        for slot_idx, (node_label, n_sigs) in enumerate(sorted(node_groups.items(), key=lambda kv: _natural_key(kv[1][0].bus_node_address or kv[0])), start=1):
            n_key = f"fb|{bus_type}|{master}|{node_label}"
            bus_node = n_sigs[0].bus_node_address or ""
            ch, errs, warns, ok_c, nok_c, cr_c = _build_channel_list(n_sigs, readings)
            if is_mock and bus_type == "ASI":
                st = driver.get_asi_slave_status(master, bus_node or "?")
                if st != "OK":
                    errs.insert(0, f"Fallo esclavo ASi ({st})")
            elif is_mock and bus_type == "IOLINK":
                iol = driver.get_iolink_port_status(master, bus_node or "?")
                if iol["status"] in ("NO_DEVICE", "WRONG_DEVICE"):
                    errs.insert(0, f"IO-Link {iol['status']}: {iol['event_text']}")
                elif iol["status"] == "EVENT_WARNING":
                    warns.insert(0, f"IO-Link WARNING: {iol['event_text']}")
            n_net = _match_net_device(net_devices, tag=node_label)
            if n_net is not None:
                if n_net.last_status == "OFFLINE":
                    errs.insert(0, f"Nodo offline en red ({n_net.ip_address})")
                elif n_net.last_status == "DEGRADED":
                    warns.append(n_net.last_error or f"Nodo degradado ({n_net.ip_address})")
            n_sim = _apply_mock_fault(n_key, errs)
            fb_modules.append(
                _finalize_module(
                    module_key=n_key,
                    slot=slot_idx,
                    label=node_label,
                    subtitle=f"{bus_type} {bus_node}".strip(),
                    cabinet=n_sigs[0].cabinet or "",
                    module_type=_infer_module_type(n_sigs, bus_type),
                    is_safety=any(x.is_safety for x in n_sigs),
                    bus_type=bus_type,
                    bus_node=bus_node,
                    address_range=_address_range(n_sigs),
                    ip_address=n_net.ip_address if n_net else "",
                    device_model=next((x.device_model for x in n_sigs if x.device_model), ""),
                    errors=errs,
                    warnings=warns,
                    simulated_fault=n_sim,
                    ok_count=ok_c,
                    nok_count=nok_c,
                    crossed_count=cr_c,
                    channels=ch,
                )
            )

        racks.append(
            {
                "id": f"rack-{bus_type.lower()}-{master}",
                "name": f"Red {bus_type} — {master}",
                "kind": "fieldbus",
                "vendor": bus_type,
                "master_ip": m_net.ip_address if m_net else "",
                "error_count": sum(1 for m in fb_modules if m["status"] == "ERROR"),
                "warning_count": sum(1 for m in fb_modules if m["status"] == "WARNING"),
                "modules": fb_modules,
            }
        )

    # --- DRIVES RACK (Servos & VFDs) ---
    if drives:
        drv_modules: list[dict[str, Any]] = []
        for slot_idx, drv in enumerate(sorted(drives, key=lambda d: _natural_key(d.tag)), start=1):
            d_key = f"drv|{drv.id}|{drv.tag}"
            errs = []
            warns = []
            if drv.commissioning_status == "FAULT":
                errs.append(drv.notes or "Accionamiento en estado FAULT")
            d_net = _match_net_device(net_devices, ip=drv.ip_address, tag=drv.tag)
            if d_net is not None:
                if d_net.last_status == "OFFLINE":
                    errs.insert(0, f"Sin conexión de red ({d_net.ip_address})")
                elif d_net.last_status == "DEGRADED":
                    warns.append(d_net.last_error or f"Conexión degradada ({d_net.ip_address})")
            d_sim = _apply_mock_fault(d_key, errs)
            drv_modules.append(
                _finalize_module(
                    module_key=d_key,
                    slot=slot_idx,
                    label=drv.tag,
                    subtitle=drv.name or f"{drv.vendor.title()} {drv.model}",
                    cabinet="",
                    module_type="SERVO" if drv.drive_category == "servo" else "VFD",
                    is_safety=False,
                    bus_type="ETHERNET",
                    bus_node="",
                    address_range=drv.ip_address or "-",
                    ip_address=drv.ip_address or (d_net.ip_address if d_net else ""),
                    device_model=f"{drv.vendor.title()} {drv.model or drv.reference}".strip(),
                    errors=errs,
                    warnings=warns,
                    simulated_fault=d_sim,
                    ok_count=1 if drv.commissioning_status in ("WIRING_OK", "TUNED") else 0,
                    nok_count=1 if drv.commissioning_status == "FAULT" else 0,
                    crossed_count=0,
                    channels=[],
                )
            )
        racks.append(
            {
                "id": "rack-drives",
                "name": "Accionamientos — Servos & Variadores",
                "kind": "drives",
                "vendor": "Ethernet / Fieldbus",
                "master_ip": "",
                "error_count": sum(1 for m in drv_modules if m["status"] == "ERROR"),
                "warning_count": sum(1 for m in drv_modules if m["status"] == "WARNING"),
                "modules": drv_modules,
            }
        )

    all_mods = [m for r in racks for m in r["modules"]]
    return {
        "project_name": project.name,
        "vendor": vendor,
        "summary": {
            "total_racks": len(racks),
            "total_modules": len(all_mods),
            "ok_modules": sum(1 for m in all_mods if m["status"] == "OK"),
            "warning_modules": sum(1 for m in all_mods if m["status"] == "WARNING"),
            "error_modules": sum(1 for m in all_mods if m["status"] == "ERROR"),
        },
        "racks": racks,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
