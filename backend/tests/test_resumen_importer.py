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


def test_resumen_ps3_intralogistics_ip_profinet_hidden_drives_and_iolink():
    wb = Workbook()

    ws_net = wb.active
    ws_net.title = "Red Ethernet"
    ws_net.append(["Boca Switch", "NOMBRE", "Dirección IP", "PUERTOS", "N", "Equipo", "Fabricante", "Referencia", "SW", "V", "TAG"])
    ws_net.append(["P2", "PROF2_C1", "-", "-", "-", "CPU1517F- 3 PN/DP", "SIEMENS", "6ES7517-3FP00-0AB0", "TIA PORTAL", "V19", "C1 - 551PLC1"])

    ws_ip = wb.create_sheet("IP PROFINET")
    ws_ip.append(["LISTADO DE IP PROFINET"])
    ws_ip.append(["Tag", "IP1", "IP2", "IP3", "IP4", "IP", "Num", "-", "-", "Existe", "Tipo"])
    ws_ip.append(["551PLC1", 192, 168, 104, 1, "192.168.104.1", 1, "", "", "SI", "PLC"])
    ws_ip.append(["31MS1", 192, 168, 104, 5, "192.168.104.5", 5, "", "", "SI", "MS"])

    ws_campo = wb.create_sheet("Red Campo C1")
    ws_campo.append(["Boca Switch", "NOMBRE", "Dirección IP", "PUERTOS", "N", "Equipo", "Fabricante", "Referencia", "SW", "V", "TAG"])
    ws_campo.append(["P3", "W31SW1_31MS1", "", "", "", "IO LINK MASTER", "PEPPERL+FUCHS", "ICE3-810L-G65L-V1D", "Webserver", "-", "31MS1"])

    ws_in = wb.create_sheet("IN")
    ws_in.append(["IN", "ENTRADAS"])
    ws_in.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O"])
    ws_in.append([1, "I0.0", "10S1", "24VDC OK", "IN_W0", ""])

    ws_out = wb.create_sheet("OUT")
    ws_out.append(["OUT", "SALIDAS"])
    ws_out.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O"])
    ws_out.append([1, "Q0.0", "10K1", "PILOTO MARCHA", "OUT_W0", ""])

    ws_io_intra = wb.create_sheet("IO INTRA")
    ws_io_intra.append(["MAPEO I/O"])
    ws_io_intra.append(["Tag", "Zona", "Byte inicio", "Byte final", "Existe", "Tag IN", "ST IN", "Dir IN", "Tag OUT", "ST OUT", "Dir OUT", "Mapeo DB IN"])
    ws_io_intra.append(["31CMT1", "N1-FCA", "1200", "1204", "SI", "31CMT1_IN", "ST_CMT_OUT", "I1200.0", "31CMT1_OUT", "ST_CMT_IN", "Q1200.0", 'CMT.THIS["31CMT1"].IN:="31CMT1_IN";'])
    ws_io_intra.append(["931ES7", "N1-TRCC", "1000", "1004", "SI", "931ES7_IN", "ST_ES_OUT", "I1000.0", "931ES7_OUT", "ST_ES_IN", "Q1000.0", 'ES.THIS["931ES7"].IN:="931ES7_IN";'])
    ws_io_intra.append(["999OLD", "N1-OLD", "1900", "1904", "NO", "999OLD_IN", "ST_ES_OUT", "I1900.0", "999OLD_OUT", "ST_ES_IN", "Q1900.0", ""])

    ws_det = wb.create_sheet("DETECTORES")
    ws_det.append(["DETECTORES"])
    ws_det.append(["Indice", "Nombre", "Zona", "Tipo", "Control", "Tipo control", "Pos control", "NIVEL ALTO", "Mapeo DB"])
    ws_det.append([1, "31CMT1DE3", "N1-FCA", "DE", "31CMT1", "CMT", "DET3", "TRUE", 'FC_DET_INTRA_INDEX_v1(DET:=CMT.THIS["31CMT1"].IN.ESTADO_IN3, X:=1)'])
    ws_det.append([2, "931ES7DE1", "N1-TRCC", "DE", "931ES7", "ES", "P1", "FALSE", ""])

    ws_mot = wb.create_sheet("MOTORES")
    ws_mot.append(["MOTORES"])
    ws_mot.append(["Indice", "Nombre", "Posición", "Tipo", "Control", "Tipo control", "Pos control", "Tipo motor"])
    ws_mot.append([1, "31CYX5TR1", "N1-FCA", "TR", "31CYX5", "CYX", "MDR1", "TIPO_CYX_TR_ELEVACION"])

    ws_drv_hidden = wb.create_sheet("Servos SIEMENS")
    ws_drv_hidden.sheet_state = "hidden"
    ws_drv_hidden.append(["TAG", "Modelo Driver", "Referencia Driver", "Descripcion"])
    ws_drv_hidden.append(["43M1", "V90", "6SL3210-5FB10", "Template hidden"])

    buf = io.BytesIO()
    wb.save(buf)
    content = buf.getvalue()

    assert is_resumen_workbook(content) is True

    parsed_with = parse_resumen_workbook("PS3_TEST_RESUMEN.xlsm", content, include_intralogistics=True, include_io_intra=False)
    assert parsed_with["plc_detected"] is not None
    assert parsed_with["plc_detected"]["host"] == "192.168.104.1"
    assert parsed_with["plc_detected"]["vendor"] == "siemens"
    assert parsed_with["drives_detected"] == []
    assert len(parsed_with["iolink_masters"]) == 1
    assert parsed_with["iolink_masters"][0]["tag"] == "31MS1"
    assert parsed_with["iolink_masters"][0]["ip"] == "192.168.104.5"
    assert parsed_with["elements_summary"]["detectores"] == 2
    assert parsed_with["elements_summary"]["motores_intra"] == 1
    assert parsed_with["elements_summary"]["io_intra"] == 2
    assert parsed_with["total_signals"] == 5
    assert parsed_with["iolink_enriched"] == 1
    assert parsed_with["conveylinx_enriched"] == 2

    by_tag = {s["tag"]: s for s in parsed_with["signals"]}
    assert by_tag["31CMT1DE3"]["io_type"] == "DI"
    assert by_tag["31CMT1DE3"]["address"] == 'CMT.THIS["31CMT1"].IN.ESTADO_IN3'
    assert by_tag["31CMT1DE3"]["cabinet"] == "N1-FCA"
    assert by_tag["31CMT1DE3"]["bus_type"] == "CONVEYLINX"
    assert by_tag["31CMT1DE3"]["bus_master"] == "31CMT1 (I1200.0)"
    assert by_tag["931ES7DE1"]["bus_type"] == "IOLINK"
    assert by_tag["931ES7DE1"]["normal_state"] == "NC"
    assert by_tag["931ES7DE1"]["bus_master"] == "931ES7 (I1000.0)"
    assert by_tag["31CYX5TR1"]["io_type"] == "DO"
    assert by_tag["31CYX5TR1"]["bus_type"] == "CONVEYLINX"
    assert by_tag["31CYX5TR1"]["address"] == "31CYX5.MDR1"

    parsed_io_intra = parse_resumen_workbook("PS3_TEST_RESUMEN.xlsm", content, include_intralogistics=True, include_io_intra=True)
    assert parsed_io_intra["total_signals"] == 9
    intra_by_tag = {s["tag"]: s for s in parsed_io_intra["signals"]}
    assert intra_by_tag["31CMT1_IN"]["bus_type"] == "CONVEYLINX"
    assert intra_by_tag["31CMT1_IN"]["address"] == "%I1200.0"
    assert intra_by_tag["931ES7_OUT"]["bus_type"] == "IOLINK"
    assert intra_by_tag["931ES7_OUT"]["address"] == "%Q1000.0"
    assert "999OLD_IN" not in intra_by_tag

    parsed_without = parse_resumen_workbook("PS3_TEST_RESUMEN.xlsm", content, include_intralogistics=False, include_io_intra=False)
    assert parsed_without["total_signals"] == 2
    assert parsed_without["elements_summary"]["detectores"] == 2
    assert parsed_without["elements_summary"]["motores_intra"] == 1
    assert parsed_without["elements_summary"]["io_intra"] == 2


