from fastapi.testclient import TestClient

from app.config import settings
from app.drivers.rockwell_logix_driver import RockwellLogixDriver
from app.main import app
from app.services.analog_scaling import default_raw_max
from app.services.drives import evaluate_drive_sizing
from app.services.importer import preview_import


def test_rockwell_scaling_and_csv_preview():
    assert default_raw_max("rockwell") == 16383.0

    sample = settings.SAMPLES_DIR / "rockwell_studio5000_example.csv"
    prev = preview_import(sample.name, sample.read_bytes())
    assert prev["detected_profile"] == "studio_5000"
    assert prev["detected_vendor"] == "rockwell"
    by_tag = {p["tag"]: p for p in prev["parsed_preview"]}
    assert by_tag["DI_EStop_Main"]["address"] == "Local:1:I.Data.0"
    assert by_tag["DI_EStop_Main"]["normal_state"] == "NC"
    assert by_tag["DO_Conveyor_Run"]["io_type"] == "DO"
    assert by_tag["AI_AirPressure"]["io_type"] == "AI"
    assert by_tag["AO_VFD_Speed"]["io_type"] == "AO"


async def test_rockwell_driver_offline_graceful():
    drv = RockwellLogixDriver("127.0.0.1", slot=0, port=49995)
    await drv.connect()
    assert drv.is_connected() is False
    assert drv.health().driver_type == "rockwell_logix"


def test_drive_sizing_calculator():
    ok = evaluate_drive_sizing(
        motor_power_kw=0.75,
        rated_torque_nm=2.4,
        peak_torque_nm=7.2,
        rated_rpm=3000,
        motor_inertia_kgcm2=1.0,
        load_inertia_kgcm2=40.0,
        gear_ratio=5.0,
        load_torque_nm=2.0,
        accel_time_sec=0.5,
        vertical_axis=False,
    )
    assert ok["inertia_ratio"] == 1.6
    assert ok["inertia_status"] == "OK"
    assert ok["overall_status"] == "OK"

    bad = evaluate_drive_sizing(
        motor_power_kw=0.75,
        rated_torque_nm=2.4,
        peak_torque_nm=7.2,
        rated_rpm=3000,
        motor_inertia_kgcm2=0.5,
        load_inertia_kgcm2=60.0,
        gear_ratio=2.0,
        load_torque_nm=5.0,
        accel_time_sec=0.15,
        vertical_axis=True,
    )
    assert bad["inertia_ratio"] > 10.0
    assert bad["inertia_status"] == "CRITICAL"
    assert bad["regen_brake_recommended"] is True
    assert bad["recommended_min_gear_ratio"] > 4.0


def test_rockwell_l5x_audit_and_drives_api():
    with TestClient(app) as client:
        demo = client.post("/api/projects/demo").json()
        pid = demo["id"]

        # Rockwell .L5X audit detects DOUBLE_COIL on DO_Cyl01_Extend
        l5x = (settings.SAMPLES_DIR / "rockwell_sample.L5X").read_bytes()
        rep = client.post(
            f"/api/projects/{pid}/audit/xml",
            files={"file": ("rockwell_sample.L5X", l5x, "application/xml")},
        ).json()
        assert rep["source_type"] == "rockwell_l5x"
        assert any(f["category"] == "DOUBLE_COIL" and f["tag"] == "DO_Cyl01_Extend" for f in rep["findings"])
        assert any(f["category"] == "UNDECLARED_TAG" and f["tag"] == "DI_Guard_Extra" for f in rep["findings"])

        # Seeded drives exist
        drives = client.get(f"/api/projects/{pid}/drives").json()
        assert len(drives) >= 4
        vendors = {d["vendor"] for d in drives}
        assert {"siemens", "omron", "lenze"}.issubset(vendors)

        # Create, update checklist, and delete drive
        created = client.post(
            f"/api/projects/{pid}/drives",
            json={
                "tag": "999M1",
                "name": "Test Servo",
                "drive_category": "servo",
                "vendor": "siemens",
                "model": "S210",
            },
        ).json()
        upd = client.patch(
            f"/api/drives/{created['id']}",
            json={"checklist": {"pwr": True, "sto": True}, "commissioning_status": "WIRING_OK"},
        ).json()
        assert upd["checklist"]["sto"] is True
        assert upd["commissioning_status"] == "WIRING_OK"
        assert client.delete(f"/api/drives/{created['id']}").status_code == 204

        # Playbooks for all 5 families
        for cat, ven in (("servo", "siemens"), ("servo", "omron"), ("vfd", "siemens"), ("vfd", "omron"), ("vfd", "lenze")):
            pb = client.get("/api/drives/playbook", params={"category": cat, "vendor": ven}).json()
            assert len(pb["wiring_steps"]) >= 4
            assert len(pb["autotune_steps"]) >= 4

        # Fault lookup
        f_siemens = client.get("/api/drives/faults", params={"q": "F07900"}).json()
        assert len(f_siemens) == 1
        f_omron = client.get("/api/drives/faults", params={"vendor": "omron", "q": "16.0"}).json()
        assert len(f_omron) == 1
        f_lenze = client.get("/api/drives/faults", params={"vendor": "lenze"}).json()
        assert len(f_lenze) >= 4
