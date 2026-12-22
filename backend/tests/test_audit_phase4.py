from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_audit_xml_tia_sysmac_and_eplan():
    with TestClient(app) as client:
        demo = client.post("/api/projects/demo").json()
        pid = demo["id"]

        # TIA Portal XML sample -> detects DOUBLE_COIL on DO_Cyl01_Extend, UNDECLARED_TAG DI_Door_Aux, UNUSED_IO
        tia_xml = (settings.SAMPLES_DIR / "tia_portal_program_sample.xml").read_bytes()
        r_tia = client.post(
            f"/api/projects/{pid}/audit/xml",
            files={"file": ("tia_portal_program_sample.xml", tia_xml, "application/xml")},
        )
        assert r_tia.status_code == 200
        rep_tia = r_tia.json()
        cats_tia = {f["category"] for f in rep_tia["findings"]}
        assert "DOUBLE_COIL" in cats_tia
        assert "UNDECLARED_TAG" in cats_tia
        assert "UNUSED_IO" in cats_tia
        assert any(f["category"] == "DOUBLE_COIL" and f["tag"] == "DO_Cyl01_Extend" for f in rep_tia["findings"])

        # Sysmac PLCopen XML sample -> detects DOUBLE_COIL on DO_PUSHER_YV1
        sys_xml = (settings.SAMPLES_DIR / "sysmac_plcopen_sample.xml").read_bytes()
        r_sys = client.post(
            f"/api/projects/{pid}/audit/xml",
            files={"file": ("sysmac_plcopen_sample.xml", sys_xml, "application/xml")},
        )
        assert r_sys.status_code == 200
        rep_sys = r_sys.json()
        assert any(f["category"] == "DOUBLE_COIL" and f["tag"] == "DO_PUSHER_YV1" for f in rep_sys["findings"])

        # Eplan cross-check sample -> detects MISSING_IN_PLC and MISSING_IN_EPLAN
        eplan_xlsx = (settings.SAMPLES_DIR / "eplan_signals_example.xlsx").read_bytes()
        r_ep = client.post(
            f"/api/projects/{pid}/audit/eplan",
            files={"file": ("eplan_signals_example.xlsx", eplan_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_ep.status_code == 200
        rep_ep = r_ep.json()
        cats_ep = {f["category"] for f in rep_ep["findings"]}
        assert "MISSING_IN_PLC" in cats_ep
        assert "MISSING_IN_EPLAN" in cats_ep

        # History endpoint lists all 3 runs
        hist = client.get(f"/api/projects/{pid}/audit/history").json()
        assert len(hist) >= 3
