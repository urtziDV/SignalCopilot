import asyncio

from fastapi.testclient import TestClient

from app.drivers.registry import registry
from app.main import app


def test_plc_in2_values_viewer_endpoint():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            res = client.get(f"/api/projects/{pid}/plc-in2/values?start=1&end=5")
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["start"] == 1 and body["end"] == 5
            assert len(body["values"]) == 5
            assert [v["index"] for v in body["values"]] == [1, 2, 3, 4, 5]
            # The demo PLC is a mock with no OPC UA server: values are null, not a crash.
            assert all(v["value"] is None for v in body["values"])
            assert body["opcua_connected"] is False

            bad = client.get(f"/api/projects/{pid}/plc-in2/values?start=10&end=5")
            assert bad.status_code == 400
            too_big = client.get(f"/api/projects/{pid}/plc-in2/values?start=1&end=2000")
            assert too_big.status_code == 400
    finally:
        asyncio.run(registry.shutdown_all())