def test_resumen_network_vfds_merged_cells_and_servo_ip_backfill():
    wb = Workbook()

    ws_net = wb.active
    ws_net.title = "Red Ethernet"
    ws_net.append(["Boca Switch", "NOMBRE", "Dirección IP", "PUERTOS", "N", "Equipo", "Fabricante", "Referencia", "SW", "V", "TAG"])
    ws_net.append(["", "PROF316A1", "10.61.0.51", "", 51, "SERVODRIVER S200", "SIEMENS", "6SL5510-1BE10-4AF0", "", "", "316A1"])
    ws_net.append(["P5", "PROF5", "10.61.0.71", "", 71, "Variadores Motec", "LENZE", "I55 AM175F0ADA001LS", "", "", "400A1"])
    ws_net.append(["", "PROF5A", "10.61.0.72", "", 72, "", "", "I55 AM211F0ADA001LS", "", "", "401A1"])
    ws_net.append(["", "", "", "", "", "RANGO DIRECCIONES IP"])
    ws_net.append(["192.168.101.71", "192.168.101.99", "VARIADORES"])

    ws_in = wb.create_sheet("IN")
    ws_in.append(["IN", "ENTRADAS"])
    ws_in.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O"])
    ws_in.append([1, "I0.0", "10S1", "MARCHA", "IN_W0", ""])

    ws_out = wb.create_sheet("OUT")
    ws_out.append(["OUT", "SALIDAS"])
    ws_out.append(["NÚMERO", "DIRECCIÓN", "NOMBRE", "DESCRIPCION", "PROG. PLC", "TEST I/O"])
    ws_out.append([1, "Q0.0", "10K1", "PILOTO", "OUT_W0", ""])

    ws_srv = wb.create_sheet("Servos SIEMENS")
    ws_srv.append(["TAG", "Descripcion", "Fabricante", "Modelo Driver", "Referencia Driver"])
    ws_srv.append(["316M1", "SERVO GARRA", "SIEMENS", "S200", "6SL5510-1BE10-4AF0"])

    ws_mot = wb.create_sheet("MOT")
    ws_mot.append(["MOT", "MOTORES DE LA INSTALACIÓN"])
    ws_mot.append(["NÚMERO", "NOMBRE", "DESCRIPCIÓN", "TAG", "ZONA", "PD/VAR"])
    ws_mot.append([1, "400M1", "CARRO RODILLOS", "MOT{1}", "1", "VAR"])
    ws_mot.append([2, "401M1", "CARRO TRASLACION", "MOT{2}", "1", "VAR"])

    buf = io.BytesIO()
    wb.save(buf)
    parsed = parse_resumen_workbook("NET_DRIVES.xlsm", buf.getvalue())

    drives = parsed["drives_detected"]
    assert len(drives) == 3  # 1 servo (backfilled IP, NOT duplicated) + 2 VFDs
    by_tag = {d["tag"]: d for d in drives}
    assert by_tag["316M1"]["ip_address"] == "10.61.0.51"
    assert by_tag["400A1"]["drive_category"] == "vfd"
    assert by_tag["400A1"]["vendor"] == "lenze"
    assert by_tag["400A1"]["model"] == "Motec"
    assert by_tag["400A1"]["ip_address"] == "10.61.0.71"
    assert "CARRO RODILLOS" in by_tag["400A1"]["name"]
    assert by_tag["401A1"]["ip_address"] == "10.61.0.72"
    assert "CARRO TRASLACION" in by_tag["401A1"]["name"]


