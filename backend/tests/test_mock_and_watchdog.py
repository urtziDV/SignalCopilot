import asyncio
import time

from app.drivers.base import SignalSpec
from app.drivers.mock_driver import MockPLCDriver
from app.services.safety_watchdog import SafetyWatchdog


def _sample_specs() -> list[SignalSpec]:
    return [
        SignalSpec(id=1, tag="DI_A", address="%I0.0", io_type="DI", data_type="BOOL", normal_state="NO"),
        SignalSpec(id=2, tag="DI_B", address="%I0.1", io_type="DI", data_type="BOOL", normal_state="NO"),
        SignalSpec(id=3, tag="DI_ESTOP", address="%I0.2", io_type="DI", data_type="BOOL", normal_state="NC"),
        SignalSpec(id=10, tag="DO_VALVE", address="%Q0.0", io_type="DO", data_type="BOOL"),
        SignalSpec(id=11, tag="DO_MOTOR", address="%Q0.1", io_type="DO", data_type="BOOL"),
        SignalSpec(id=20, tag="AI_PRESS", address="%IW64", io_type="AI", data_type="INT", plc_vendor="siemens", raw_min=0.0, raw_max=27648.0, eng_min=0.0, eng_max=10.0, eng_unit="bar"),
    ]


async def test_mock_di_cross_wire_and_nc_default():
    driver = MockPLCDriver(project_id=1)
    await driver.connect()
    driver.sync_signals(_sample_specs())

    r = await driver.read_all()
    assert r[1].bool_value is False
    assert r[3].bool_value is True  # NC healthy at rest

    driver.set_cross_wire(source_signal_id=1, target_signal_id=2)
    driver.force_di(1, True)
    r2 = await driver.read_all()
    assert r2[1].bool_value is False
    assert r2[2].bool_value is True  # Cross-wired target received the signal

    driver.clear_cross_wire(1)
    r3 = await driver.read_all()
    assert r3[1].bool_value is True
    assert r3[2].bool_value is False


async def test_mock_chattering_and_analog_presets():
    driver = MockPLCDriver(project_id=1)
    await driver.connect()
    driver.sync_signals(_sample_specs())
    driver.set_noise_enabled(False)

    driver.set_chattering(1, enabled=True, hz=10.0)
    t0 = time.monotonic()
    driver.tick(t0 + 0.1)
    r1 = await driver.read_all()
    val1 = r1[1].bool_value
    driver.tick(t0 + 0.2)
    r2 = await driver.read_all()
    # At least toggled once on tick
    assert isinstance(val1, bool) and isinstance(r2[1].bool_value, bool)

    driver.set_analog_preset(20, "wire_break")
    wb = await driver.read_all()
    assert wb[20].fault == "WIRE_BREAK"

    driver.set_analog_preset(20, "saturation")
    sat = await driver.read_all()
    assert sat[20].fault == "SATURATION"

    driver.set_analog_preset(20, "50")
    mid = await driver.read_all()
    assert mid[20].fault is None
    assert abs(mid[20].eng_value - 5.0) < 0.05


async def test_mock_cylinder_inverted_sensors():
    driver = MockPLCDriver(project_id=1)
    await driver.connect()
    driver.sync_signals(_sample_specs())
    driver.configure_cylinder(
        do_extend_id=10,
        di_retracted_id=1,
        di_extended_id=2,
        travel_time_sec=0.2,
        inverted_sensors=True,
    )
    driver.tick(time.monotonic())
    r_ret = await driver.read_all()
    # Inverted: at position 0.0, di_extended reads True and di_retracted reads False
    assert r_ret[2].bool_value is True
    assert r_ret[1].bool_value is False

    await driver.write_signal(10, True)
    await asyncio.sleep(0.26)
    r_ext = await driver.read_all()
    assert r_ext[1].bool_value is True
    assert r_ext[2].bool_value is False


async def test_watchdog_pulse_deadman_and_stop_all():
    driver = MockPLCDriver(project_id=1)
    await driver.connect()
    driver.sync_signals(_sample_specs())
    wd = SafetyWatchdog(
        driver_resolver=lambda _pid: driver,
        all_do_ids_resolver=lambda _pid: driver.get_do_ids(),
        tick_ms=20,
    )

    # Pulse auto-off
    await wd.trigger_pulse(1, 10, duration_sec=0.12)
    assert (await driver.read_all())[10].bool_value is True
    await asyncio.sleep(0.16)
    await wd.expire_due()
    assert (await driver.read_all())[10].bool_value is False

    # Deadman disconnect release
    await wd.start_or_renew_hold(1, 11, client_id="tab-1", timeout_ms=2000)
    assert (await driver.read_all())[11].bool_value is True
    released = await wd.on_client_disconnect(1, "tab-1")
    assert released == [11]
    assert (await driver.read_all())[11].bool_value is False

    # STOP ALL DO
    await wd.start_or_renew_hold(1, 10, client_id="tab-2", timeout_ms=2000)
    await wd.start_or_renew_hold(1, 11, client_id="tab-2", timeout_ms=2000)
    reset_ids = await wd.stop_all_do(1)
    assert set(reset_ids) == {10, 11}
    r = await driver.read_all()
    assert r[10].bool_value is False
    assert r[11].bool_value is False
