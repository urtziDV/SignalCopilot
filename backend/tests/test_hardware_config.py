import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_hardware_config_racks_faults_and_mock_toggle():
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
                # Seed demo project (has hardwired, ASi, IO-Link, drives, and network devices)
                demo_res = await client.post("/api/projects/demo?force_new=false")
                assert demo_res.status_code == 200
                pid = demo_res.json()["id"]

                # Fetch hardware config
                hw_res = await client.get(f"/api/projects/{pid}/diagnostics/hardware")
                assert hw_res.status_code == 200
                hw = hw_res.json()
                assert hw["summary"]["total_racks"] >= 3  # main + ASi/IO-Link + drives
                rack_kinds = {r["kind"] for r in hw["racks"]}
                assert {"plc_main", "fieldbus", "drives"} <= rack_kinds

                # Demo has a drive in FAULT (320M1), so drives rack should flag ERROR
                drives_rack = next(r for r in hw["racks"] if r["kind"] == "drives")
                assert drives_rack["error_count"] >= 1
                faulted_drv = next(m for m in drives_rack["modules"] if m["label"] == "320M1")
                assert faulted_drv["status"] == "ERROR"

                # Safety module detection on CPU or DI module
                main_rack = next(r for r in hw["racks"] if r["kind"] == "plc_main")
                assert main_rack["modules"][0]["module_type"] == "CPU"
                assert any(m["is_safety"] for m in main_rack["modules"])

                # Inject mock hardware fault on a slot 1 hardwired module
                target_mod = main_rack["modules"][1]
                mkey = target_mod["module_key"]
                f_res = await client.post(
                    f"/api/projects/{pid}/mock/hw-fault",
                    json={"module_key": mkey, "fault": "Fallo hardware simulado (SF/BF)"},
                )
                assert f_res.status_code == 200
                assert mkey in f_res.json()["hw_module_faults"]

                hw2 = (await client.get(f"/api/projects/{pid}/diagnostics/hardware")).json()
                main2 = next(r for r in hw2["racks"] if r["kind"] == "plc_main")
                mod2 = next(m for m in main2["modules"] if m["module_key"] == mkey)
                assert mod2["status"] == "ERROR"
                assert mod2["simulated_fault"] is True
                assert any("simulado" in e.lower() for e in mod2["errors"])

                # Clear mock hardware fault
                c_res = await client.post(
                    f"/api/projects/{pid}/mock/hw-fault",
                    json={"module_key": mkey, "fault": None},
                )
                assert c_res.status_code == 200
                hw3 = (await client.get(f"/api/projects/{pid}/diagnostics/hardware")).json()
                main3 = next(r for r in hw3["racks"] if r["kind"] == "plc_main")
                mod3 = next(m for m in main3["modules"] if m["module_key"] == mkey)
                assert mod3["simulated_fault"] is False

                # Inferred electrical designation: CPU from the PLC network tag,
                # and fieldbus/drive cards from their own tag.
                from app.api.routes_diagnostics import _inferred_designation

                class _NetDev:
                    def __init__(self, tag: str, ip_address: str):
                        self.tag = tag
                        self.ip_address = ip_address

                net_tags = [_NetDev("PLC", "10.61.0.1"), _NetDev("550A1", "10.61.0.1"), _NetDev("316A1", "10.61.0.51")]
                assert _inferred_designation(
                    {"module_type": "CPU", "label": "PLC SIEMENS (siemens_s7)", "ip_address": "10.61.0.1"},
                    net_tags,
                ) == "550A1"
                assert _inferred_designation(
                    {"module_type": "ASI_SLAVE", "label": "59S1", "bus_type": "ASI"}, net_tags
                ) == "59S1"
                assert _inferred_designation(
                    {"module_type": "SERVO", "label": "316M1", "bus_type": "ETHERNET"}, net_tags
                ) == "316M1"
                assert _inferred_designation(
                    {"module_type": "DI", "label": "IN_W7", "bus_type": "HARDWIRED"}, net_tags
                ) == "IN_W7"

                # ASi slave fault turns slave card ERROR
                asi_rack = next(r for r in hw3["racks"] if r["kind"] == "fieldbus" and "ASi" in r["name"])
                slave = asi_rack["modules"][1]
                master_name = asi_rack["name"].split("— ", 1)[1]
                af_res = await client.post(
                    f"/api/projects/{pid}/mock/asi/slave",
                    json={"master": master_name, "node": slave["bus_node"], "status": "MISSING"},
                )
                assert af_res.status_code == 200
                hw4 = (await client.get(f"/api/projects/{pid}/diagnostics/hardware")).json()
                asi4 = next(r for r in hw4["racks"] if r["id"] == asi_rack["id"])
                sl4 = next(m for m in asi4["modules"] if m["module_key"] == slave["module_key"])
                assert sl4["status"] == "ERROR"
                assert any("MISSING" in e for e in sl4["errors"])
        finally:
            app.dependency_overrides.clear()
            await eng.dispose()
