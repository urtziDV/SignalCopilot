"""Drive fault library, interventions and PEM diagnosis report tests."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app


def test_fault_library_normalized_search_and_sources():
    with TestClient(app) as client:
        # Same code usable with or without the F prefix and leading zero.
        for query in ("F07900", "7900", "07900"):
            response = client.get("/api/drives/faults", params={"q": query})
            assert response.status_code == 200
            matches = response.json()
            assert len(matches) == 1, (query, [item["code"] for item in matches])
            assert matches[0]["code"] == "F07900"
            assert matches[0]["families"]
            assert matches[0]["source_url"]
            assert matches[0]["reviewed_at"]

        for query in ("0x3210", "3210"):
            response = client.get("/api/drives/faults", params={"q": query, "vendor": "lenze"})
            assert response.status_code == 200
            assert any(item["code"] == "0x3210" for item in response.json())

        response = client.get("/api/drives/faults", params={"q": "16.0", "vendor": "omron"})
        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["code"] == "Err 16.0"

        # Family and event-type filters.
        s210 = client.get("/api/drives/faults", params={"family": "S210"}).json()
        assert s210
        assert all("S210" in item["families"] for item in s210)
        symptoms = client.get("/api/drives/faults", params={"event_type": "symptom"}).json()
        assert symptoms
        assert all(item["event_type"] == "symptom" for item in symptoms)
        warnings = client.get("/api/drives/faults", params={"event_type": "warning"}).json()
        assert warnings
        assert all(item["event_type"] == "warning" for item in warnings)

        # Servo/variador shared Siemens entries must be visible from both category filters.
        servo = client.get("/api/drives/faults", params={"vendor": "siemens", "category": "servo"}).json()
        assert any(item["code"] == "F07011" for item in servo)


def test_fault_library_meta_and_intervention_history_reports():
    with TestClient(app) as client:
        meta = client.get("/api/drives/faults/meta")
        assert meta.status_code == 200
        info = meta.json()
        assert info["total"] >= 30
        assert {"G120C", "S210", "MX2", "1S", "G5", "i550", "Motec"}.issubset(set(info["families"]))
        assert info["reviewed_at"]

        project = client.post("/api/projects/demo").json()
        project_id = project["id"]
        drives = client.get(f"/api/projects/{project_id}/drives").json()
        assert drives
        drive = drives[0]
        fault = client.get("/api/drives/faults", params={"q": "F07900"}).json()[0]

        created = client.post(
            f"/api/projects/{project_id}/drive-interventions",
            json={
                "drive_id": drive["id"],
                "fault_id": fault["id"],
                "checks": ["Comprobar si el eje gira", "Revisar apertura del freno"],
                "resolution": "Freno corregido y eje girando libremente",
                "notes": "Prueba funcional de test",
                "technician": "Test",
                "resolved": True,
            },
        )
        assert created.status_code == 201, created.text
        intervention = created.json()
        assert intervention["fault_code"] == "F07900"
        assert intervention["drive_id"] == drive["id"]
        assert intervention["drive_tag"] == drive["tag"]
        assert intervention["checks"] == [
            "Comprobar si el eje gira",
            "Revisar apertura del freno",
        ]
        assert intervention["source_url"]

        listed = client.get(
            f"/api/projects/{project_id}/drive-interventions",
            params={"drive_id": drive["id"]},
        )
        assert listed.status_code == 200
        assert any(item["id"] == intervention["id"] for item in listed.json())

        reopened = client.patch(
            f"/api/drive-interventions/{intervention['id']}",
            json={"resolved": False, "resolution": "Pendiente de recambio"},
        )
        assert reopened.status_code == 200
        assert reopened.json()["resolved"] is False
        assert reopened.json()["resolved_at"] is None

        workbook_response = client.get(f"/api/projects/{project_id}/reports/excel")
        assert workbook_response.status_code == 200
        workbook = load_workbook(io.BytesIO(workbook_response.content), read_only=True)
        assert "Diagnóstico accionamientos" in workbook.sheetnames

        pdf_response = client.get(f"/api/projects/{project_id}/reports/pdf")
        assert pdf_response.status_code == 200
        assert pdf_response.content.startswith(b"%PDF")

        deleted = client.delete(f"/api/drive-interventions/{intervention['id']}")
        assert deleted.status_code == 204
        assert client.get(f"/api/projects/{project_id}/drive-interventions").json() == []
