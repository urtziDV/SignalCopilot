import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from app.main import app


def test_pem_readiness_guide_and_motor_checks():
    with TestClient(app) as client:
        demo = client.post("/api/projects/demo")
        assert demo.status_code == 200
        pid = demo.json()["id"]

        response = client.get(f"/api/projects/{pid}/readiness")
        assert response.status_code == 200
        readiness = response.json()
        assert readiness["project_id"] == pid
        assert readiness["ready"] is False

        sections = {section["key"]: section for section in readiness["sections"]}
        assert {
            "project",
            "io_digital",
            "analog",
            "elements",
            "motors",
            "actuators",
            "robots",
            "network",
            "topology",
            "schematics",
            "checklist",
        }.issubset(sections)
        assert sections["motors"]["in_pdf"] is True
        assert {check["key"] for check in sections["motors"]["checks"]} == {
            "motor_data",
            "rotation",
            "wiring",
            "autotune",
            "protection",
        }

        drives = client.get(f"/api/projects/{pid}/drives").json()
        assert drives
        for drive in drives:
            playbook = client.get(
                "/api/drives/playbook",
                params={
                    "category": drive["drive_category"],
                    "vendor": drive["vendor"],
                    "model": drive["model"],
                },
            ).json()
            checklist = {step["id"]: True for step in playbook["wiring_steps"]}
            updated = client.patch(
                f"/api/drives/{drive['id']}",
                json={
                    "checklist": checklist,
                    "commissioning_status": "TUNED",
                    "rated_current_a": 4.5,
                    "rotation_status": "OK",
                    "thermal_ok": True,
                    "brake_ok": True,
                },
            )
            assert updated.status_code == 200

        readiness2 = client.get(f"/api/projects/{pid}/readiness").json()
        motors = next(section for section in readiness2["sections"] if section["key"] == "motors")
        assert motors["status"] == "OK"
        assert all(check["status"] == "OK" for check in motors["checks"])
        assert motors["checks_done"] == motors["checks_total"] == 5

        # The motor report includes the wiring checklist and autotune status.
        excel = client.get(f"/api/projects/{pid}/reports/excel")
        assert excel.status_code == 200
        workbook = load_workbook(io.BytesIO(excel.content))
        motor_headers = [cell.value for cell in workbook["Motores y Cintas"][1]]
        assert "Conexionado" in motor_headers
        assert "Autotune" in motor_headers

        pdf = client.get(f"/api/projects/{pid}/reports/pdf")
        assert pdf.status_code == 200
        pdf_text = "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(pdf.content)).pages)
        assert "Autotune" in pdf_text
        assert "Conex." in pdf_text


def test_pem_readiness_unknown_project():
    with TestClient(app) as client:
        response = client.get("/api/projects/999999/readiness")
        assert response.status_code == 404
