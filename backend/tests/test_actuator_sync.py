import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient

from app.db.models import Signal
from app.services.actuator_sync import detect_actuators_from_signals


def _sig(
    id_: int,
    io_type: str,
    tag: str,
    address: str,
    description: str,
    wire_number: str = "",
    module: str = "",
) -> Signal:
    return Signal(
        id=id_,
        project_id=1,
        tag=tag,
        address=address,
        io_type=io_type,
        data_type="BOOL",
        description=description,
        wire_number=wire_number,
        module=module,
        normal_state="NO",
        plc_vendor="siemens",
        bus_type="HARDWIRED",
    )


def test_detect_juno_style_actuators_and_ignore_doors():
    signals = [
        # Safety doors & contactors (must NOT be detected)
        _sig(1, "DO", "OUT017_845K1", "%Q1057.0", "CERRAR PTA CORREDERA", "845K1", "815A1"),
        _sig(2, "DO", "OUT018_845K2", "%Q1057.1", "ABRIR PTA CORREDERA", "845K2", "815A1"),
        _sig(3, "DO", "OUT022_845KM6", "%Q1057.5", "DESHABILITAR SUBIR/BAJAR BOBINA", "845KM6", "815A1"),
        _sig(4, "DO", "OUT047_272B1", "%Q1020.4", "CERRAR PTA ACC ZONA ENF", "272B1", "272DSP1"),
        # 43QC1 double-acting + 2 sensors
        _sig(10, "DO", "OUT061_43QC1", "%Q1218.0", "SUBIR(+) CIL TOPE TRA2398", "43QC1", "42DS1"),
        _sig(11, "DO", "OUT062_43QC1", "%Q1218.1", "BAJAR(-) CIL TOPE TRA2398", "43QC1", "42DS1"),
        _sig(12, "DI", "IN075_43BM5", "%I1218.4", "DET TOPE TRA2398 ARRIBA(+)", "43BM5", "42DS1"),
        _sig(13, "DI", "IN076_43BM6", "%I1218.5", "DET TOPE TRA2398 ABAJO(-)", "43BM6", "42DS1"),
        # 51QC2 double-acting + fuzzy typo sensor DESIADOR TRA241
        _sig(20, "DO", "OUT073_51QC2", "%Q1222.2", "AVANZAR(+) CIL. DESVIADOR TRA2401", "51QC2", "50DS1"),
        _sig(21, "DO", "OUT074_51QC2", "%Q1222.3", "RETROCEDER(-) CIL. DESVIADOR TRA2401", "51QC2", "50DS1"),
        _sig(22, "DI", "IN097_51BM7", "%I1222.6", "DET DESIADOR TRA241 FUERA(+)", "51BM7", "50DS1"),
        _sig(23, "DI", "IN098_51BM8", "%I1222.7", "DET DESVIADOR TRA2401 DENTRO(-)", "51BM8", "50DS1"),
        # 55QB1 coil-only
        _sig(30, "DO", "OUT077_55QB1", "%Q1224.0", "VALV ESCAPE REGUL EN VACIO", "55QB1", "54DS1"),
        _sig(31, "DO", "OUT078_55QB1", "%Q1224.1", "VALV ESCAPE REGUL EN CARGA", "55QB1", "54DS1"),
        # 55QC2 inverted (+) BAJAR / (-) SUBIR + adjacent 56BM1/56BM3 + unrelated mid sensor 56BM2
        _sig(40, "DO", "OUT079_55QC2", "%Q1224.2", "BAJAR(+) CIL ELEVA PAL", "55QC2", "54DS1"),
        _sig(41, "DO", "OUT080_55QC2", "%Q1224.3", "SUBIR(-) CIL ELEVA PAL", "55QC2", "54DS1"),
        _sig(42, "DO", "OUT081_55QC3", "%Q1224.4", "RETROCESO(-) CIL SUJ PAL", "55QC3", "54DS1"),
        _sig(43, "DO", "OUT082_55QC3", "%Q1224.5", "AVANCE(+) CIL SUJ PAL", "55QC3", "54DS1"),
        _sig(44, "DI", "IN105_56BM1", "%I1225.0", "DET ALIMENTA PAL ARRIBA(-)", "56BM1", "54DS1"),
        _sig(45, "DI", "IN106_56BM2", "%I1225.1", "DET ALIMENTA PAL EN TOMA", "56BM2", "54DS1"),
        _sig(46, "DI", "IN107_56BM3", "%I1225.2", "DET ALIMENTA PAL ABAJO(+)", "56BM3", "54DS1"),
        # 402X1/402X2 + single retracted sensor 402BM2
        _sig(50, "DO", "OUT109_402X1", "%Q3021.0", "CIL REFERENCIADOR TRA2394 ADELANTE (+)", "402X1", "OUT_W6"),
        _sig(51, "DO", "OUT110_402X2", "%Q3021.1", "CIL REFERENCIADOR TRA2394 ATRAS (-)", "402X2", "OUT_W6"),
        _sig(52, "DI", "IN148_402BM2", "%I3021.1", "DET REFERENCIADOR TRA2394 ATRAS (-)", "402BM2", "IN_W9"),
    ]

    found = detect_actuators_from_signals(signals)
    by_do = {a["do_extend_id"]: a for a in found}

    # No doors/contactors
    for forbidden in (1, 2, 3, 4):
        assert forbidden not in by_do

    assert len(found) == 6

    a43 = by_do[10]
    assert a43["actuator_type"] == "cylinder_double"
    assert a43["do_retract_id"] == 11
    assert a43["di_extended_id"] == 12
    assert a43["di_retracted_id"] == 13

    a51 = by_do[20]
    assert a51["do_retract_id"] == 21
    assert a51["di_extended_id"] == 22
    assert a51["di_retracted_id"] == 23

    a55qb = by_do[31]  # CARGA = extend
    assert a55qb["do_retract_id"] == 30
    assert a55qb["di_extended_id"] is None
    assert a55qb["di_retracted_id"] is None

    a55qc2 = by_do[40]  # BAJAR(+) = extend
    assert a55qc2["do_retract_id"] == 41
    assert a55qc2["di_extended_id"] == 46  # 56BM3 ABAJO(+)
    assert a55qc2["di_retracted_id"] == 44  # 56BM1 ARRIBA(-)

    a55qc3 = by_do[43]  # AVANCE(+) = extend
    assert a55qc3["do_retract_id"] == 42
    assert a55qc3["di_retracted_id"] is None  # must NOT grab 56BM2
    assert a55qc3["di_extended_id"] is None

    a402 = by_do[50]
    assert a402["do_retract_id"] == 51
    assert a402["di_retracted_id"] == 52
    assert a402["di_extended_id"] is None


