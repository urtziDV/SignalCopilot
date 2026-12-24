import io

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.main import app


def _build_schematic_with_module_and_servo() -> bytes:
    writer = PdfWriter()
    for _ in range(4):
        writer.add_blank_page(width=842, height=595)

    writer.add_outline_item("0001 PORTADA", 0)
    writer.add_outline_item("0316 +C1 SERVO GARRA", 1)
    writer.add_outline_item("0837 +C1 MÓDULO 1 E/S CONFIG DI", 2)
    writer.add_outline_item("-837P1", 2)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_consistency_checker_detects_module_and_duplicates():
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "Consistency Test"}).json()
        pid = project["id"]

        uploaded = client.post(
            f"/api/projects/{pid}/schematics",
            files={"file": ("SYNTH_ESQUEMA.pdf", _build_schematic_with_module_and_servo(), "application/pdf")},
        )
        assert uploaded.status_code == 200, uploaded.text

        drive = client.post(
            f"/api/projects/{pid}/drives",
            json={
                "tag": "316M1",
                "name": "SERVO GARRA",
                "drive_category": "servo",
                "vendor": "siemens",
            },
        )
        assert drive.status_code == 201, drive.text

        for tag, description in (("DUP_A", "Señal duplicada A"), ("DUP_B", "Señal duplicada B")):
            created = client.post(
                f"/api/projects/{pid}/signals",
                json={
                    "tag": tag,
                    "address": "%I0.0",
                    "io_type": "DI",
                    "description": description,
                    "plc_ref": "PLC.IN[1]",
                },
            )
            assert created.status_code == 201, created.text

        response = client.get(f"/api/projects/{pid}/consistency/check")
        assert response.status_code == 200, response.text
        body = response.json()
        codes = {f["code"] for f in body["findings"]}
        assert "module_without_resumen" in codes
        assert "drive_without_sheet" not in codes  # sheet 0316 exists for 316M1
        assert "duplicate_signal_address" in codes
        assert "duplicate_plc_ref" in codes

        module_findings = [f for f in body["findings"] if f["code"] == "module_without_resumen"]
        assert len(module_findings) == 1
        assert module_findings[0]["sheet_code"] == "0837"
        assert module_findings[0]["page"] == 3
        assert "837P1" in module_findings[0]["items"]

        assert body["counts"]["signals"] == 2
        assert body["counts"]["drives"] == 1
        assert body["counts"]["module_findings"] == 1
        assert body["counts"]["schematic_docs"] == 1


def test_consistency_checker_without_schematic_reports_no_schematic():
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "Consistency Without Schematic"}).json()
        pid = project["id"]
        response = client.get(f"/api/projects/{pid}/consistency/check")
        assert response.status_code == 200
        codes = {f["code"] for f in response.json()["findings"]}
        assert "no_schematic" in codes
