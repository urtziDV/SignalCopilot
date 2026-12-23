import os
import struct
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient

from app.services.industrial_scanners import (
    ECAT_ETHERTYPE,
    PN_ETHERTYPE,
    annotate_ethercat_issues,
    annotate_ip_scan_issues,
    annotate_profinet_anomalies,
    annotate_profinet_diagnostics,
    build_dcp_flash_led_frame,
    build_dcp_identify_all_frame,
    build_ecat_datagram,
    decode_al_status,
    decode_dl_status,
    decode_rx_errors,
    infer_device_type,
    is_valid_profinet_name,
    lookup_oui_vendor,
    parse_dcp_identify_response,
    parse_ecat_datagram,
    parse_ip_range,
    wrap_ecat_frame,
)


def test_parse_ip_range_variants():
    ips_cidr = parse_ip_range("192.168.10.0/30")
    assert ips_cidr == ["192.168.10.1", "192.168.10.2"]

    ips_short = parse_ip_range("10.61.0.5-8")
    assert ips_short == ["10.61.0.5", "10.61.0.6", "10.61.0.7", "10.61.0.8"]

    ips_single = parse_ip_range("10.61.0.1")
    assert ips_single == ["10.61.0.1"]

    with pytest.raises(ValueError):
        parse_ip_range("192.168.0.0/16")

    with pytest.raises(ValueError):
        parse_ip_range("")


def test_oui_and_device_type_inference():
    assert lookup_oui_vendor("28:63:36:11:22:33") == "Siemens"
    assert lookup_oui_vendor("00-02-a2-aa-bb-cc") == "IFM Electronic"
    assert lookup_oui_vendor("00:14:97:01:02:03") == "Bihl+Wiedemann"
    assert lookup_oui_vendor("AA:BB:CC:DD:EE:FF") == ""

    assert infer_device_type([102, 80], "Siemens") == ("plc", 102)
    assert infer_device_type([44818, 80], "Insight / ConveyLinx") == ("conveylinx", 44818)
    assert infer_device_type([80], "IFM Electronic") == ("iolink_master", 80)
    assert infer_device_type([80], "Bihl+Wiedemann") == ("gateway", 80)


def test_profinet_dcp_builders_and_parser():
    req = build_dcp_identify_all_frame("02:11:22:33:44:55")
    assert len(req) >= 60
    assert req[0:6] == b"\x01\x0e\xcf\x00\x00\x00"
    assert struct.unpack_from("!H", req, 12)[0] == PN_ETHERTYPE
    assert struct.unpack_from("!H", req, 14)[0] == 0xFEFE

    flash = build_dcp_flash_led_frame("02:11:22:33:44:55", "28:63:36:10:42:01")
    assert len(flash) >= 60
    assert flash[0:6] == bytes.fromhex("286336104201")
    assert struct.unpack_from("!H", flash, 14)[0] == 0xFEFD

    # Construct a synthetic DCP Identify Response with IP, NameOfStation, Type, DeviceID, Role
    def _blk(opt: int, sub: int, data: bytes) -> bytes:
        pad = b"\x00" if len(data) % 2 else b""
        return struct.pack("!BBH", opt, sub, len(data)) + data + pad

    blocks = b"".join(
        [
            _blk(0x01, 0x02, b"\x00\x01" + bytes([192, 168, 0, 5]) + bytes([255, 255, 255, 0]) + bytes([0, 0, 0, 0])),
            _blk(0x02, 0x01, b"\x00\x00IM 155-6 PN HF"),
            _blk(0x02, 0x02, b"\x00\x00et200sp-a1"),
            _blk(0x02, 0x03, struct.pack("!HHH", 0, 0x002A, 0x0313)),
            _blk(0x02, 0x04, b"\x00\x00\x01\x00"),
        ]
    )
    eth = bytes.fromhex("021122334455") + bytes.fromhex("286336221005") + struct.pack("!H", PN_ETHERTYPE)
    dcp_hdr = struct.pack("!HBBIHH", 0xFEFF, 0x05, 0x01, 0x10000001, 0, len(blocks))
    parsed = parse_dcp_identify_response(eth + dcp_hdr + blocks)
    assert parsed is not None
    assert parsed["mac"] == "28:63:36:22:10:05"
    assert parsed["name_of_station"] == "et200sp-a1"
    assert parsed["ip"] == "192.168.0.5"
    assert parsed["vendor"] == "Siemens"
    assert parsed["vendor_id"] == "0x002A"
    assert parsed["role"] == "IO-Device"


