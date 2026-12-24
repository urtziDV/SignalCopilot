import os
import tempfile

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook

from app.services.resumen_importer import _parse_element_sheets


def test_parse_element_sheets_blocks_and_test_columns():
    wb = Workbook()
    ws = wb.active
    ws.title = "EV"
    ws.append(["EV", "", "ELECTROVÁLVULAS"])
    ws.append(
        [
            "NÚMERO",
            "NOMBRE",
            "DESCRIPCIÓN",
            "TAG",
            "ZONA",
            "PROG. PLC",
            "TEST PROG.",
            "PROG I/O",
            "TEST I/O",
            "PROG. HMI",
            "TEST HMI",
        ]
    )
    ws.append([1, "402QC1", "EV REF", "EV{1}", "1", "PTO", "", "", "TRUE", "", ""])
    ws.append([2, "403QC1", "EV REF 2", "EV{2}", "1", "PTO", "", "", "FALSE", "", "TRUE"])
    # Blank slot must not become an element.
    ws.append([3, "", "", "", "", "", "", "", "", "", ""])

    # Sheet without TEST I/O must produce None for that field, not False.
    mot = wb.create_sheet("MOT")
    mot.append(["MOT", "", "MOTORES"])
    mot.append(
        [
            "NÚMERO",
            "NOMBRE",
            "DESCRIPCIÓN",
            "TAG",
            "ZONA",
            "PROG. PLC",
            "TEST PROG.",
            "PROG. HMI",
            "TEST HMI",
        ]
    )
    mot.append([1, "145M1", "ENTRADA", "MOT{1}", "1", "", "TRUE", "", ""])

    elements, summary = _parse_element_sheets(wb)
    by_key = {(e["source_sheet"], e["element_group"], e["number"]): e for e in elements}
    assert summary["total"] == 3
    assert summary["by_type"] == {"EV": 2, "MOT": 1}
    ev1 = by_key[("EV", "EV", "1")]
    assert ev1["test_io"] is True
    assert ev1["test_prog"] is False
    assert ev1["test_hmi"] is False
    ev2 = by_key[("EV", "EV", "2")]
    assert ev2["test_io"] is False
    assert ev2["test_hmi"] is True
    mot1 = by_key[("MOT", "MOT", "1")]
    assert mot1["test_io"] is None
    assert mot1["test_prog"] is True
    assert mot1["test_hmi"] is False


@pytest.mark.asyncio
async def test_elements_api_progress_and_toggle():
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["SIGNALCOPILOT_DATA_DIR"] = tmpdir
        from app.config import Settings
        from app.db.database import create_engine_and_session, get_db, init_db
        from app.db.models import ElementAsset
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
                project = (await client.post("/api/projects", json={"name": "Elements Test"})).json()
                pid = project["id"]
                async with session_factory() as db:
                    db.add_all(
                        [
                            ElementAsset(
                                project_id=pid,
                                element_type="ZONA",
                                element_group="ZONA",
                                number="1",
                                name="ZONA1",
                                description="ZONA PALETIZADO",
                                hmi_tag="ZONA{1}",
                                zone="1",
                                source_sheet="ZONA",
                                test_io=False,
                                test_prog=False,
                                test_hmi=False,
                            ),
                            ElementAsset(
                                project_id=pid,
                                element_type="EV",
                                element_group="EV",
                                number="1",
                                name="402QC1",
                                description="EV REF",
                                hmi_tag="EV{1}",
                                zone="1",
                                source_sheet="EV",
                                test_io=False,
                                test_prog=False,
                                test_hmi=None,
                            ),
                        ]
                    )
                    await db.commit()

                res = await client.get(f"/api/projects/{pid}/elements")
                assert res.status_code == 200, res.text
                body = res.json()
                assert len(body["elements"]) == 2
                zones = {z["zone"]: z for z in body["zones"]}
                assert zones["1"]["label"] == "ZONA PALETIZADO"
                assert zones["1"]["elements"] == 2
                # ZONA has 3 tests, EV has 2 (test_hmi is None and must not count).
                assert zones["1"]["tests_total"] == 5
                assert zones["1"]["tests_done"] == 0
                assert body["summary"]["tests_total"] == 5

                ev = next(e for e in body["elements"] if e["element_type"] == "EV")
                patched = await client.patch(
                    f"/api/elements/{ev['id']}",
                    json={"test_io": True},
                )
                assert patched.status_code == 200, patched.text
                assert patched.json()["test_io"] is True

                after = (await client.get(f"/api/projects/{pid}/elements")).json()
                assert after["summary"]["tests_done"] == 1
                assert after["summary"]["pct"] == 20.0
        finally:
            app.dependency_overrides.clear()
            await eng.dispose()
