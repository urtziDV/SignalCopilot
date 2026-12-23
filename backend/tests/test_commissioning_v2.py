import asyncio
import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.drivers.registry import registry
from app.main import app


def test_opcua_browser_motor_checks_technician_and_as_built():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            # 1. OPC UA Browse (root -> PLC -> IN)
            r_root = client.get(f"/api/projects/{pid}/opcua/browse?node_id=i=85&simulate=true")
            assert r_root.status_code == 200, r_root.text
            assert any(n["browse_name"] == "PLC" for n in r_root.json()["nodes"])

            r_plc = client.get(f'/api/projects/{pid}/opcua/browse?node_id=ns=3;s="PLC"&simulate=true')
            assert r_plc.status_code == 200
            assert any(n["browse_name"] == "IN" for n in r_plc.json()["nodes"])

            r_in = client.get(f'/api/projects/{pid}/opcua/browse?node_id=ns=3;s="PLC"."IN"&simulate=true')
            assert r_in.status_code == 200
            assert len(r_in.json()["nodes"]) > 0
            assert r_in.json()["nodes"][0]["node_id"].startswith("ns=")

            # 2. Multi-technician checked_by persistence on signal check
            sigs = client.get(f"/api/projects/{pid}/signals").json()
            sig0 = sigs[0]
            chk = client.patch(
                f"/api/signals/{sig0['id']}/check",
                json={"check_status": "CROSSED", "crossed_with_tag": "TAG_X", "notes": "Cable invertido en borna", "checked_by": "Urtzi"},
            )
            assert chk.status_code == 200, chk.text
            assert chk.json()["checked_by"] == "Urtzi"

            # A signal marked by mistake can be returned to PENDING; the check is cleared.
            sig1 = sigs[1]
            marked = client.patch(
                f"/api/signals/{sig1['id']}/check",
                json={"check_status": "OK", "checked_by": "Urtzi"},
            )
            assert marked.status_code == 200, marked.text
            reset = client.patch(
                f"/api/signals/{sig1['id']}/check",
                json={"check_status": "PENDING"},
            )
            assert reset.status_code == 200, reset.text
            reset_sig = reset.json()
            assert reset_sig["check_status"] == "PENDING"
            assert reset_sig["checked_at"] is None
            assert reset_sig["checked_by"] == ""

            # 3. Motor / conveyor verification fields on DriveAsset
            drives = client.get(f"/api/projects/{pid}/drives").json()
            assert len(drives) > 0
            d0 = drives[0]
            upd = client.patch(
                f"/api/drives/{d0['id']}",
                json={
                    "rotation_status": "INVERTED",
                    "rated_current_a": 1.8,
                    "measured_current_a": 2.3,
                    "brake_ok": True,
                    "thermal_ok": True,
                    "motor_notes": "Intercambiar fases U/V",
                },
            )
            assert upd.status_code == 200, upd.text
            u = upd.json()
            assert u["rotation_status"] == "INVERTED"
            assert u["rated_current_a"] == 1.8
            assert u["measured_current_a"] == 2.3
            assert u["brake_ok"] is True
            assert u["motor_notes"] == "Intercambiar fases U/V"

            # Seed checklist and mark 1 item NOK with technician name
            cl = client.get(f"/api/projects/{pid}/checklist").json()["items"]
            client.patch(
                f"/api/projects/{pid}/checklist/{cl[0]['id']}",
                json={"status": "NOK", "notes": "Revisar contacto auxiliar", "checked_by": "Aitor"},
            )

            # 4. FAT Excel & PDF include "Motores y Cintas"
            fat_xlsx = client.get(f"/api/projects/{pid}/reports/excel")
            assert fat_xlsx.status_code == 200
            wb_fat = load_workbook(io.BytesIO(fat_xlsx.content))
            assert "Motores y Cintas" in wb_fat.sheetnames
            mot_text = " ".join(str(c.value or "") for row in wb_fat["Motores y Cintas"].iter_rows() for c in row)
            assert "INVERTIDO" in mot_text
            assert "Intercambiar fases U/V" in mot_text

            fat_pdf = client.get(f"/api/projects/{pid}/reports/pdf")
            assert fat_pdf.status_code == 200
            assert fat_pdf.content[:4] == b"%PDF"

            # 5. As-Built Modifications Excel has all 4 sheets populated
            ab_resp = client.get(f"/api/projects/{pid}/reports/as-built-excel")
            assert ab_resp.status_code == 200, ab_resp.text
            wb_ab = load_workbook(io.BytesIO(ab_resp.content))
            for sheet in ("Resumen As-Built", "Cruces y Cambios E-S", "Actuadores y Motores", "Checklist Incidencias"):
                assert sheet in wb_ab.sheetnames

            es_text = " ".join(str(c.value or "") for row in wb_ab["Cruces y Cambios E-S"].iter_rows() for c in row)
            assert "Cable invertido en borna" in es_text
            assert "Urtzi" in es_text

            am_text = " ".join(str(c.value or "") for row in wb_ab["Actuadores y Motores"].iter_rows() for c in row)
            assert "Intercambiar fases U/V" in am_text

            ci_text = " ".join(str(c.value or "") for row in wb_ab["Checklist Incidencias"].iter_rows() for c in row)
            assert "Revisar contacto auxiliar" in ci_text
            assert "Aitor" in ci_text
    finally:
        asyncio.run(registry.shutdown_all())
