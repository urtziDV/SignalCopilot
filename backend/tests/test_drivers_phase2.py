import pytest

from app.drivers.base import SignalSpec
from app.drivers.network_diag import check_tcp_port, extract_host_port
from app.drivers.omron_cip_driver import OmronCipDriver
from app.drivers.opcua_driver import OpcUaDriver, build_opcua_node_id
from app.drivers.siemens_s7_driver import SiemensS7Driver, parse_s7_address


def test_parse_s7_addresses():
    a = parse_s7_address("%I0.5")
    assert (a.area, a.byte_offset, a.bit_offset, a.kind) == ("PE", 0, 5, "BOOL")

    q = parse_s7_address("Q2.3")
    assert (q.area, q.byte_offset, q.bit_offset, q.kind) == ("PA", 2, 3, "BOOL")

    iw = parse_s7_address("%IW64")
    assert (iw.area, iw.byte_offset, iw.size, iw.kind) == ("PE", 64, 2, "INT")

    piw = parse_s7_address("PIW256")
    assert (piw.area, piw.byte_offset, piw.size) == ("PE", 256, 2)

    dbx = parse_s7_address("DB10.DBX4.2")
    assert (dbx.area, dbx.db_number, dbx.byte_offset, dbx.bit_offset) == ("DB", 10, 4, 2)

    dbd = parse_s7_address("DB5.DBD12")
    assert (dbd.area, dbd.db_number, dbd.byte_offset, dbd.size, dbd.kind) == ("DB", 5, 12, 4, "REAL")

    with pytest.raises(ValueError):
        parse_s7_address("INVALID_ADDR")


def test_opcua_node_id_and_extract_host_port():
    siemens_sig = SignalSpec(id=1, tag="DI_Start", address="%I0.0", io_type="DI", data_type="BOOL")
    assert build_opcua_node_id(siemens_sig, "siemens") == 'ns=3;s="DI_Start"'

    explicit_sig = SignalSpec(id=2, tag="AI_Temp", address="ns=4;s=TempPV", io_type="AI", data_type="INT")
    assert build_opcua_node_id(explicit_sig, "omron") == "ns=4;s=TempPV"

    host, port = extract_host_port("10.0.0.1", 0, "opc.tcp://192.168.1.50:4841", "opcua")
    assert (host, port) == ("192.168.1.50", 4841)


async def test_real_drivers_fail_gracefully_when_offline():
    opc = OpcUaDriver("opc.tcp://127.0.0.1:49999", timeout_sec=0.3)
    await opc.connect()
    assert opc.is_connected() is False
    assert opc.health().driver_type == "opcua"

    s7 = SiemensS7Driver("127.0.0.1", rack=0, slot=1, port=49998)
    await s7.connect()
    assert s7.is_connected() is False
    assert s7.health().driver_type == "siemens_s7"

    cip = OmronCipDriver("127.0.0.1", port=49997)
    await cip.connect()
    assert cip.is_connected() is False
    assert cip.health().driver_type == "omron_cip"

    tcp = await check_tcp_port("127.0.0.1", 49996, timeout_sec=0.3)
    assert tcp["reachable"] is False
    assert tcp["error"] is not None
