import io
import os
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app.db.database import create_engine_and_session, init_db
from app.db.models import PLCConnection, Project, Signal
from app.services.resumen_importer import (
    commit_resumen_import,
    is_resumen_workbook,
    parse_resumen_workbook,
)


def _build_synthetic_resumen() -> bytes:
    wb = Workbook()

    ws_net = wb.active
    ws_net.title = "Red Ethernet"
    ws_net.append(["Boca", "NOMBRE", "IP", "PUERTOS", "N", "Equipo", "Fabricante", "Referencia", "SW", "V", "TAG"])
    ws_net.append(["P3", "PROF3", "10.61.0.3", "", 2, "PASARELA ASI", "BIHL-WIEDEMANN", "BWU3953", "", "", "806A1"])
    ws_net.append(["P4", "PROF4", "10.61.0.1", "", "", "PLC CPU ET200SP", "SIEMENS", "6ES7512", "", "", "550A1"])

    ws_in = wb.create_sheet("IN")
    ws_in.append(["IN", "ENTRADAS"])
    ws_in.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O"])
    ws_in.append(["1 - 256", "", "", "", "IN_W0"])
    ws_in.append([1, "I1051.0", "EDM", "EDM EMERGENCIAS", "IN_W0", "TRUE"])
    ws_in.append([2, "I1051.4", "815A1-I5", "LIBRE", "IN_W0", ""])
    ws_in.append([3, "I1018.0", "59S1", "SETA EMERGENCIA PTA", "IN_W0", ""])

    ws_out = wb.create_sheet("OUT")
    ws_out.append(["OUT", "SALIDAS"])
    ws_out.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O"])
    ws_out.append([1, "Q1053.0", "38G1", "RST PROTECC 24VDC", "OUT_W0", ""])
    ws_out.append([2, "Q1053.1", "841K2", "LIBRE", "OUT_W0", ""])

    ws_a5 = wb.create_sheet("IO ASI-5")
    ws_a5.append(["Name", "Path", "Data Type", "Logical Address", "Comment"])
    ws_a5.append(["1-001 815A1 EDM EDM EMERGENCIAS", "806A1", "Bool", "%I1051.0", "815A1"])

    ws_a3 = wb.create_sheet("IO ASI-3")
    ws_a3.append(["Name", "Path", "Data Type", "Logical Address", "Comment"])
    ws_a3.append(["1-1 I0 59S1 SETA EMERG", "806A1", "Bool", "%I1018.0", "59S1"])

    ws_ev = wb.create_sheet("EV")
    ws_ev.append(["EV"])
    ws_ev.append(["NÚMERO", "NOMBRE", "DESCRIPCIÓN", "TAG"])
    ws_ev.append([1, "402QC1", "EV CILINDRO", "EV{1}"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def test_synthetic_resumen_import(tmp_path: Path):
    content = _build_synthetic_resumen()
    assert is_resumen_workbook(content) is True

    parsed = parse_resumen_workbook("PS9999_RESUMEN.xlsm", content, include_spares=False)
    assert parsed["plc_detected"]["host"] == "10.61.0.1"
    assert parsed["plc_detected"]["vendor"] == "siemens"
    assert parsed["in_count"] == 2
    assert parsed["out_count"] == 1
    assert parsed["spares_skipped"] == 2
    assert parsed["asi_enriched"] == 2
    assert parsed["elements_summary"]["ev"] == 1

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'res.db').as_posix()}"
    eng, session_factory = create_engine_and_session(db_url)
    await init_db(eng)
    async with session_factory() as db:
        proj = Project(name="Resumen Test")
        db.add(proj)
        await db.flush()
        db.add(PLCConnection(project_id=proj.id, driver_type="mock", vendor="siemens", host="127.0.0.1"))
        await db.commit()

        res = await commit_resumen_import(
            db, proj.id, "PS9999_RESUMEN.xlsm", content, include_spares=False, import_test_status=True
        )
        assert res["imported"] == 3
        conn = (await db.execute(select(PLCConnection).where(PLCConnection.project_id == proj.id))).scalars().first()
        assert conn.host == "10.61.0.1"

        sigs = (await db.execute(select(Signal).where(Signal.project_id == proj.id))).scalars().all()
        by_tag = {s.tag: s for s in sigs}
        assert by_tag["IN001_EDM"].bus_type == "ASI"
        assert by_tag["IN001_EDM"].bus_node_address == "1-001"
        assert by_tag["IN001_EDM"].normal_state == "NC"
        assert by_tag["IN001_EDM"].check_status == "OK"
        assert by_tag["IN003_59S1"].bus_node_address == "1-1"
    await eng.dispose()


