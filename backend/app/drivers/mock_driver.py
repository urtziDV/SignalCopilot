import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.drivers.base import (
    DriverCapabilities,
    DriverHealth,
    PLCDriver,
    SignalReading,
    SignalSpec,
)
from app.services.analog_scaling import (
    eng_to_raw,
    evaluate_analog_fault,
    ma_to_raw,
    percent_to_raw,
    raw_to_eng,
    raw_to_ma,
    raw_to_percent,
)


@dataclass
class ChatteringState:
    hz: float = 4.0
    last_toggle_monotonic: float = field(default_factory=time.monotonic)


@dataclass
class CylinderState:
    do_extend_id: int
    di_retracted_id: int
    di_extended_id: int
    travel_time_sec: float = 1.2
    inverted_sensors: bool = False
    position: float = 0.0  # 0.0 = retracted, 1.0 = extended
    last_update_monotonic: float = field(default_factory=time.monotonic)


class MockPLCDriver(PLCDriver):
    driver_type = "mock"

    def __init__(self, project_id: int = 0) -> None:
        self.project_id = project_id
        self._connected = False
        self._last_read_at: datetime | None = None
        self._signals: dict[int, SignalSpec] = {}

        # Physical (field) state vs logical (PLC image) state.
        self._di_physical: dict[int, bool] = {}
        self._do_values: dict[int, bool] = {}
        self._ai_raw_base: dict[int, float] = {}
        self._ao_raw: dict[int, float] = {}

        # Simulation features
        self._cross_wires: dict[int, int] = {}  # source_signal_id -> target_signal_id
        self._chattering: dict[int, ChatteringState] = {}
        self._pending_pulses: dict[int, tuple[float, bool]] = {}  # signal_id -> (expires_at, restore_val)
        self._noise_enabled: bool = True
        self._cylinders: list[CylinderState] = []

        # AS-Interface (ASi) & IO-Link simulated fieldbus diagnostics
        self._asi_faults: dict[str, str] = {}  # "master|node" -> OK|MISSING|PERIPHERAL_FAULT|CONFIG_ERROR
        self._asi_address_zero: bool = False
        self._iolink_faults: dict[str, dict[str, str]] = {}  # "master|port" -> {status, event_code, event_text}
        self._hw_module_faults: dict[str, str] = {}  # module_key -> fault reason

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            can_write_do=True,
            can_write_ao=True,
            can_simulate=True,
            supports_symbolic_tags=True,
            supports_subscriptions=True,
        )

    def health(self) -> DriverHealth:
        return DriverHealth(
            driver_type=self.driver_type,
            connected=self._connected,
            latency_ms=1.2,
            last_error=None,
            last_read_at=self._last_read_at,
            extra={
                "noise_enabled": self._noise_enabled,
                "cross_wire_count": len(self._cross_wires),
                "chattering_count": len(self._chattering),
                "cylinder_count": len(self._cylinders),
            },
        )

    def sync_signals(self, signals: list[SignalSpec]) -> None:
        new_map = {s.id: s for s in signals}
        self._signals = new_map

        # Initialize new signals without overwriting already-simulated states.
        for sid, spec in new_map.items():
            if spec.io_type == "DI" and sid not in self._di_physical:
                self._di_physical[sid] = spec.normal_state.upper() == "NC"
            elif spec.io_type == "DO" and sid not in self._do_values:
                self._do_values[sid] = False
            elif spec.io_type == "AI" and sid not in self._ai_raw_base:
                self._ai_raw_base[sid] = (spec.raw_min + spec.raw_max) * 0.5
            elif spec.io_type == "AO" and sid not in self._ao_raw:
                self._ao_raw[sid] = spec.raw_min

        # Prune deleted signals from state dicts.
        valid_ids = set(new_map.keys())
        self._di_physical = {k: v for k, v in self._di_physical.items() if k in valid_ids}
        self._do_values = {k: v for k, v in self._do_values.items() if k in valid_ids}
        self._ai_raw_base = {k: v for k, v in self._ai_raw_base.items() if k in valid_ids}
        self._ao_raw = {k: v for k, v in self._ao_raw.items() if k in valid_ids}
        self._cross_wires = {
            k: v for k, v in self._cross_wires.items() if k in valid_ids and v in valid_ids
        }
        self._chattering = {k: v for k, v in self._chattering.items() if k in valid_ids}
        self._pending_pulses = {k: v for k, v in self._pending_pulses.items() if k in valid_ids}
        self._cylinders = [
            c
            for c in self._cylinders
            if c.do_extend_id in valid_ids
            and c.di_retracted_id in valid_ids
            and c.di_extended_id in valid_ids
        ]

    def _effective_di_states(self) -> dict[int, bool]:
        """Compute PLC image DI values applying any active cross-wire mapping."""
        logical = dict(self._di_physical)
        # Apply cross-wires: if source A is wired to target B, PLC sees A's physical value on B.
        for src_id, dst_id in self._cross_wires.items():
            if src_id in self._di_physical and dst_id in self._signals:
                logical[dst_id] = self._di_physical[src_id]
        # Note: if A is cross-wired to B, A stops receiving its own physical signal unless another wires to A.
        for src_id in self._cross_wires:
            if src_id not in self._cross_wires.values():
                spec = self._signals.get(src_id)
                if spec is not None:
                    logical[src_id] = spec.normal_state.upper() == "NC"
        return logical

    def tick(self, now_monotonic: float | None = None) -> None:
        now = now_monotonic if now_monotonic is not None else time.monotonic()

        # 1. Restore expired DI pulses.
        expired = [sid for sid, (exp, _) in self._pending_pulses.items() if now >= exp]
        for sid in expired:
            _, restore_val = self._pending_pulses.pop(sid)
            if sid in self._di_physical:
                self._di_physical[sid] = restore_val

        # 2. Process chattering signals.
        for sid, chat in list(self._chattering.items()):
            half_period = 0.5 / max(chat.hz, 0.25)
            if (now - chat.last_toggle_monotonic) >= half_period:
                self._di_physical[sid] = not self._di_physical.get(sid, False)
                chat.last_toggle_monotonic = now

        # 3. Advance simulated pneumatic cylinders.
        for cyl in self._cylinders:
            dt = max(0.0, now - cyl.last_update_monotonic)
            cyl.last_update_monotonic = now
            extending = self._do_values.get(cyl.do_extend_id, False)
            step = dt / max(cyl.travel_time_sec, 0.1)
            if extending:
                cyl.position = min(1.0, cyl.position + step)
            else:
                cyl.position = max(0.0, cyl.position - step)

            at_retracted = cyl.position <= 0.05
            at_extended = cyl.position >= 0.95
            if cyl.inverted_sensors:
                self._di_physical[cyl.di_retracted_id] = at_extended
                self._di_physical[cyl.di_extended_id] = at_retracted
            else:
                self._di_physical[cyl.di_retracted_id] = at_retracted
                self._di_physical[cyl.di_extended_id] = at_extended

    async def read_all(self) -> dict[int, SignalReading]:
        self.tick()
        now_utc = datetime.now(timezone.utc)
        self._last_read_at = now_utc
        logical_di = self._effective_di_states()
        readings: dict[int, SignalReading] = {}

        for sid, spec in self._signals.items():
            if spec.io_type == "DI":
                val = bool(logical_di.get(sid, False))
                readings[sid] = SignalReading(
                    signal_id=sid,
                    tag=spec.tag,
                    io_type="DI",
                    raw_value=1.0 if val else 0.0,
                    bool_value=val,
                    eng_value=None,
                    ma_value=None,
                    percent=None,
                    fault=None,
                    timestamp=now_utc,
                )
            elif spec.io_type == "DO":
                val = bool(self._do_values.get(sid, False))
                readings[sid] = SignalReading(
                    signal_id=sid,
                    tag=spec.tag,
                    io_type="DO",
                    raw_value=1.0 if val else 0.0,
                    bool_value=val,
                    eng_value=None,
                    ma_value=None,
                    percent=None,
                    fault=None,
                    timestamp=now_utc,
                )
            elif spec.io_type in ("AI", "AO"):
                if spec.io_type == "AI":
                    base_raw = self._ai_raw_base.get(sid, spec.raw_min)
                    span = spec.raw_max - spec.raw_min
                    if self._noise_enabled and base_raw > spec.raw_min and span > 0:
                        jitter = random.uniform(-0.0015, 0.0015) * span
                        raw = base_raw + jitter
                    else:
                        raw = base_raw
                else:
                    raw = self._ao_raw.get(sid, spec.raw_min)

                ma = raw_to_ma(raw, spec.raw_min, spec.raw_max)
                eng = raw_to_eng(raw, spec.raw_min, spec.raw_max, spec.eng_min, spec.eng_max)
                pct = raw_to_percent(raw, spec.raw_min, spec.raw_max)
                fault = (
                    evaluate_analog_fault(raw, ma, spec.raw_min, spec.raw_max, spec.wire_break_ma)
                    if spec.io_type == "AI"
                    else None
                )
                readings[sid] = SignalReading(
                    signal_id=sid,
                    tag=spec.tag,
                    io_type=spec.io_type,
                    raw_value=raw,
                    bool_value=None,
                    eng_value=eng,
                    ma_value=ma,
                    percent=pct,
                    fault=fault,
                    timestamp=now_utc,
                )

        return readings

    async def write_signal(self, signal_id: int, value: bool | float) -> None:
        spec = self._signals.get(signal_id)
        if spec is None:
            raise KeyError(f"Unknown signal_id={signal_id}")
        if spec.io_type == "DO":
            self._do_values[signal_id] = bool(value)
        elif spec.io_type == "AO":
            self._ao_raw[signal_id] = float(value)
        elif spec.io_type == "DI":
            self._di_physical[signal_id] = bool(value)
        elif spec.io_type == "AI":
            self._ai_raw_base[signal_id] = float(value)

    # --- Simulation control methods ---

    def force_di(self, signal_id: int, value: bool) -> None:
        spec = self._signals.get(signal_id)
        if spec is None or spec.io_type != "DI":
            raise ValueError(f"Signal {signal_id} is not a DI signal")
        self._pending_pulses.pop(signal_id, None)
        self._di_physical[signal_id] = bool(value)

    def toggle_di(self, signal_id: int) -> bool:
        spec = self._signals.get(signal_id)
        if spec is None or spec.io_type != "DI":
            raise ValueError(f"Signal {signal_id} is not a DI signal")
        self._pending_pulses.pop(signal_id, None)
        new_val = not self._di_physical.get(signal_id, False)
        self._di_physical[signal_id] = new_val
        return new_val

    def pulse_di(self, signal_id: int, duration_sec: float = 0.8) -> None:
        spec = self._signals.get(signal_id)
        if spec is None or spec.io_type != "DI":
            raise ValueError(f"Signal {signal_id} is not a DI signal")
        current = self._di_physical.get(signal_id, False)
        # Active state is opposite of normal rest state.
        active = False if spec.normal_state.upper() == "NC" else True
        restore = current if current != active else (not active)
        self._di_physical[signal_id] = active
        self._pending_pulses[signal_id] = (time.monotonic() + max(0.1, duration_sec), restore)

    def set_cross_wire(self, source_signal_id: int, target_signal_id: int) -> None:
        src = self._signals.get(source_signal_id)
        dst = self._signals.get(target_signal_id)
        if not src or src.io_type != "DI" or not dst or dst.io_type != "DI":
            raise ValueError("Both source and target must be DI signals")
        if source_signal_id == target_signal_id:
            raise ValueError("Source and target must be different signals")
        self._cross_wires[source_signal_id] = target_signal_id

    def clear_cross_wire(self, source_signal_id: int) -> None:
        self._cross_wires.pop(source_signal_id, None)

    def set_chattering(self, signal_id: int, enabled: bool, hz: float = 4.0) -> None:
        spec = self._signals.get(signal_id)
        if not spec or spec.io_type != "DI":
            raise ValueError(f"Signal {signal_id} is not a DI signal")
        if enabled:
            self._chattering[signal_id] = ChatteringState(hz=max(0.5, min(20.0, hz)))
        else:
            self._chattering.pop(signal_id, None)

    def set_analog_raw(self, signal_id: int, raw_value: float) -> float:
        spec = self._signals.get(signal_id)
        if not spec or spec.io_type != "AI":
            raise ValueError(f"Signal {signal_id} is not an AI signal")
        self._ai_raw_base[signal_id] = float(raw_value)
        return self._ai_raw_base[signal_id]

    def set_analog_ma(self, signal_id: int, ma_value: float) -> float:
        spec = self._signals.get(signal_id)
        if not spec or spec.io_type != "AI":
            raise ValueError(f"Signal {signal_id} is not an AI signal")
        raw = ma_to_raw(ma_value, spec.raw_min, spec.raw_max)
        self._ai_raw_base[signal_id] = raw
        return raw

    def set_analog_eng(self, signal_id: int, eng_value: float) -> float:
        spec = self._signals.get(signal_id)
        if not spec or spec.io_type != "AI":
            raise ValueError(f"Signal {signal_id} is not an AI signal")
        raw = eng_to_raw(eng_value, spec.raw_min, spec.raw_max, spec.eng_min, spec.eng_max)
        self._ai_raw_base[signal_id] = raw
        return raw

    def set_analog_preset(self, signal_id: int, preset: str) -> float:
        spec = self._signals.get(signal_id)
        if not spec or spec.io_type != "AI":
            raise ValueError(f"Signal {signal_id} is not an AI signal")
        preset_map = {
            "wire_break": ma_to_raw(0.0, spec.raw_min, spec.raw_max),
            "0": percent_to_raw(0.0, spec.raw_min, spec.raw_max),
            "50": percent_to_raw(50.0, spec.raw_min, spec.raw_max),
            "100": percent_to_raw(100.0, spec.raw_min, spec.raw_max),
            "saturation": ma_to_raw(21.5, spec.raw_min, spec.raw_max),
        }
        if preset not in preset_map:
            raise ValueError(f"Unknown preset '{preset}'")
        raw = preset_map[preset]
        self._ai_raw_base[signal_id] = raw
        return raw

    def set_noise_enabled(self, enabled: bool) -> None:
        self._noise_enabled = bool(enabled)

    def configure_cylinder(
        self,
        do_extend_id: int,
        di_retracted_id: int,
        di_extended_id: int,
        travel_time_sec: float = 1.2,
        inverted_sensors: bool = False,
    ) -> CylinderState:
        for sid, expected in (
            (do_extend_id, "DO"),
            (di_retracted_id, "DI"),
            (di_extended_id, "DI"),
        ):
            spec = self._signals.get(sid)
            if not spec or spec.io_type != expected:
                raise ValueError(f"Signal {sid} must be {expected}")
        # Replace existing cylinder sharing the same DO valve.
        self._cylinders = [c for c in self._cylinders if c.do_extend_id != do_extend_id]
        cyl = CylinderState(
            do_extend_id=do_extend_id,
            di_retracted_id=di_retracted_id,
            di_extended_id=di_extended_id,
            travel_time_sec=travel_time_sec,
            inverted_sensors=inverted_sensors,
        )
        self._cylinders.append(cyl)
        return cyl

    def get_do_ids(self) -> list[int]:
        return [sid for sid, spec in self._signals.items() if spec.io_type == "DO"]

    # --- ASi & IO-Link simulation controls ---

    def set_asi_slave_status(self, master: str, node: str, status: str) -> None:
        key = f"{master}|{node}"
        if status == "OK":
            self._asi_faults.pop(key, None)
        else:
            self._asi_faults[key] = status

    def set_asi_address_zero(self, detected: bool) -> None:
        self._asi_address_zero = bool(detected)

    def set_iolink_port_status(
        self,
        master: str,
        port: str,
        status: str,
        event_text: str = "",
        event_code: str = "",
    ) -> None:
        key = f"{master}|{port}"
        if status == "OPERATE":
            self._iolink_faults.pop(key, None)
        else:
            default_codes = {
                "NO_DEVICE": ("0x1800", "Sin dispositivo detectado en puerto"),
                "WRONG_DEVICE": ("0x1802", "DeviceID/VendorID no coincide con configuración"),
                "EVENT_WARNING": ("0x8CA0", "Alerta de mantenimiento / señal marginal"),
            }
            d_code, d_text = default_codes.get(status, ("0x0000", status))
            self._iolink_faults[key] = {
                "status": status,
                "event_code": event_code or d_code,
                "event_text": event_text or d_text,
            }

    def get_asi_slave_status(self, master: str, node: str) -> str:
        return self._asi_faults.get(f"{master}|{node}", "OK")

    def get_iolink_port_status(self, master: str, port: str) -> dict[str, str]:
        return self._iolink_faults.get(
            f"{master}|{port}",
            {"status": "OPERATE", "event_code": "", "event_text": ""},
        )

    def set_hw_module_fault(self, module_key: str, fault_text: str | None) -> None:
        key = (module_key or "").strip()
        if not key:
            return
        if fault_text and fault_text.strip():
            self._hw_module_faults[key] = fault_text.strip()
        else:
            self._hw_module_faults.pop(key, None)

    def get_hw_module_fault(self, module_key: str) -> str | None:
        return self._hw_module_faults.get(module_key)

    def get_sim_state(self) -> dict[str, Any]:
        return {
            "noise_enabled": self._noise_enabled,
            "asi_address_zero": self._asi_address_zero,
            "hw_module_faults": dict(self._hw_module_faults),
            "asi_faults": [
                {"master": k.split("|", 1)[0], "node": k.split("|", 1)[1], "status": v}
                for k, v in self._asi_faults.items()
            ],
            "iolink_faults": [
                {"master": k.split("|", 1)[0], "port": k.split("|", 1)[1], **v}
                for k, v in self._iolink_faults.items()
            ],
            "cross_wires": [
                {
                    "source_signal_id": src,
                    "source_tag": self._signals[src].tag if src in self._signals else str(src),
                    "target_signal_id": dst,
                    "target_tag": self._signals[dst].tag if dst in self._signals else str(dst),
                }
                for src, dst in self._cross_wires.items()
            ],
            "chattering": [
                {
                    "signal_id": sid,
                    "tag": self._signals[sid].tag if sid in self._signals else str(sid),
                    "hz": state.hz,
                }
                for sid, state in self._chattering.items()
            ],
            "cylinders": [
                {
                    "do_extend_id": c.do_extend_id,
                    "do_extend_tag": self._signals[c.do_extend_id].tag if c.do_extend_id in self._signals else "",
                    "di_retracted_id": c.di_retracted_id,
                    "di_retracted_tag": self._signals[c.di_retracted_id].tag if c.di_retracted_id in self._signals else "",
                    "di_extended_id": c.di_extended_id,
                    "di_extended_tag": self._signals[c.di_extended_id].tag if c.di_extended_id in self._signals else "",
                    "travel_time_sec": c.travel_time_sec,
                    "inverted_sensors": c.inverted_sensors,
                    "position": round(c.position, 2),
                }
                for c in self._cylinders
            ],
        }
