import io
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from app.config import settings
from app.main import app
from app.services.demo_seed import DEMO_SIGNALS


def test_api_demo_check_photo_reports_and_ws():
    with TestClient(app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # Seed demo project
        r_demo = client.post("/api/projects/demo")
        assert r_demo.status_code == 200
        proj = r_demo.json()
        pid = proj["id"]
        assert proj["signal_count"] == len(DEMO_SIGNALS)

        # List DI signals
        r_sigs = client.get(f"/api/projects/{pid}/signals", params={"io_type": "DI"})
        assert r_sigs.status_code == 200
        dis = r_sigs.json()
        assert len(dis) == sum(1 for s in DEMO_SIGNALS if s["io_type"] == "DI")
        sig_id = dis[0]["id"]

        # Mark one crossed & upload a test photo
        r_chk = client.patch(
            f"/api/signals/{sig_id}/check",
            json={
                "check_status": "CROSSED",
                "crossed_with_tag": dis[1]["tag"],
                "notes": "Hilos 101 y 102 intercambiados en borna X1",
            },
        )
        assert r_chk.status_code == 200
        assert r_chk.json()["check_status"] == "CROSSED"

        img = Image.new("RGB", (64, 64), color=(220, 40, 40))
        img_buf = io.BytesIO()
        img.save(img_buf, format="PNG")
        img_buf.seek(0)
        r_photo = client.post(
            f"/api/signals/{sig_id}/photo",
            files={"file": ("test_wiring.png", img_buf.read(), "image/png")},
        )
        assert r_photo.status_code == 200
        photo_url = r_photo.json()["photo_path"]
        assert photo_url and photo_url.startswith("/uploads/")

        # Summary reflects punch list
        r_sum = client.get(f"/api/projects/{pid}/summary")
        assert r_sum.status_code == 200
        summary = r_sum.json()
        assert summary["crossed_count"] >= 1
        assert len(summary["punch_list"]) >= 1
        crossed_entry = next(item for item in summary["punch_list"] if item["signal_id"] == sig_id)
        assert crossed_entry["crossed_with_tag"] == dis[1]["tag"]
        assert crossed_entry["crossed_with_address"] == dis[1]["address"]

        # Excel report valid
        r_xlsx = client.get(f"/api/projects/{pid}/reports/excel")
        assert r_xlsx.status_code == 200
        wb = load_workbook(io.BytesIO(r_xlsx.content))
        assert "Resumen PEM" in wb.sheetnames
        assert "Listado IO" in wb.sheetnames
        io_text = " ".join(str(c.value or "") for row in wb["Listado IO"].iter_rows() for c in row)
        assert f"{dis[1]['tag']} ({dis[1]['address']})" in io_text
        assert "Analógicas" in wb.sheetnames
        assert "Incidencias" in wb.sheetnames
        wb.close()

        # PDF report valid
        r_pdf = client.get(f"/api/projects/{pid}/reports/pdf")
        assert r_pdf.status_code == 200
        assert r_pdf.content.startswith(b"%PDF")

        # WebSocket snapshot + live DI edge on toggle
        with client.websocket_connect(f"/ws/live/{pid}") as ws:
            snap = ws.receive_json()
            assert snap["type"] == "snapshot"
            assert str(sig_id) in snap["values"]

            # Trigger mock DI toggle and wait for edge message
            r_tog = client.post(f"/api/projects/{pid}/mock/di/{dis[4]['id']}", json={"action": "toggle"})
            assert r_tog.status_code == 200
            seen_edge = False
            for _ in range(15):
                msg = ws.receive_json()
                if msg.get("type") == "di_edge" and msg["edge"]["signal_id"] == dis[4]["id"]:
                    seen_edge = True
                    break
            assert seen_edge

        # Cleanup uploaded test photo
        fname = Path(photo_url).name
        test_file = settings.UPLOADS_DIR / fname
        if test_file.exists():
            test_file.unlink()
