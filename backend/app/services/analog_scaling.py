from typing import Literal

AnalogFault = Literal["WIRE_BREAK", "SATURATION"] | None


def default_raw_max(vendor: str) -> float:
    v = vendor.lower()
    if v == "omron":
        return 8000.0
    if v == "rockwell":
        return 16383.0
    return 27648.0


def raw_to_ma(raw: float, raw_min: float = 0.0, raw_max: float = 27648.0) -> float:
    span = raw_max - raw_min
    if span == 0:
        return 4.0
    ratio = (raw - raw_min) / span
    return 4.0 + ratio * 16.0


def ma_to_raw(ma: float, raw_min: float = 0.0, raw_max: float = 27648.0) -> float:
    ratio = (ma - 4.0) / 16.0
    return raw_min + ratio * (raw_max - raw_min)


def raw_to_percent(raw: float, raw_min: float = 0.0, raw_max: float = 27648.0) -> float:
    span = raw_max - raw_min
    if span == 0:
        return 0.0
    return ((raw - raw_min) / span) * 100.0


def percent_to_raw(percent: float, raw_min: float = 0.0, raw_max: float = 27648.0) -> float:
    return raw_min + (percent / 100.0) * (raw_max - raw_min)


def raw_to_eng(
    raw: float,
    raw_min: float = 0.0,
    raw_max: float = 27648.0,
    eng_min: float = 0.0,
    eng_max: float = 100.0,
) -> float:
    span = raw_max - raw_min
    if span == 0:
        return eng_min
    ratio = (raw - raw_min) / span
    return eng_min + ratio * (eng_max - eng_min)


def eng_to_raw(
    eng: float,
    raw_min: float = 0.0,
    raw_max: float = 27648.0,
    eng_min: float = 0.0,
    eng_max: float = 100.0,
) -> float:
    span = eng_max - eng_min
    if span == 0:
        return raw_min
    ratio = (eng - eng_min) / span
    return raw_min + ratio * (raw_max - raw_min)


def evaluate_analog_fault(
    raw: float,
    ma: float,
    raw_min: float = 0.0,
    raw_max: float = 27648.0,
    wire_break_ma: float = 3.6,
    saturation_ma: float = 20.5,
) -> AnalogFault:
    if ma < wire_break_ma:
        return "WIRE_BREAK"
    # Detect vendor-specific underflow if raw_max matches standard scales.
    if raw_max == 27648.0 and raw < -1728.0:
        return "WIRE_BREAK"
    if raw_max == 8000.0 and raw < -200.0:
        return "WIRE_BREAK"
    if ma > saturation_ma or raw > raw_max * 1.03:
        return "SATURATION"
    return None


def compute_linearity_error(
    measured_0: float | None,
    measured_50: float | None,
    measured_100: float | None,
    eng_min: float,
    eng_max: float,
) -> float | None:
    span = eng_max - eng_min
    if span == 0:
        return None
    points: list[tuple[float, float]] = []
    if measured_0 is not None:
        points.append((eng_min, measured_0))
    if measured_50 is not None:
        points.append((eng_min + span * 0.5, measured_50))
    if measured_100 is not None:
        points.append((eng_max, measured_100))
    if not points:
        return None
    errors = [abs(measured - expected) / abs(span) * 100.0 for expected, measured in points]
    return round(max(errors), 3)