def test_resumen_fieldbus_omron_nc_and_gateway_dedup():
    wb = Workbook()

    ws_net = wb.active
    ws_net.title = "Red Ethernet"
    ws_net.append(["Boca", "NOMBRE", "IP", "PUERTOS", "N", "Equipo", "Fabricante", "Referencia", "SW", "V", "TAG"])
    ws_net.append(["P1", "PROF1", "192.168.101.1", "", "", "PLC", "OMRON", "NX102-9000", "", "", "396A1"])
    ws_net.append(["P2", "PROF2", "192.168.101.2", "", "", "PASARELA ASI", "BIHL-WIEDEMANN", "BWU3953", "", "", "806A1"])
    ws_net.append(["P3", "PROF3", "", "", "", "PASARELA ASI", "BIHL-WIEDEMANN", "BWU3953", "", "", "806A1"])

    ws_in = wb.create_sheet("IN")
    ws_in.append(["IN", "ENTRADAS"])
    ws_in.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O", "TEST PROG.", "PROG. HMI", "NIVEL", "MAPEO IN SIEMENS", "MAPEO IN OMRON"])
    ws_in.append([1, "I0.0", "230R1", "RESISTENCIA FRENADO OK", "IN_W0", "", "", "", "", "", "FC_DET_INDEX[1](TRUE,P_First_Run, IN_NODO0_0,1);"])
    ws_in.append([2, "I0.1", "226Q1", "DIS CARRO OK", "IN_W0", "", "", "", "", "", "FC_DET_INDEX[2](TRUE,P_First_Run, IN_NODO0_1,2);"])
    ws_in.append([3, "I1000.0", "FB1", "EMERGENCIAS", "IN_W0", "", "", "", "", "", ""])
    ws_in.append([4, "I0.2", "SP1", "RESERVA", "IN_W0", "", "", "", "", "", ""])

    ws_out = wb.create_sheet("OUT")
    ws_out.append(["OUT", "SALIDAS"])
    ws_out.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O", "TEST PROG.", "PROG. HMI", "TEST HMI", "MAPEO OUT SIEMENS", "MAPEO OUT OMRON"])
    ws_out.append([1, "Q0.0", "439S1", "MARCHA GENERAL", "OUT_W0", "", "", "", "", "", "OUT_NODO0_0:= PLC.OUT[1];"])

    ws_fb = wb.create_sheet("IO ASI FIELDBUS")
    ws_fb.append(["Name", "Path", "Data Type", "Logical Address", "Comment"])
    ws_fb.append(["Fieldbus bit output: EMERGENCIAS", "806A1", "Bool", "%I1000.0", "EMERGENCIAS"])

    buf = io.BytesIO()
    wb.save(buf)
    parsed = parse_resumen_workbook("OMRON_RESUMEN.xlsm", buf.getvalue(), include_spares=False)

    assert len(parsed["asi_gateways"]) == 1
    assert parsed["asi_gateways"][0]["ip"] == "192.168.101.2"
    assert parsed["spares_skipped"] == 1
    assert parsed["asi_enriched"] == 1

    by_tag = {s["tag"]: s for s in parsed["signals"]}
    assert by_tag["IN001_230R1"]["normal_state"] == "NO"
    assert by_tag["IN001_230R1"]["address"] == "IN_NODO0_0"
    assert by_tag["IN002_226Q1"]["normal_state"] == "NC"
    assert by_tag["IN002_226Q1"]["address"] == "IN_NODO0_1"
    assert by_tag["IN003_FB1"]["bus_type"] == "ASI"
    assert by_tag["IN003_FB1"]["bus_node_address"] == "FIELDBUS"
    assert by_tag["OUT001_439S1"]["address"] == "OUT_NODO0_0"


_ENV_RESUMEN_PATH = os.environ.get("SIGNALPILOT_TEST_RESUMEN_PATH", "").strip()
REAL_RESUMEN_PATH = Path(_ENV_RESUMEN_PATH) if _ENV_RESUMEN_PATH else None


@pytest.mark.skipif(
    REAL_RESUMEN_PATH is None or not REAL_RESUMEN_PATH.exists(),
    reason="Set SIGNALPILOT_TEST_RESUMEN_PATH to run against a real RESUMEN.xlsm workbook",
)
async def test_real_resumen_readonly(tmp_path: Path):
    assert REAL_RESUMEN_PATH is not None
    content = REAL_RESUMEN_PATH.read_bytes()
    assert is_resumen_workbook(content) is True

    parsed = parse_resumen_workbook(REAL_RESUMEN_PATH.name, content, include_spares=False)
    assert parsed["plc_detected"] is not None
    assert parsed["in_count"] > 0
    assert parsed["out_count"] > 0

    db_url = f"sqlite+aiosqlite:///{(tmp_path / 'real_res.db').as_posix()}"
    eng, session_factory = create_engine_and_session(db_url)
    await init_db(eng)
    async with session_factory() as db:
        proj = Project(name="Real Resumen Test")
        db.add(proj)
        await db.flush()
        db.add(PLCConnection(project_id=proj.id, driver_type="mock", vendor="siemens"))
        await db.commit()

        res = await commit_resumen_import(db, proj.id, REAL_RESUMEN_PATH.name, content, include_spares=False)
        assert res["total_project_signals"] == parsed["total_signals"]
        assert res["imported"] == parsed["total_signals"]
    await eng.dispose()
