from app.services.analog_scaling import (
    compute_linearity_error,
    default_raw_max,
    eng_to_raw,
    evaluate_analog_fault,
    ma_to_raw,
    raw_to_eng,
    raw_to_ma,
    raw_to_percent,
)


def test_default_raw_max():
    assert default_raw_max("siemens") == 27648.0
    assert default_raw_max("omron") == 8000.0


def test_siemens_scaling_roundtrip():
    raw_mid = 13824.0
    assert abs(raw_to_ma(raw_mid, 0.0, 27648.0) - 12.0) < 1e-6
    assert abs(raw_to_percent(raw_mid, 0.0, 27648.0) - 50.0) < 1e-6
    assert abs(raw_to_eng(raw_mid, 0.0, 27648.0, 0.0, 10.0) - 5.0) < 1e-6
    assert abs(ma_to_raw(20.0, 0.0, 27648.0) - 27648.0) < 1e-6
    assert abs(eng_to_raw(7.5, 0.0, 27648.0, 0.0, 10.0) - 20736.0) < 1e-6


def test_omron_scaling_and_faults():
    assert abs(raw_to_ma(4000.0, 0.0, 8000.0) - 12.0) < 1e-6
    assert abs(raw_to_eng(8000.0, 0.0, 8000.0, 0.0, 50.0) - 50.0) < 1e-6

    # Wire break (< 3.6 mA or deep negative raw)
    assert evaluate_analog_fault(-2000.0, 0.0, 0.0, 27648.0, 3.6) == "WIRE_BREAK"
    assert evaluate_analog_fault(ma_to_raw(2.5, 0.0, 8000.0), 2.5, 0.0, 8000.0, 3.6) == "WIRE_BREAK"

    # Saturation (> 20.5 mA)
    assert evaluate_analog_fault(ma_to_raw(21.5, 0.0, 27648.0), 21.5, 0.0, 27648.0, 3.6) == "SATURATION"
    assert evaluate_analog_fault(4000.0, 12.0, 0.0, 8000.0, 3.6) is None


def test_linearity_error():
    err = compute_linearity_error(0.0, 5.1, 9.9, 0.0, 10.0)
    assert err == 1.0
    assert compute_linearity_error(None, None, None, 0.0, 10.0) is None