def test_safety_detection_and_fdo_lockout():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services.importer import infer_is_safety

    assert infer_is_safety("IN001_59S1", "SETA EMERGENCIA PTA", "F-DI 8x24VDC") is True
    assert infer_is_safety("OUT001_FDO1", "CORTE STO MOTOR", "6ES7136-6DB00") is True
    assert infer_is_safety("IN010_B1", "FOTOCELULA ENTRADA", "DI16x24VDC") is False
    assert infer_is_safety("OUT010_K1", "PILOTO VERDE MARCHA", "DQ16x24VDC") is False

    with TestClient(app) as client:
        proj = client.post("/api/projects", json={"name": "Safety Lockout Test"}).json()
        pid = proj["id"]
        sig = client.post(
            f"/api/projects/{pid}/signals",
            json={
                "tag": "FDO_STO_01",
                "address": "%Q100.0",
                "io_type": "DO",
                "description": "Salida F-DO seguridad STO",
                "is_safety": True,
            },
        ).json()
        assert sig["is_safety"] is True

        r_pulse = client.post(f"/api/projects/{pid}/do/{sig['id']}/pulse", json={"duration_sec": 1.0})
        assert r_pulse.status_code == 403
        assert "F-DO" in r_pulse.json()["detail"]

        r_hold = client.post(f"/api/projects/{pid}/do/{sig['id']}/hold", json={"client_id": "test"})
        assert r_hold.status_code == 403

        client.delete(f"/api/projects/{pid}")


_ENV_RESUMEN_PATH = os.environ.get("SIGNALCOPILOT_TEST_RESUMEN_PATH", "").strip()
REAL_RESUMEN_PATH = Path(_ENV_RESUMEN_PATH) if _ENV_RESUMEN_PATH else None


@pytest.mark.skipif(
    REAL_RESUMEN_PATH is None or not REAL_RESUMEN_PATH.exists(),
    reason="Set SIGNALCOPILOT_TEST_RESUMEN_PATH to run against a real RESUMEN.xlsm workbook",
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
