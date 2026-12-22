from pathlib import Path

from app.config import settings
from app.db.database import create_engine_and_session, init_db
from app.db.models import PLCConnection, Project, Signal
from app.services.importer import commit_import, preview_import
from sqlalchemy import select


def test_preview_tia_portal_csv():
    sample = settings.SAMPLES_DIR / "tia_portal_tags_example.csv"
    preview = preview_import(sample.name, sample.read_bytes())
    assert preview["detected_profile"] == "tia_portal"
    assert preview["detected_vendor"] == "siemens"
    assert preview["total_rows"] >= 12
    assert preview["suggested_mapping"]["tag"] == "Name"
    assert preview["suggested_mapping"]["address"] == "Logical Address"
    parsed_by_tag = {p["tag"]: p for p in preview["parsed_preview"]}
    assert parsed_by_tag["DI_EStop_Line01"]["normal_state"] == "NC"
    assert parsed_by_tag["AI_Pressure_Main"]["io_type"] == "AI"
    assert parsed_by_tag["AO_VFD_SpeedRef"]["io_type"] == "AO"


def test_preview_sysmac_csv():
    sample = settings.SAMPLES_DIR / "sysmac_studio_io_example.csv"
    preview = preview_import(sample.name, sample.read_bytes())
    assert preview["detected_profile"] == "sysmac_studio"
    assert preview["detected_vendor"] == "omron"
    assert preview["suggested_mapping"]["tag"] == "Name"
    parsed_by_tag = {p["tag"]: p for p in preview["parsed_preview"]}
    assert parsed_by_tag["AI_FLOW_COOL"]["raw_max"] == 8000.0
    assert parsed_by_tag["DO_CONVEYOR_KM1"]["io_type"] == "DO"


async def test_commit_eplan_xlsx(tmp_path: Path):
    sample = settings.SAMPLES_DIR / "eplan_signals_example.xlsx"
    preview = preview_import(sample.name, sample.read_bytes())
    assert preview["detected_profile"] == "eplan"
    assert preview["suggested_mapping"]["cabinet"] == "Armario"
    assert preview["suggested_mapping"]["wire_number"] == "Hilo"

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'imp.db').as_posix()}"
    eng, session_factory = create_engine_and_session(db_url)
    await init_db(eng)
    async with session_factory() as db:
        proj = Project(name="Import Test")
        db.add(proj)
        await db.flush()
        db.add(PLCConnection(project_id=proj.id, driver_type="mock", vendor="siemens"))
        await db.commit()

        result = await commit_import(
            db=db,
            project_id=proj.id,
            filename=sample.name,
            content=sample.read_bytes(),
            mapping=preview["suggested_mapping"],
            vendor="siemens",
            mode="replace",
        )
        assert result["imported"] >= 10
        assert result["total_project_signals"] == result["imported"]

        rows = (await db.execute(select(Signal).where(Signal.project_id == proj.id))).scalars().all()
        by_tag = {s.tag: s for s in rows}
        assert by_tag["AI_Press_Hyd"].eng_max == 250.0
        assert by_tag["AI_Press_Hyd"].eng_unit == "bar"
        assert by_tag["DI_EStop_Panel"].normal_state == "NC"
    await eng.dispose()


def test_preview_see_electrical_csv():
    sample = settings.SAMPLES_DIR / "see_electrical_io_example.csv"
    preview = preview_import(sample.name, sample.read_bytes())
    assert preview["detected_profile"] == "see_electrical"
    assert preview["detected_vendor"] == "siemens"
    assert preview["suggested_mapping"]["tag"] == "Mnemónico"
    assert preview["suggested_mapping"]["cabinet"] == "Localización"
    assert preview["suggested_mapping"]["module"] == "Tarjeta PLC"
    assert preview["suggested_mapping"]["channel"] == "Borna PLC"
    assert preview["suggested_mapping"]["wire_number"] == "Equipotencial"
    by_tag = {p["tag"]: p for p in preview["parsed_preview"]}
    assert by_tag["DI_Photo_BoxIn"]["bus_type"] == "ASI"
    assert by_tag["DI_Photo_BoxIn"]["bus_node_address"] == "3A"
    assert by_tag["DO_Conv01_Run"]["io_type"] == "DO"
    assert by_tag["AI_PT_MainAir"]["bus_type"] == "IOLINK"
