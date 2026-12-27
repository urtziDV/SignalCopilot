import asyncio
import time

from fastapi.testclient import TestClient

from app.drivers.registry import registry
from app.main import app


def test_chattering_alert_persists_until_confirmed():
    try:
        with TestClient(app) as client:
            project = client.post("/api/projects/demo").json()
            pid = project["id"]
            di = client.get(f"/api/projects/{pid}/signals", params={"io_type": "DI"}).json()
            assert di
            signal = di[0]

            enabled = client.post(
                f"/api/projects/{pid}/mock/chattering",
                json={"signal_id": signal["id"], "enabled": True, "hz": 10.0},
            )
            assert enabled.status_code == 200

            alert = None
            for _ in range(20):
                time.sleep(0.25)
                report = client.get(f"/api/projects/{pid}/diagnostics/chattering").json()
                if report["alerts"]:
                    alert = report["alerts"][0]
                    break
            assert alert is not None
            assert alert["tag"] == signal["tag"]
            assert alert["active"] is True
            assert report["active_count"] >= 1

            # A still-active rebote cannot be confirmed and removed.
            still_active = client.delete(
                f"/api/projects/{pid}/diagnostics/chattering/alerts/{alert['id']}"
            )
            assert still_active.status_code == 409

            stopped = client.post(
                f"/api/projects/{pid}/mock/chattering",
                json={"signal_id": signal["id"], "enabled": False, "hz": 10.0},
            )
            assert stopped.status_code == 200

            # Wait for the detection window to pass; the alert must remain listed
            # and switch from active to passed.
            current = alert
            for _ in range(35):
                time.sleep(0.2)
                report = client.get(f"/api/projects/{pid}/diagnostics/chattering").json()
                current = next((item for item in report["alerts"] if item["id"] == alert["id"]), None)
                if current is not None and not current["active"]:
                    break
            assert current is not None
            assert current["active"] is False

            confirmed = client.delete(
                f"/api/projects/{pid}/diagnostics/chattering/alerts/{alert['id']}"
            )
            assert confirmed.status_code == 204
            report = client.get(f"/api/projects/{pid}/diagnostics/chattering").json()
            assert all(item["id"] != alert["id"] for item in report["alerts"])

            assert client.delete(f"/api/projects/{pid}").status_code == 204
    finally:
        asyncio.run(registry.shutdown_all())
