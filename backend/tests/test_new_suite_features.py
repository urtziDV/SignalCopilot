import asyncio
import io
import zipfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.drivers.registry import registry
from app.main import app
from app.services.industrial_scanners import (
    build_dcp_set_ip_frame,
    build_dcp_set_name_frame,
)


def test_profinet_dcp_set_frames_and_api():
    # Binary frame sanity checks
    ip_frame = build_dcp_set_ip_frame("AA:BB:CC:DD:EE:FF", "00:1B:1B:11:22:33", "192.168.0.55", "255.255.255.0", "192.168.0.1", permanent=True)
    assert ip_frame[:6] == bytes.fromhex("001B1B112233")
    assert ip_frame[6:12] == bytes.fromhex("AABBCCDDEEFF")
    assert ip_frame[12:14] == b"\x88\x92"  # PROFINET EtherType
    assert bytes([192, 168, 0, 55]) in ip_frame

    name_frame = build_dcp_set_name_frame("AA:BB:CC:DD:EE:FF", "00:1B:1B:11:22:33", "et200sp-armario-1", permanent=False)
    assert name_frame[:6] == bytes.fromhex("001B1B112233")
    assert name_frame[6:12] == bytes.fromhex("AABBCCDDEEFF")
    assert name_frame[12:14] == b"\x88\x92"
    assert b"et200sp-armario-1" in name_frame

    with TestClient(app) as client:
        demo = client.post("/api/projects/demo")
        assert demo.status_code == 200
        pid = demo.json()["id"]

        r_ip = client.post(
            f"/api/projects/{pid}/network/profinet/set-ip",
            json={
                "mac": "00:1B:1B:11:22:33",
                "ip": "192.168.0.55",
                "netmask": "255.255.255.0",
                "gateway": "192.168.0.1",
                "permanent": True,
                "simulate": True,
            },
        )
        assert r_ip.status_code == 200
        assert r_ip.json()["ok"] is True
        assert r_ip.json()["ip"] == "192.168.0.55"

        r_name = client.post(
            f"/api/projects/{pid}/network/profinet/set-name",
            json={
                "mac": "00:1B:1B:11:22:33",
                "name_of_station": "et200sp-armario-1",
                "permanent": True,
                "simulate": True,
            },
        )
        assert r_name.status_code == 200
        assert r_name.json()["name_of_station"] == "et200sp-armario-1"

        # Invalid NameOfStation (spaces/uppercase/symbols) -> 400
        r_bad = client.post(
            f"/api/projects/{pid}/network/profinet/set-name",
            json={
                "mac": "00:1B:1B:11:22:33",
                "name_of_station": "BAD NAME!@#",
                "simulate": True,
            },
        )
        assert r_bad.status_code == 400

    asyncio.run(registry.shutdown_all())


def test_watchtable_crud_write_and_safety_block():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            sigs = client.get(f"/api/projects/{pid}/signals").json()
            std_do = next(s for s in sigs if s["io_type"] == "DO" and not s.get("is_safety"))

            # Ensure there is a safety F-DO signal to test the 403 safety block
            fdo_resp = client.post(
                f"/api/projects/{pid}/signals",
                json={
                    "tag": "FDO_SAFE_TEST",
                    "description": "Safety output block test",
                    "io_type": "DO",
                    "data_type": "BOOL",
                    "address": "%Q3000.0",
                    "is_safety": True,
                },
            )
            assert fdo_resp.status_code in (200, 201), fdo_resp.text
            fdo_id = fdo_resp.json()["id"]

            # Add standard DO + F-DO + custom free variable
            w_std = client.post(f"/api/projects/{pid}/watch", json={"signal_id": std_do["id"]})
            assert w_std.status_code == 201
            w_std_id = w_std.json()["id"]

            w_fdo = client.post(f"/api/projects/{pid}/watch", json={"signal_id": fdo_id})
            assert w_fdo.status_code == 201
            w_fdo_id = w_fdo.json()["id"]
            assert w_fdo.json()["can_write"] is False

            w_custom = client.post(
                f"/api/projects/{pid}/watch",
                json={"label": "DB1.MyFlag", "address": "%DB1.DBX0.0", "data_type": "BOOL", "notes": "custom"},
            )
            assert w_custom.status_code == 201
            w_custom_id = w_custom.json()["id"]

            # List returns live values for linked signals
            items = client.get(f"/api/projects/{pid}/watch").json()
            assert len(items) >= 3

            # Write standard DO succeeds
            wr_ok = client.post(f"/api/projects/{pid}/watch/{w_std_id}/write", json={"value": True})
            assert wr_ok.status_code == 200
            assert wr_ok.json()["ok"] is True
            # Release back to False
            client.post(f"/api/projects/{pid}/watch/{w_std_id}/write", json={"value": False})

            # Write F-DO MUST be blocked with 403
            wr_block = client.post(f"/api/projects/{pid}/watch/{w_fdo_id}/write", json={"value": True})
            assert wr_block.status_code == 403

            # Delete custom item
            dl = client.delete(f"/api/projects/{pid}/watch/{w_custom_id}")
            assert dl.status_code == 204
    finally:
        asyncio.run(registry.shutdown_all())


