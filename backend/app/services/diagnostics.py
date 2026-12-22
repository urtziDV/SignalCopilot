import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Actuator, CheckEvent, Signal
from app.drivers.base import PLCDriver, SignalReading
from app.drivers.mock_driver import MockPLCDriver
from app.services.polling_engine import PollingEngine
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
    timeout = max(0.5, min(float(actuator.timeout_sec), 10.0))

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

            # Command extend
            await watchdog.trigger_pulse(project_id, actuator.do_extend_id, duration_sec=timeout + 1.0)
            t_start = time.monotonic()
            reached_ext = False
            saw_ret_appear = False

            while (time.monotonic() - t_start) <= timeout:
                await asyncio.sleep(0.04)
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
                if actuator.do_retract_id is not None:
                    await watchdog.trigger_pulse(project_id, actuator.do_retract_id, duration_sec=timeout + 1.0)
                t_ret = time.monotonic()
                reached_ret = actuator.di_retracted_id is None
                while not reached_ret and (time.monotonic() - t_ret) <= timeout:
                    await asyncio.sleep(0.04)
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