def test_detect_demo_style_actuators():
    signals = [
        _sig(1, "DO", "DO_Cyl01_Extend", "%Q0.1", "Electroválvula avance cilindro empujador 01"),
        _sig(2, "DO", "DO_Stopper_Open", "%Q0.2", "Electroválvula tope neumático cajas"),
        _sig(3, "DI", "DI_Cyl01_Retracted", "%I1.0", "Final de carrera cilindro empujador 01 retraído"),
        _sig(4, "DI", "DI_Cyl01_Extended", "%I1.1", "Final de carrera cilindro empujador 01 avanzado"),
        _sig(5, "DO", "DO_Beacon_Green", "%Q0.3", "Baliza verde"),
    ]
    found = detect_actuators_from_signals(signals)
    assert len(found) == 2
    by_do = {a["do_extend_id"]: a for a in found}
    assert by_do[1]["di_retracted_id"] == 3
    assert by_do[1]["di_extended_id"] == 4
    assert by_do[2]["di_retracted_id"] is None
    assert 5 not in by_do


@pytest.mark.asyncio
async def test_actuators_sync_endpoint_idempotent():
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
                demo = (await client.post("/api/projects/demo")).json()
                pid = demo["id"]

                # First sync adds Stopper (Cyl01 already exists in demo seed)
                res1 = await client.post(f"/api/projects/{pid}/diagnostics/actuators/sync")
                assert res1.status_code == 200
                d1 = res1.json()
                assert d1["total"] >= 2
                # Enriched fields present
                first = d1["actuators"][0]
                assert "do_extend_address" in first
                assert "do_extend_desc" in first
                assert "di_retracted_address" in first

                # Second sync is strictly idempotent
                res2 = await client.post(f"/api/projects/{pid}/diagnostics/actuators/sync")
                assert res2.status_code == 200
                d2 = res2.json()
                assert d2["added"] == 0
                assert d2["total"] == d1["total"]

                # PATCH timeout_sec works up to 60s and rejects out-of-range
                act_id = first["id"]
                p_ok = await client.patch(
                    f"/api/projects/{pid}/diagnostics/actuators/{act_id}",
                    json={"timeout_sec": 15.0},
                )
                assert p_ok.status_code == 200
                assert p_ok.json()["timeout_sec"] == 15.0

                p_low = await client.patch(
                    f"/api/projects/{pid}/diagnostics/actuators/{act_id}",
                    json={"timeout_sec": 0.1},
                )
                assert p_low.status_code == 422

                p_high = await client.patch(
                    f"/api/projects/{pid}/diagnostics/actuators/{act_id}",
                    json={"timeout_sec": 120.0},
                )
                assert p_high.status_code == 422
        finally:
            from app.drivers.registry import registry

            await registry.shutdown_all()
            app.dependency_overrides.clear()
            await eng.dispose()
