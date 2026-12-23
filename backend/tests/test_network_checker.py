import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient

from app.services.network_checker import is_valid_host, parse_ping_output


def test_parse_ping_output_windows_en():
    out = (
        "Pinging 192.168.0.10 with 32 bytes of data:\n"
        "Reply from 192.168.0.10: bytes=32 time=3ms TTL=64\n"
    )
    ok, ms = parse_ping_output(out, 0)
    assert ok is True
    assert ms == 3.0


def test_parse_ping_output_windows_es_sub_ms():
    out = (
        "Haciendo ping a 127.0.0.1 con 32 bytes de datos:\n"
        "Respuesta desde 127.0.0.1: bytes=32 tiempo<1m TTL=128\n"
    )
    # Note: Spanish ping uses 'tiempo<1ms'
    out2 = (
        "Haciendo ping a 127.0.0.1 con 32 bytes de datos:\n"
        "Respuesta desde 127.0.0.1: bytes=32 tiempo<1ms TTL=128\n"
    )
    ok1, _ = parse_ping_output(out, 0)
    assert ok1 is True
    ok2, ms2 = parse_ping_output(out2, 0)
    assert ok2 is True
    assert ms2 == 0.5


def test_parse_ping_output_unreachable_exit_zero_not_online():
    out = (
        "Pinging 10.20.30.40 with 32 bytes of data:\n"
        "Reply from 10.20.30.1: Destination host unreachable.\n"
    )
    ok, ms = parse_ping_output(out, 0)
    assert ok is False
    assert ms is None


def test_parse_ping_output_nonzero():
    ok, ms = parse_ping_output("Request timed out.", 1)
    assert ok is False
    assert ms is None


def test_is_valid_host():
    assert is_valid_host("192.168.1.10") is True
    assert is_valid_host("plc-line1.local") is True
    assert is_valid_host("127.0.0.1") is True
    assert is_valid_host("") is False
    assert is_valid_host("192.168.1.1; whoami") is False
    assert is_valid_host("-n 10") is False
    assert is_valid_host("bad host") is False


@pytest.mark.asyncio
async def test_network_devices_crud_sync_and_check():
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
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # Create project with PLC IP
                p_res = await client.post(
                    "/api/projects",
                    json={
                        "name": "NetCheck Test",
                        "connection": {
                            "driver_type": "mock",
                            "vendor": "siemens",
                            "host": "10.61.0.10",
                            "port": 102,
                        },
                    },
                )
                assert p_res.status_code == 201
                pid = p_res.json()["id"]

                # Sync from PLC connection
                sync_res = await client.post(f"/api/projects/{pid}/network/sync")
                assert sync_res.status_code == 200
                sync_data = sync_res.json()
                assert sync_data["added"] == 1
                assert sync_data["devices"][0]["category"] == "plc"

                # Sync again is idempotent
                sync_res2 = await client.post(f"/api/projects/{pid}/network/sync")
                assert sync_res2.json()["added"] == 0

                # Create offline (.9) and degraded (.17 with TCP port) simulated devices
                d_off = await client.post(
                    f"/api/projects/{pid}/network/devices",
                    json={
                        "tag": "SW09",
                        "name": "Switch Test",
                        "category": "switch",
                        "ip_address": "10.61.0.9",
                        "tcp_port": 80,
                    },
                )
                assert d_off.status_code == 201
                off_id = d_off.json()["id"]

                d_deg = await client.post(
                    f"/api/projects/{pid}/network/devices",
                    json={
                        "tag": "GW17",
                        "name": "Gateway Test",
                        "category": "gateway",
                        "ip_address": "10.61.0.17",
                        "tcp_port": 80,
                    },
                )
                assert d_deg.status_code == 201

                # Reject invalid host
                d_bad = await client.post(
                    f"/api/projects/{pid}/network/devices",
                    json={
                        "tag": "BAD",
                        "category": "other",
                        "ip_address": "10.0.0.1 && dir",
                    },
                )
                assert d_bad.status_code == 400

                # Concurrent simulated check
                chk = await client.post(
                    f"/api/projects/{pid}/network/check",
                    json={"simulate": True, "timeout_ms": 500},
                )
                assert chk.status_code == 200
                chk_data = chk.json()
                assert chk_data["checked_count"] == 3
                assert chk_data["summary"]["online"] == 1
                assert chk_data["summary"]["degraded"] == 1
                assert chk_data["summary"]["offline"] == 1

                # Patch device
                patch_res = await client.patch(
                    f"/api/projects/{pid}/network/devices/{off_id}",
                    json={"name": "Switch Actualizado", "ip_address": "10.61.0.12"},
                )
                assert patch_res.status_code == 200
                assert patch_res.json()["name"] == "Switch Actualizado"

                # Single check simulated -> now .12 is ONLINE
                one_res = await client.post(
                    f"/api/projects/{pid}/network/devices/{off_id}/check?simulate=true"
                )
                assert one_res.status_code == 200
                assert one_res.json()["last_status"] == "ONLINE"

                # Delete device
                del_res = await client.delete(f"/api/projects/{pid}/network/devices/{off_id}")
                assert del_res.status_code == 204
                list_res = await client.get(f"/api/projects/{pid}/network/devices")
                assert list_res.json()["summary"]["total"] == 2
        finally:
            app.dependency_overrides.clear()
            await eng.dispose()