def test_checklist_autoseed_crud_and_reports():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            # The demo seeds 20 template items (including safety commissioning) plus one demo-only EtherCAT item.
            cl = client.get(f"/api/projects/{pid}/checklist")
            assert cl.status_code == 200
            data = cl.json()
            assert len(data["items"]) == 21
            assert data["summary"]["total"] == 21
            assert any(item["section"] == "Puesta en marcha segura" for item in data["items"])
            first_id = data["items"][0]["id"]

            # PATCH status + notes
            upd = client.patch(
                f"/api/projects/{pid}/checklist/{first_id}",
                json={"status": "OK", "notes": "Verificado en FAT", "checked_by": "QA"},
            )
            assert upd.status_code == 200
            assert upd.json()["status"] == "OK"
            assert upd.json()["notes"] == "Verificado en FAT"

            # POST custom item
            created = client.post(
                f"/api/projects/{pid}/checklist",
                json={"section": "General", "title": "Etiquetado de mangueras completo"},
            )
            assert created.status_code == 201
            cid = created.json()["id"]

            # Export Excel and verify "Checklist Pre-Arranque" sheet
            xlsx_resp = client.get(f"/api/projects/{pid}/reports/excel")
            assert xlsx_resp.status_code == 200
            wb = load_workbook(io.BytesIO(xlsx_resp.content))
            assert "Checklist Pre-Arranque" in wb.sheetnames
            ws = wb["Checklist Pre-Arranque"]
            sheet_text = " ".join(str(c.value or "") for row in ws.iter_rows() for c in row)
            assert "Etiquetado de mangueras completo" in sheet_text
            assert "Verificado en FAT" in sheet_text

            # Export PDF succeeds with non-empty PDF header
            pdf_resp = client.get(f"/api/projects/{pid}/reports/pdf")
            assert pdf_resp.status_code == 200
            assert pdf_resp.content[:4] == b"%PDF"
            assert len(pdf_resp.content) > 1500

            # DELETE custom item
            assert client.delete(f"/api/projects/{pid}/checklist/{cid}").status_code == 204
    finally:
        asyncio.run(registry.shutdown_all())


def test_project_backup_zip_roundtrip():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            # Mark a signal OK, seed checklist, sync network devices & actuators
            sigs = client.get(f"/api/projects/{pid}/signals").json()
            assert len(sigs) > 0
            sig0 = sigs[0]
            client.patch(
                f"/api/signals/{sig0['id']}/check",
                json={"check_status": "OK", "notes": "Probado en backup"},
            )
            client.get(f"/api/projects/{pid}/checklist")
            client.post(f"/api/projects/{pid}/network/sync")
            client.post(f"/api/projects/{pid}/diagnostics/actuators/sync")
            orig_net = client.get(f"/api/projects/{pid}/network/devices").json()["devices"]
            orig_acts = client.get(f"/api/projects/{pid}/diagnostics/actuators").json()

            # Export zip
            exp = client.get(f"/api/projects/{pid}/export-zip")
            assert exp.status_code == 200
            assert exp.headers["content-type"].startswith("application/zip")
            zf = zipfile.ZipFile(io.BytesIO(exp.content))
            assert "manifest.json" in zf.namelist()

            # Import zip into a new project
            imp = client.post(
                "/api/projects/import-zip",
                files={"file": ("backup.zip", exp.content, "application/zip")},
            )
            assert imp.status_code == 201, imp.text
            new_pid = imp.json()["id"]
            assert new_pid != pid

            new_sigs = client.get(f"/api/projects/{new_pid}/signals").json()
            assert len(new_sigs) == len(sigs)
            matched = next(s for s in new_sigs if s["tag"] == sig0["tag"])
            assert matched["check_status"] == "OK"
            assert matched["notes"] == "Probado en backup"

            new_net = client.get(f"/api/projects/{new_pid}/network/devices").json()["devices"]
            assert len(new_net) == len(orig_net)

            new_acts = client.get(f"/api/projects/{new_pid}/diagnostics/actuators").json()
            assert len(new_acts) == len(orig_acts)

            new_cl = client.get(f"/api/projects/{new_pid}/checklist").json()
            assert len(new_cl["items"]) == 21
    finally:
        asyncio.run(registry.shutdown_all())


def test_safety_checklist_backfill_and_report():
    try:
        with TestClient(app) as client:
            project = client.post("/api/projects", json={"name": "Safety Backfill"}).json()
            pid = project["id"]

            # Simulate an existing checklist that predates the safety commissioning section.
            created = client.post(
                f"/api/projects/{pid}/checklist",
                json={"section": "General", "title": "Punto previo a la puesta en marcha segura"},
            )
            assert created.status_code == 201

            data = client.get(f"/api/projects/{pid}/checklist").json()
            safety_items = [item for item in data["items"] if item["section"] == "Puesta en marcha segura"]
            assert len(safety_items) == 6
            assert len(data["items"]) == 7

            # The backfill must not duplicate the safety section on later loads.
            assert len(client.get(f"/api/projects/{pid}/checklist").json()["items"]) == 7

            upd = client.patch(
                f"/api/projects/{pid}/checklist/{safety_items[0]['id']}",
                json={"status": "OK", "checked_by": "QA Safety", "notes": "Función de safety validada"},
            )
            assert upd.status_code == 200
            assert upd.json()["status"] == "OK"

            xlsx = client.get(f"/api/projects/{pid}/reports/excel")
            assert xlsx.status_code == 200
            wb = load_workbook(io.BytesIO(xlsx.content))
            ws = wb["Checklist Pre-Arranque"]
            sheet_text = " ".join(str(c.value or "") for row in ws.iter_rows() for c in row)
            assert "Puesta en marcha segura" in sheet_text
            assert "¿Están todas las funciones de safety validadas?" in sheet_text
            assert "QA Safety" in sheet_text

            pdf = client.get(f"/api/projects/{pid}/reports/pdf")
            assert pdf.status_code == 200
            assert pdf.content[:4] == b"%PDF"

            assert client.delete(f"/api/projects/{pid}").status_code == 204
    finally:
        asyncio.run(registry.shutdown_all())