def test_profinet_anomaly_detection():
    devs = [
        {"mac": "01", "ip": "192.168.0.10", "name_of_station": "drv-1"},
        {"mac": "02", "ip": "192.168.0.10", "name_of_station": "drv-1"},
        {"mac": "03", "ip": "0.0.0.0", "name_of_station": ""},
    ]
    issues = annotate_profinet_anomalies(devs)
    assert any("IP duplicada" in i for i in issues)
    assert any("NameOfStation duplicado" in i for i in issues)
    assert any("sin dirección IP" in i for i in issues)
    assert any("sin NameOfStation" in i for i in issues)
    assert any("IP DUPLICADA" in a for a in devs[0]["anomalies"])
    assert any("SIN IP" in a for a in devs[2]["anomalies"])


def test_ethercat_builders_and_decoders():
    dgram = build_ecat_datagram(0x07, 0x05, 0x0000, 0x0130, b"\x08\x00")
    frame = wrap_ecat_frame("02:11:22:33:44:55", dgram)
    assert struct.unpack_from("!H", frame, 12)[0] == ECAT_ETHERTYPE
    parsed = parse_ecat_datagram(frame)
    assert parsed is not None
    cmd, idx, payload, wkc = parsed
    assert cmd == 0x07
    assert idx == 0x05
    assert payload == b"\x08\x00"
    assert wkc == 0

    al = decode_al_status(0x14, 0x001B)
    assert al["al_state"] == "SAFE-OP"
    assert al["al_error_flag"] is True
    assert "Watchdog" in al["al_status_text"]

    dl = decode_dl_status(0x00F0)  # Port 0 & Port 1 link+comm bits set
    assert dl[0]["link"] is True and dl[0]["comm"] is True
    assert dl[1]["link"] is True and dl[1]["comm"] is True
    assert dl[2]["link"] is False

    rx = decode_rx_errors(bytes([0, 0, 3, 14, 0, 0, 0, 0]))
    assert rx[1]["invalid_frames"] == 3
    assert rx[1]["rx_errors"] == 14


def test_ip_scan_diagnostics():
    hosts = [
        {"ip": "192.168.0.1", "latency_ms": 1.2, "mac": "28:63:36:10:00:01", "open_ports": [80], "category": "plc", "in_project": True},
        {"ip": "192.168.0.10", "latency_ms": 95.0, "mac": "00:0E:8C:AA:00:01", "open_ports": [80], "category": "vfd", "in_project": False},
        {"ip": "192.168.0.11", "latency_ms": None, "mac": "00:0E:8C:AA:00:01", "open_ports": [], "category": "other", "in_project": False},
    ]
    diags, missing = annotate_ip_scan_issues(
        hosts,
        scanned_ips={"192.168.0.1", "192.168.0.10", "192.168.0.11", "192.168.0.50"},
        project_devices=[
            {"ip": "192.168.0.1", "tag": "PLC", "name": "CPU", "category": "plc"},
            {"ip": "192.168.0.50", "tag": "VFD1", "name": "Variador", "category": "vfd"},
        ],
    )
    codes = {d["code"] for d in diags}
    assert "DUP_MAC" in codes
    assert "HIGH_LATENCY_CRIT" in codes
    assert "ICMP_BLOCKED_ARP_ONLY" in codes
    assert "PLC_PORTS_CLOSED" in codes
    assert "MISSING_PROJECT_DEVICES" in codes
    assert "UNDOCUMENTED_HOSTS" in codes
    assert len(missing) == 1 and missing[0]["ip"] == "192.168.0.50"


def test_profinet_extended_diagnostics():
    assert is_valid_profinet_name("et200sp-armario-a1.linea1") is True
    assert is_valid_profinet_name("Bad_Name") is False
    assert is_valid_profinet_name("-bad-start") is False

    devs = [
        {"mac": "01", "ip": "192.168.0.1", "netmask": "255.255.255.0", "name_of_station": "plc-1", "role": "IO-Controller"},
        {"mac": "02", "ip": "192.168.0.10", "netmask": "255.255.0.0", "name_of_station": "Bad_Drive", "role": "IO-Device"},
        {"mac": "03", "ip": "192.168.0.10", "netmask": "255.255.255.0", "name_of_station": "plc-2", "role": "IO-Controller"},
    ]
    _, diags = annotate_profinet_diagnostics(devs)
    codes = {d["code"] for d in diags}
    assert "PN_DUP_IP" in codes
    assert "PN_INVALID_NAME" in codes
    assert "PN_SUBNET_MISMATCH" in codes
    assert "PN_MULTI_CONTROLLER" in codes