@pytest.mark.asyncio
async def test_network_adapters_and_autodetect_plc():
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Adapters endpoint returns a list
        ad_res = await client.get("/api/system/network-adapters")
        assert ad_res.status_code == 200
        adapters = ad_res.json()["adapters"]
        assert isinstance(adapters, list)
        assert len(adapters) >= 1
        assert "ip" in adapters[0] and "label" in adapters[0]

        # Autodetect on loopback succeeds with structured port list
        det_res = await client.post(
            "/api/system/autodetect-plc",
            json={"host": "127.0.0.1", "vendor_hint": "siemens", "timeout_ms": 500},
        )
        assert det_res.status_code == 200
        det = det_res.json()
        assert det["valid_host"] is True
        assert {p["port"] for p in det["ports"]} == {102, 4840, 44818, 80}

        # Invalid host rejected cleanly
        bad_res = await client.post(
            "/api/system/autodetect-plc",
            json={"host": "127.0.0.1; whoami"},
        )
        assert bad_res.status_code == 200
        assert bad_res.json()["valid_host"] is False
        assert bad_res.json()["suggested"] is None


@pytest.mark.asyncio
async def test_autodetect_respects_selected_driver(monkeypatch):
    import app.services.network_checker as nc

    async def fake_probe_tcp(host, port, timeout_sec=1.2, source_ip=None):
        return (port in (102, 4840), 1.0, "")

    async def fake_ping(host, timeout_ms=1200, source_ip=None):
        return (True, 1.0, "")

    monkeypatch.setattr(nc, "probe_tcp", fake_probe_tcp)
    monkeypatch.setattr(nc, "ping_host", fake_ping)

    s7 = await nc.autodetect_plc_protocol(
        "192.168.0.1", vendor_hint="siemens", preferred_driver="siemens_s7"
    )
    assert s7["suggested"]["driver_type"] == "siemens_s7"
    assert s7["suggested"]["port"] == 102

    opc = await nc.autodetect_plc_protocol(
        "192.168.0.1", vendor_hint="siemens", preferred_driver="opcua"
    )
    assert opc["suggested"]["driver_type"] == "opcua"
    assert opc["suggested"]["port"] == 4840

    # Without a preference both open ports still suggest OPC UA.
    auto = await nc.autodetect_plc_protocol("192.168.0.1", vendor_hint="siemens")
    assert auto["suggested"]["driver_type"] == "opcua"
