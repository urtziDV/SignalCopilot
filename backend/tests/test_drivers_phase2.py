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

    # PLC-program variable mapping (used to show PLC.IN/OUT state next to physical I/O)
    in_sig = SignalSpec(
        id=3, tag="IN001_EMERG", address="%I1051.0", io_type="DI", data_type="BOOL", plc_ref="PLC.IN[1]"
    )
    assert build_opcua_node_id(in_sig, "siemens") == 'ns=3;s="PLC"."IN"[1]."ON"'
    out_sig = SignalSpec(
        id=4, tag="OUT001_LAMP", address="%Q1054.0", io_type="DO", data_type="BOOL", plc_ref="PLC.OUT[1]"
    )
    assert build_opcua_node_id(out_sig, "siemens") == 'ns=3;s="PLC"."OUT"[1]'
    # S7 addresses stay untouched for the classic driver
    assert in_sig.address == "%I1051.0"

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


def test_opcua_credentials_persisted_and_not_leaked_in_health():
    from fastapi.testclient import TestClient
    from app.main import app

    opc = OpcUaDriver("opc.tcp://127.0.0.1:49999", username="opcuser", password="super_secret_pw")
    h = opc.health()
    assert h.extra["auth_mode"] == "username_password"
    assert h.extra["username"] == "opcuser"
    assert "super_secret_pw" not in str(h.extra)

    with TestClient(app) as client:
        demo = client.post("/api/projects/demo").json()
        pid = demo["id"]
        saved = client.post(
            f"/api/projects/{pid}/connections",
            json={
                "name": "PLC OPC UA",
                "driver_type": "opcua",
                "vendor": "siemens",
                "host": "10.0.0.10",
                "port": 4840,
                "rack": 0,
                "slot": 1,
                "endpoint_url": "opc.tcp://10.0.0.10:4840",
                "username": "commissioning",
                "password": "my_opc_password",
            },
        )
        assert saved.status_code == 200
        proj = client.get(f"/api/projects/{pid}").json()
        conn = proj["connections"][0]
        assert conn["username"] == "commissioning"
        assert conn["password"] == "my_opc_password"

        # Verify health endpoint does not leak password
        dh = client.get(f"/api/projects/{pid}/driver-health").json()
        assert dh["extra"]["auth_mode"] == "username_password"
        assert "my_opc_password" not in str(dh)

        # Switch to simulator without overwriting saved OPC UA config
        r_sim = client.post(f"/api/projects/{pid}/connection/mode", json={"mode": "simulator"})
        assert r_sim.status_code == 200
        assert r_sim.json()["mode"] == "simulator"
        assert r_sim.json()["driver_type"] == "mock"
        assert r_sim.json()["plc_connected"] is True
        assert client.get(f"/api/projects/{pid}").json()["connections"][0]["driver_type"] == "opcua"

        # Disconnect cleanly
        r_disc = client.post(f"/api/projects/{pid}/connection/mode", json={"mode": "disconnect"})
        assert r_disc.status_code == 200
        assert r_disc.json()["mode"] == "disconnected"
        assert r_disc.json()["plc_connected"] is False

        # Try connecting back to unreachable PLC -> reports plc_connected=False honestly
        r_plc = client.post(f"/api/projects/{pid}/connection/mode", json={"mode": "plc"})
        assert r_plc.status_code == 200
        assert r_plc.json()["driver_type"] == "opcua"
        assert r_plc.json()["plc_connected"] is False

        client.delete(f"/api/projects/{pid}")
