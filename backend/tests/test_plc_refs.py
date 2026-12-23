import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient

from app.db.models import Signal
from app.services.actuator_sync import detect_actuators_from_signals
from app.services.plc_refs import extract_io_plc_ref, format_element_plc_ref, infer_signal_plc_ref


def test_infer_and_format_plc_refs():
    assert infer_signal_plc_ref("IN053_59S1") == "PLC.IN[53]"
    assert infer_signal_plc_ref("OUT061_43QC1") == "PLC.OUT[61]"
    assert infer_signal_plc_ref("IN001_EDM") == "PLC.IN[1]"
    assert infer_signal_plc_ref("DI_EStop_Cab01", "PLC.IN[99]") == "PLC.IN[99]"
    assert infer_signal_plc_ref("DI_EStop_Cab01") == ""

    assert format_element_plc_ref("EV", 3, "") == "PLC.EV[3]"
    assert format_element_plc_ref("EV", "", "EV{12}") == "PLC.EV[12]"
    assert format_element_plc_ref("MOT", "7", "") == "PLC.MOT[7]"
    assert format_element_plc_ref("MOT", "", "MOT{15}") == "PLC.MOT[15]"
    assert format_element_plc_ref("OTHER", 1, "") == ""

    assert extract_io_plc_ref("IN", "5", "") == "PLC.IN[5]"
    assert extract_io_plc_ref("OUT", "12", "") == "PLC.OUT[12]"
    assert extract_io_plc_ref("IN", "", "FC_DET_INDEX_v1(DET := %I1051.0,INDEX := 24);") == "PLC.IN[24]"
    assert extract_io_plc_ref("OUT", "", "%Q1053.1 := PLC.OUT[8];") == "PLC.OUT[8]"


def test_actuator_detect_attaches_ev_plc_ref():
    sigs = [
        Signal(id=1, project_id=1, tag="OUT061_43QC1", address="%Q1218.0", io_type="DO", data_type="BOOL", description="SUBIR(+) CIL TOPE", wire_number="43QC1", normal_state="NO", plc_vendor="siemens", bus_type="HARDWIRED"),
        Signal(id=2, project_id=1, tag="OUT062_43QC1", address="%Q1218.1", io_type="DO", data_type="BOOL", description="BAJAR(-) CIL TOPE", wire_number="43QC1", normal_state="NO", plc_vendor="siemens", bus_type="HARDWIRED"),
    ]
    hints = [{"num": "3", "name": "43QC1", "description": "EV PAQ CAIDO 1", "tag": "EV{3}", "plc_ref": "PLC.EV[3]"}]
    found = detect_actuators_from_signals(sigs, ev_hints=hints)
    assert len(found) == 1
    assert found[0]["plc_ref"] == "PLC.EV[3]"


@pytest.mark.asyncio
async def test_api_exposes_plc_refs_on_signals_and_actuators():
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["SIGNALCOPILOT_DATA_DIR"] = tmpdir
        from app.config import Settings
        from app.db.database import create_engine_and_session, get_db, init_db
        from app.drivers.registry import registry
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
                proj = (await client.post("/api/projects", json={"name": "PLC Ref Test"})).json()
                pid = proj["id"]

                s_in = (
                    await client.post(
                        f"/api/projects/{pid}/signals",
                        json={"tag": "IN053_59S1", "address": "%I1018.0", "io_type": "DI"},
                    )
                ).json()
                assert s_in["plc_ref"] == "PLC.IN[53]"

                s_out = (
                    await client.post(
                        f"/api/projects/{pid}/signals",
                        json={"tag": "OUT061_43QC1", "address": "%Q1218.0", "io_type": "DO"},
                    )
                ).json()
                assert s_out["plc_ref"] == "PLC.OUT[61]"

                # Search by PLC ref works on API
                srch = (await client.get(f"/api/projects/{pid}/signals", params={"search": "PLC.IN[53]"})).json()
                assert len(srch) == 1 and srch[0]["id"] == s_in["id"]

                act = (
                    await client.post(
                        f"/api/projects/{pid}/diagnostics/actuators",
                        json={
                            "name": "43QC1 — CIL TOPE",
                            "plc_ref": "PLC.EV[3]",
                            "actuator_type": "cylinder_single",
                            "do_extend_id": s_out["id"],
                            "di_retracted_id": s_in["id"],
                        },
                    )
                ).json()
                assert act["plc_ref"] == "PLC.EV[3]"
                assert act["do_extend_plc_ref"] == "PLC.OUT[61]"
                assert act["di_retracted_plc_ref"] == "PLC.IN[53]"
        finally:
            await registry.shutdown_all()
            app.dependency_overrides.clear()
            await eng.dispose()