def test_ethercat_extended_diagnostics():
    slaves = [
        {
            "position": 0,
            "station_addr": "0x03E9",
            "name": "Coupler",
            "al_state": "OP",
            "al_error_flag": False,
            "al_status_code": "0x0000",
            "al_status_text": "OK",
            "dl_ports": [{"port": 0, "link": False, "comm": False}],
            "rx_errors": [{"port": 0, "invalid_frames": 0, "rx_errors": 0}],
            "total_rx_errors": 0,
        },
        {
            "position": 1,
            "station_addr": "0x03E9",
            "name": "Servo",
            "al_state": "SAFE-OP",
            "al_error_flag": True,
            "al_status_code": "0x001B",
            "al_status_text": "Watchdog",
            "dl_ports": [{"port": 0, "link": True, "comm": False}],
            "rx_errors": [{"port": 1, "invalid_frames": 3, "rx_errors": 12}],
            "total_rx_errors": 15,
        },
    ]
    diags = annotate_ethercat_issues(slaves)
    codes = {d["code"] for d in diags}
    assert "ECAT_DUP_STATION_ADDR" in codes
    assert "ECAT_AL_FAULT" in codes
    assert "ECAT_RX_CRC_ERRORS" in codes
    assert "ECAT_LINK_DOWN" in codes
    assert "ECAT_LINK_NO_COMM" in codes


@pytest.mark.asyncio
async def test_scanner_endpoints_simulated():
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["SIGNALCOPILOT_DATA_DIR"] = tmpdir
        from app.config import Settings
        from app.db.database import create_engine_and_session, get_db, init_db
        from app.main import app

        s = Settings()
        eng, session_factory = create_engine_and_session(s.DATABASE_URL)
        await init_db(eng)

        async def override_get_db():
            async with session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                proj = (await client.post("/api/projects", json={"name": "Scanner Test"})).json()
                pid = proj["id"]

                # Capabilities
                caps_res = await client.get(f"/api/projects/{pid}/network/capabilities")
                assert caps_res.status_code == 200
                assert "npcap_available" in caps_res.json()

                # IP Scanner (simulated)
                ip_res = await client.post(
                    f"/api/projects/{pid}/network/scan-ip",
                    json={"target": "192.168.0.0/24", "simulate": True},
                )
                assert ip_res.status_code == 200
                ip_data = ip_res.json()
                assert ip_data["simulated"] is True
                assert ip_data["alive_count"] >= 5
                lenze_host = next(h for h in ip_data["hosts"] if h["vendor"] == "Lenze")
                assert list(zip(lenze_host["port_labels"], lenze_host["open_ports"])) == [
                    ("Modbus", 502),
                    ("HTTP", 80),
                ]

                # Invalid IP range -> 400
                bad_res = await client.post(
                    f"/api/projects/{pid}/network/scan-ip",
                    json={"target": "192.168.0.0/16", "simulate": False},
                )
                assert bad_res.status_code == 400

                # PROFINET DCP (simulated)
                pn_res = await client.post(
                    f"/api/projects/{pid}/network/scan-profinet",
                    json={"simulate": True},
                )
                assert pn_res.status_code == 200
                pn_data = pn_res.json()
                assert pn_data["device_count"] >= 5
                assert pn_data["anomaly_count"] >= 2
                assert len(pn_data["issues"]) >= 2

                # Flash LED (simulated)
                flash_res = await client.post(
                    f"/api/projects/{pid}/network/profinet/flash-led",
                    json={"mac": "28:63:36:10:42:01", "simulate": True},
                )
                assert flash_res.status_code == 200
                assert flash_res.json()["ok"] is True

                # EtherCAT (simulated)
                ecat_res = await client.post(
                    f"/api/projects/{pid}/network/scan-ethercat",
                    json={"simulate": True},
                )
                assert ecat_res.status_code == 200
                ecat_data = ecat_res.json()
                assert ecat_data["slave_count"] == 6
                assert ecat_data["error_count"] >= 1
                assert ecat_data["total_rx_errors"] > 0
        finally:
            app.dependency_overrides.clear()
            await eng.dispose()
