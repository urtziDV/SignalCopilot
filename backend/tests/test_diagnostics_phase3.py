from fastapi.testclient import TestClient

from app.main import app


def test_diagnostics_nc_fieldbus_cylinder_and_interlocks():
    with TestClient(app) as client:
        demo = client.post("/api/projects/demo").json()
        pid = demo["id"]

        # 1. NC rest check: all healthy initially
        nc = client.get(f"/api/projects/{pid}/diagnostics/nc-rest").json()
        assert nc["total_nc"] >= 4
        assert nc["all_ok"] is True

        # Trip E-Stop and re-verify
        sigs = client.get(f"/api/projects/{pid}/signals").json()
        by_tag = {s["tag"]: s for s in sigs}
        estop_id = by_tag["DI_EStop_Cab01"]["id"]
        client.post(f"/api/projects/{pid}/mock/di/{estop_id}", json={"action": "set", "value": False})

        nc_trip = client.get(f"/api/projects/{pid}/diagnostics/nc-rest").json()
        assert nc_trip["all_ok"] is False
        assert nc_trip["fault_count"] == 1

        # 2. Interlock tree detects blocked E-Stop
        trees = client.get(f"/api/projects/{pid}/diagnostics/interlocks").json()
        assert len(trees) >= 1
        tid = trees[0]["id"]
        ev_blocked = client.get(f"/api/projects/{pid}/diagnostics/interlocks/{tid}/evaluate").json()
        assert ev_blocked["can_start"] is False
        assert any(b["tag"] == "DI_EStop_Cab01" for b in ev_blocked["blocking_signals"])

        # Restore E-Stop -> interlock passes
        client.post(f"/api/projects/{pid}/mock/di/{estop_id}", json={"action": "set", "value": True})
        ev_ok = client.get(f"/api/projects/{pid}/diagnostics/interlocks/{tid}/evaluate").json()
        assert ev_ok["can_start"] is True

        # 3. ASi & IO-Link fieldbus diagnostics + simulated faults
        fb = client.get(f"/api/projects/{pid}/diagnostics/fieldbus").json()
        assert fb["asi"]["total_slaves"] >= 3
        assert fb["iolink"]["total_ports"] >= 4
        assert fb["asi"]["fault_count"] == 0
        assert fb["iolink"]["fault_count"] == 0

        client.post(f"/api/projects/{pid}/mock/asi/address-zero", json={"detected": True})
        client.post(
            f"/api/projects/{pid}/mock/asi/slave",
            json={"master": "ASi-M1 (BWU3164)", "node": "3A", "status": "MISSING"},
        )
        client.post(
            f"/api/projects/{pid}/mock/iolink/port",
            json={"master": "IOL-M1 (NX-ILM400)", "port": "P1", "status": "NO_DEVICE"},
        )
        fb2 = client.get(f"/api/projects/{pid}/diagnostics/fieldbus").json()
        assert fb2["asi"]["address_zero_detected"] is True
        assert fb2["asi"]["fault_count"] == 2
        assert fb2["iolink"]["fault_count"] == 1

        # Reset faults
        client.post(f"/api/projects/{pid}/mock/asi/address-zero", json={"detected": False})
        client.post(
            f"/api/projects/{pid}/mock/asi/slave",
            json={"master": "ASi-M1 (BWU3164)", "node": "3A", "status": "OK"},
        )
        client.post(
            f"/api/projects/{pid}/mock/iolink/port",
            json={"master": "IOL-M1 (NX-ILM400)", "port": "P1", "status": "OPERATE"},
        )

        # 4. Cylinder actuator cycle: normal OK vs inverted sensors
        acts = client.get(f"/api/projects/{pid}/diagnostics/actuators").json()
        assert len(acts) >= 1
        act = acts[0]
        client.post(
            f"/api/projects/{pid}/mock/cylinder",
            json={
                "do_extend_id": act["do_extend_id"],
                "di_retracted_id": act["di_retracted_id"],
                "di_extended_id": act["di_extended_id"],
                "travel_time_sec": 0.25,
                "inverted_sensors": False,
            },
        )
        res_ok = client.post(f"/api/projects/{pid}/diagnostics/actuators/{act['id']}/test").json()
        assert res_ok["last_result"] == "OK"
        assert res_ok["last_extend_ms"] is not None
        assert res_ok["last_retract_ms"] is not None

        client.post(
            f"/api/projects/{pid}/mock/cylinder",
            json={
                "do_extend_id": act["do_extend_id"],
                "di_retracted_id": act["di_retracted_id"],
                "di_extended_id": act["di_extended_id"],
                "travel_time_sec": 0.25,
                "inverted_sensors": True,
            },
        )
        res_inv = client.post(f"/api/projects/{pid}/diagnostics/actuators/{act['id']}/test").json()
        assert res_inv["last_result"] == "SENSORS_INVERTED"
