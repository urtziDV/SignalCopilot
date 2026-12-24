import asyncio
import io
import json
import zipfile
from types import SimpleNamespace

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.services.network_topology import _ber_oid, _decode_oid, _diff_snapshots, _read_tlv, parse_lldp_frame
from app.services.robot_backup_importer import normalize_kawasaki_variables, parse_robot_backup
from app.services.robot_reader import read_robot_live
from app.services.robot_templates import suggest_role
from app.main import app
from app.drivers.registry import registry


class FakeSignal:
    def __init__(self, sid, tag, io_type, plc_ref):
        self.id = sid
        self.tag = tag
        self.io_type = io_type
        self.plc_ref = plc_ref


def _plc_signals():
    return [
        FakeSignal(1, "IN001_Start", "DI", "PLC.IN[1]"),
        FakeSignal(2, "OUT002_Clamp", "DO", "PLC.OUT[2]"),
        FakeSignal(3, "OUT003_GripperOpen", "DO", "PLC.OUT[3]"),
        FakeSignal(4, "IN004_PartPresent", "DI", "PLC.IN[4]"),
        FakeSignal(5, "OUT005_Error", "DO", "PLC.OUT[5]"),
    ]


def test_robot_backup_importer_abb():
    files = [
        (
            "EIO.cfg",
            b'-Name "di_Start" -Type "DI" -Device "PNIO"\n'
            b'-Name "do_Clamp" -Type "DO" -Device "PNIO"\n'
            b'-Name "do_Error" -Type "DO" -Device "PNIO"\n',
        )
    ]
    res = parse_robot_backup(files, _plc_signals())
    assert res["brand"] == "abb"
    by_name = {s["name"]: s for s in res["signals"]}
    assert by_name["di_Start"]["io_type"] == "DI"
    assert by_name["di_Start"]["match_status"] == "MATCHED"
    assert by_name["di_Start"]["matched_tag"] == "IN001_Start"
    assert by_name["do_Clamp"]["matched_tag"] == "OUT002_Clamp"
    # "do_Error" -> core "error" vs PLC tag core "error" of OUT005_Error
    assert by_name["do_Error"]["matched_tag"] == "OUT005_Error"


def test_robot_backup_importer_kuka():
    files = [
        (
            "config.dat",
            b"DEFDAT $config\n"
            b"SIGNAL gripper_open $OUT[3]\n"
            b"SIGNAL part_present $IN[4]\n"
            b"ENDDAT\n",
        )
    ]
    res = parse_robot_backup(files, _plc_signals())
    assert res["brand"] == "kuka"
    by_name = {s["name"]: s for s in res["signals"]}
    assert by_name["gripper_open"]["io_type"] == "DO"
    assert by_name["gripper_open"]["address"] == "$OUT[3]"
    assert by_name["gripper_open"]["matched_tag"] == "OUT003_GripperOpen"
    assert by_name["part_present"]["io_type"] == "DI"
    assert by_name["part_present"]["matched_tag"] == "IN004_PartPresent"


def test_robot_backup_importer_fanuc_and_kawasaki():
    fanuc_files = [("MAIN.LS", b"! robot program\nDO[2]=ON\nDI[1]=OFF\nRI[1]=ON\n")]
    fanuc = parse_robot_backup(fanuc_files, _plc_signals())
    assert fanuc["brand"] == "fanuc"
    fanuc_names = {s["name"] for s in fanuc["signals"]}
    assert {"DO[2]", "DI[1]", "RI[1]"} <= fanuc_names
    # DO[2] is paired by index/type with PLC.OUT[2] (partial match: worth reviewing)
    assert any(s["match_status"] in ("MATCHED", "PARTIAL") for s in fanuc["signals"])

    kawa_files = [("MAIN.AS", b"SIGNAL do_Clamp,2\nSIGNAL in_Start,1\n")]
    kawa = parse_robot_backup(kawa_files, _plc_signals())
    assert kawa["brand"] == "kawasaki"
    kawa_names = {s["name"] for s in kawa["signals"]}
    assert {"do_Clamp", "in_Start"} <= kawa_names
    assert any(s["match_status"] == "MATCHED" for s in kawa["signals"])


def test_robot_backup_importer_kawasaki_varini_single_as():
    as_text = (
        b".PROGRAM varini() #3; #2; #0; #8; #6; #0\r\n"
        b"; Declaracion de variables y de E/S\r\n"
        b"; ETHERNET/IP\r\n"
        b"  i_motor_on = 1065    ; Dedicadas. MOTOR ON\r\n"
        b"  i_cycle_start = 1067 ; Dedicadas. CYCLE START\r\n"
        b"  i_gar_in[0] = 1035   ; Garra. Entradas. Bit 0\r\n"
        b"  i_warning_b0 = 1465  ; Avisos robot. Byte 0\r\n"
        b"  o_motor_on = 65      ; ESTADO MOTOR\r\n"
        b"  o_warning_b0 = 465   ; Avisos robot. Byte 0\r\n"
        b"  o_error = 66         ; ESTADO ERROR\r\n"
        b"  carton_base_nec[1] = 2211\r\n"
        b".END\r\n"
        b".PROGRAM varini_sim() #2; #2; #0; #8; #6; #0\r\n"
        b"  i_simulada = 9999\r\n"
        b".END\r\n"
    )
    res = parse_robot_backup([("RPAL_2218.as", as_text)], _plc_signals())
    assert res["brand"] == "kawasaki"
    assert res["programs"] == ["varini", "varini_sim"]
    by_name = {s["name"]: s for s in res["signals"]}
    assert by_name["i_motor_on"]["io_type"] == "DI"
    assert by_name["i_motor_on"]["address"] == "$IN[1065]"
    assert "MOTOR ON" in by_name["i_motor_on"]["description"]
    assert by_name["i_motor_on"]["inferred_role"] == "servo_on"
    assert by_name["o_error"]["io_type"] == "DO"
    assert by_name["o_error"]["address"] == "$OUT[66]"
    assert by_name["o_error"]["inferred_role"] == "error"
    # Kawasaki _b0 group aliases: i_* → GI, o_* → GO (frontend stores them as INT).
    assert by_name["i_warning_b0"]["io_type"] == "GI"
    assert by_name["i_warning_b0"]["address"] == "$IN[1465]"
    assert by_name["o_warning_b0"]["io_type"] == "GO"
    assert by_name["o_warning_b0"]["address"] == "$OUT[465]"
    assert "i_gar_in[0]" in by_name
    # Only E/S aliases from .PROGRAM varini are imported; other programs/variables are ignored.
    assert "carton_base_nec[1]" not in by_name
    assert "i_simulada" not in by_name


def test_normalize_kawasaki_b0_variables():
    variables = [
        {"name": "o_status_b0", "io_direction": "DO", "data_type": "BOOL"},
        {"name": "i_warning_b0", "io_direction": "DI", "data_type": "BOOL"},
        {"name": "o_robot_start", "io_direction": "DO", "data_type": "BOOL"},
        {"name": "i_robot_ready", "io_direction": "DI", "data_type": "BOOL"},
    ]
    assert normalize_kawasaki_variables(variables) is True
    by_name = {v["name"]: v for v in variables}
    assert by_name["o_status_b0"]["io_direction"] == "GO"
    assert by_name["o_status_b0"]["data_type"] == "INT"
    assert by_name["i_warning_b0"]["io_direction"] == "GI"
    assert by_name["i_warning_b0"]["data_type"] == "INT"
    assert by_name["o_robot_start"]["io_direction"] == "DO"
    assert by_name["o_robot_start"]["data_type"] == "BOOL"
    assert by_name["i_robot_ready"]["io_direction"] == "DI"
    assert by_name["i_robot_ready"]["data_type"] == "BOOL"
    # Idempotent.
    assert normalize_kawasaki_variables(variables) is False


def test_robot_templates_role_detection():
    assert suggest_role("MotorOn", "", "abb") == "servo_on"
    assert suggest_role("ProgramName", "", "abb") == "program"
    assert suggest_role("CycleTime", "", "abb") == "cycle_time"
    assert suggest_role("di_Start", "DI", "abb") == "io"
    assert suggest_role("$STOPMESS", "DI", "kuka") == "error"


def test_robot_live_mock():
    robot = SimpleNamespace(
        id=7,
        protocol="mock",
        endpoint_url="",
        host="",
        port=4840,
        username="",
        password="",
    )
    variables = [
        {"name": "Estado", "role": "state", "io_direction": "", "address": ""},
        {"name": "Servo", "role": "servo_on", "io_direction": "", "address": ""},
        {"name": "E1", "role": "io", "io_direction": "DO", "address": "DO[1]"},
    ]
    res = asyncio.run(read_robot_live(robot, variables))
    assert res["connected"] is True
    assert res["values"]["0"] == "AUTO"
    assert res["values"]["1"] is True
    assert res["values"]["2"] is False


def _tlv(t: int, v: bytes) -> bytes:
    header = ((t << 9) | len(v)).to_bytes(2, "big")
    return header + v


def test_parse_lldp_frame():
    chassis_mac = bytes.fromhex("001B1B112233")
    mgmt = bytes([5, 1, 192, 168, 1, 10, 1, 4, 192, 168, 1, 10])
    lldpdu = b"".join(
        [
            _tlv(1, bytes([4]) + chassis_mac),
            _tlv(2, bytes([5]) + b"Gi1/0/4"),
            _tlv(3, (120).to_bytes(2, "big")),
            _tlv(4, b"GigabitEthernet1/0/4"),
            _tlv(5, b"SW-01"),
            _tlv(6, b"Siemens SCALANCE XC208"),
            _tlv(7, bytes([0x04, 0x00, 0x00, 0x00])),
            _tlv(8, mgmt),
            _tlv(0, b""),
        ]
    )
    frame = bytes.fromhex("0180c200000e") + bytes.fromhex("001b1b112233") + b"\x88\xcc" + lldpdu
    peer = parse_lldp_frame(frame)
    assert peer is not None
    assert peer["chassis_mac"] == "00:1B:1B:11:22:33"
    assert peer["port_id"] == "Gi1/0/4"
    assert peer["system_name"] == "SW-01"
    assert peer["system_desc"] == "Siemens SCALANCE XC208"
    assert peer["mgmt_ip"] == "192.168.1.10"


def test_snmp_ber_oid_roundtrip():
    oid = "1.0.8802.1.1.2.1.4.1.1.2"
    encoded = _ber_oid(oid)
    tag, value, _ = _read_tlv(encoded, 0)
    assert tag == 0x06
    assert _decode_oid(value) == oid


def test_topology_diff_detects_changes():
    prev = {
        "nodes": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}],
        "links": [
            {"local_node": "a", "local_port": "1", "remote_node": "b", "remote_port": "2"}
        ],
    }
    cur = {
        "nodes": [{"id": "a", "name": "A"}, {"id": "c", "name": "C"}],
        "links": [
            {"local_node": "a", "local_port": "1", "remote_node": "b", "remote_port": "2"},
            {"local_node": "a", "local_port": "3", "remote_node": "c", "remote_port": "4"},
        ],
    }
    changes = _diff_snapshots(prev, cur)
    assert changes["baseline_available"] is True
    assert [n["id"] for n in changes["added_nodes"]] == ["c"]
    assert [n["id"] for n in changes["removed_nodes"]] == ["b"]
    assert len(changes["added_links"]) == 1
    assert len(changes["removed_links"]) == 0


def test_reports_robots_topology_and_backup_privacy():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            robot = client.post(
                f"/api/projects/{pid}/robots",
                json={
                    "tag": "R1",
                    "name": "Robot demo",
                    "brand": "kawasaki",
                    "protocol": "ethernet_ip",
                    "host": "10.0.0.5",
                    "port": 44818,
                    "username": "robot-user",
                    "password": "robot-pass",
                    "variables": [
                        {"name": "i_motor_on", "role": "servo_on", "io_direction": "DI", "address": "$IN[1065]", "data_type": "BOOL", "description": "Motor ON"}
                    ],
                },
            )
            assert robot.status_code == 201, robot.text
            assert robot.json()["protocol"] == "ethernet_ip"

            # Test connection uses the values sent in the request, not the saved connection.
            probe = client.post(
                f"/api/projects/{pid}/connection/test",
                json={"driver_type": "mock", "vendor": "siemens", "host": "127.0.0.1", "port": 102},
            )
            assert probe.status_code == 200, probe.text
            assert probe.json()["driver_type"] == "mock"
            assert probe.json()["driver_health"]["connected"] is True

            topo = client.post(f"/api/projects/{pid}/network/topology/scan", json={"simulate": True})
            assert topo.status_code == 200, topo.text
            assert topo.json()["simulated"] is True

            # FAT Excel now contains robots and topology sheets.
            xlsx = client.get(f"/api/projects/{pid}/reports/excel")
            assert xlsx.status_code == 200
            wb = load_workbook(io.BytesIO(xlsx.content))
            assert "Robots" in wb.sheetnames
            assert "Robots Variables" in wb.sheetnames
            assert "Topología" in wb.sheetnames
            ws_robots = wb["Robots"]
            rows = list(ws_robots.iter_rows(values_only=True))
            assert any(row and row[0] == "R1" for row in rows)

            # PDF still renders with the new sections.
            pdf = client.get(f"/api/projects/{pid}/reports/pdf")
            assert pdf.status_code == 200
            assert pdf.content.startswith(b"%PDF")

            # Backup excludes credentials but keeps robots.
            exp = client.get(f"/api/projects/{pid}/export-zip")
            assert exp.status_code == 200
            zf = zipfile.ZipFile(io.BytesIO(exp.content))
            manifest = json.loads(zf.read("manifest.json"))
            assert manifest.get("credentials_omitted") is True
            r1 = next(r for r in manifest["robots"] if r["tag"] == "R1")
            assert "username" not in r1
            assert "password" not in r1
            for conn in manifest.get("connections", []):
                assert "username" not in conn
                assert "password" not in conn
    finally:
        asyncio.run(registry.shutdown_all())


def test_wiring_check_endpoint_runs_with_mock_driver():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]
            sigs = client.get(f"/api/projects/{pid}/signals").json()
            do_sig = next(s for s in sigs if s["io_type"] == "DO" and not s.get("is_safety"))
            di_sig = next(s for s in sigs if s["io_type"] == "DI")
            res = client.post(
                f"/api/projects/{pid}/wiring-check/run",
                json={"pairs": [{"do_signal_id": do_sig["id"], "di_signal_id": di_sig["id"]}], "pulse_ms": 300},
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert len(body["results"]) == 1
            assert body["results"][0]["do_signal_id"] == do_sig["id"]
            assert body["results"][0]["status"] in ("OK", "NOK", "ALREADY_ON", "ERROR")
    finally:
        asyncio.run(registry.shutdown_all())


def test_demo_includes_robots_topology_handshake_and_samples():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]

            robots = client.get(f"/api/projects/{pid}/robots").json()
            by_tag = {r["tag"]: r for r in robots}
            assert "ROB-ABB-01" in by_tag and "ROB-KAW-01" in by_tag
            assert by_tag["ROB-ABB-01"]["protocol"] == "mock"
            assert by_tag["ROB-KAW-01"]["protocol"] == "ethernet_ip"
            assert by_tag["ROB-KAW-01"]["port"] == 23
            assert any(v.get("role") == "state" for v in by_tag["ROB-ABB-01"]["variables"])

            sigs = client.get(f"/api/projects/{pid}/signals").json()
            tags = {s["tag"] for s in sigs}
            assert {"DO_Robot_Enable", "DI_Robot_Ready", "DO_Robot_Start", "DI_Robot_CycleDone"} <= tags

            latest = client.get(f"/api/projects/{pid}/network/topology/latest").json()
            snap = latest["snapshot"]
            assert snap is not None
            assert snap["simulated"] is True
            assert snap["nodes"] and snap["links"]
            assert snap["changes"]["baseline_available"] is True
            assert len(snap["changes"]["added_nodes"]) >= 1
            baseline = client.get(f"/api/projects/{pid}/network/topology/baseline").json()["baseline"]
            assert baseline is not None
            assert len(baseline["nodes"]) < len(snap["nodes"])

            samples = client.get("/api/robots/sample-backups").json()["samples"]
            assert {s["brand"] for s in samples} == {"abb", "kuka", "fanuc", "kawasaki"}
            assert all(s["content"].strip() for s in samples)

            xlsx = client.get(f"/api/projects/{pid}/reports/excel")
            assert xlsx.status_code == 200
            wb = load_workbook(io.BytesIO(xlsx.content))
            assert "Robots" in wb.sheetnames and "Topología" in wb.sheetnames
            rows = list(wb["Robots"].iter_rows(values_only=True))
            assert any(row and row[0] == "ROB-KAW-01" for row in rows)
    finally:
        asyncio.run(registry.shutdown_all())


def test_project_edit_endpoint_updates_metadata():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]
            res = client.patch(
                f"/api/projects/{pid}",
                json={
                    "name": "Demo editado",
                    "customer": "Cliente editado",
                    "machine_code": "EDIT-01",
                    "description": "Descripción editada",
                },
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["name"] == "Demo editado"
            assert body["customer"] == "Cliente editado"
            assert body["machine_code"] == "EDIT-01"
            assert body["description"] == "Descripción editada"
    finally:
        asyncio.run(registry.shutdown_all())


def test_drive_detection_signals_and_schematic_page_ranking():
    from app.services.drive_detection import _detect_sync, _link_rank

    drives = [
        {
            "id": 1,
            "tag": "400A1",
            "name": "400M1 — CARRO RODILLOS",
            "plc_ref": "PLC.MOT[10]",
            "vertical_axis": False,
            "drive_category": "vfd",
        }
    ]
    signals = [{"id": 10, "tag": "OUT019_845KM3", "description": "FRENO CARRO", "plc_ref": "PLC.OUT[19]"}]
    res = _detect_sync(drives, signals, [])
    assert res[0]["brake"]["detected"] is True
    assert res[0]["brake"]["confidence"] == "medium"
    assert res[0]["brake"]["sources"][0]["tag"] == "OUT019_845KM3"
    assert res[0]["thermal"]["detected"] is False
    assert res[0]["schematic"] is None

    component = {"title": "-400A1", "section": "+C1", "page": 95}
    cable_list = {"title": "0013 -W400A1", "section": "Plano de cables", "page": 404}
    assert _link_rank("400A1", component) < _link_rank("400A1", cable_list)


def test_drive_detection_endpoint_and_clear_brake_flag():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]
            detection = client.get(f"/api/projects/{pid}/drives/detection")
            assert detection.status_code == 200, detection.text
            body = detection.json()
            assert len(body["drives"]) == 4
            assert body["schematic_document_count"] == 1

            drives = client.get(f"/api/projects/{pid}/drives").json()
            drive = drives[0]
            set_true = client.patch(f"/api/drives/{drive['id']}", json={"brake_ok": True})
            assert set_true.status_code == 200
            assert set_true.json()["brake_ok"] is True
            cleared = client.patch(f"/api/drives/{drive['id']}", json={"brake_ok": None})
            assert cleared.status_code == 200
            assert cleared.json()["brake_ok"] is None
    finally:
        asyncio.run(registry.shutdown_all())


def test_kawasaki_template_defaults_to_port_23():
    from app.services.robot_templates import get_templates

    tpl = next(t for t in get_templates() if t["id"] == "kawasaki")
    assert tpl["default_protocol"] == "ethernet_ip"
    assert tpl["default_port"] == 23

    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]
            created = client.post(
                f"/api/projects/{pid}/robots",
                json={"tag": "KAW-TEST", "brand": "kawasaki", "host": "10.0.0.9"},
            )
            assert created.status_code == 201, created.text
            body = created.json()
            assert body["protocol"] == "ethernet_ip"
            assert body["port"] == 23
    finally:
        asyncio.run(registry.shutdown_all())


def test_hardware_module_designation_persists_and_exports():
    try:
        with TestClient(app) as client:
            demo = client.post("/api/projects/demo")
            assert demo.status_code == 200
            pid = demo.json()["id"]
            hw = client.get(f"/api/projects/{pid}/diagnostics/hardware").json()
            mod = hw["racks"][0]["modules"][1]
            key = mod["module_key"]

            saved = client.put(
                f"/api/projects/{pid}/diagnostics/hardware/designation",
                json={"module_key": key, "designation": "550A1"},
            )
            assert saved.status_code == 200, saved.text
            assert saved.json()["designation"] == "550A1"

            hw2 = client.get(f"/api/projects/{pid}/diagnostics/hardware").json()
            mod2 = next(
                m
                for rack in hw2["racks"]
                for m in rack["modules"]
                if m["module_key"] == key
            )
            assert mod2["designation"] == "550A1"

            exp = client.get(f"/api/projects/{pid}/export-zip")
            assert exp.status_code == 200
            manifest = json.loads(zipfile.ZipFile(io.BytesIO(exp.content)).read("manifest.json"))
            assert any(
                d.get("module_key") == key and d.get("designation") == "550A1"
                for d in manifest.get("hardware_designations", [])
            )

            cleared = client.put(
                f"/api/projects/{pid}/diagnostics/hardware/designation",
                json={"module_key": key, "designation": ""},
            )
            assert cleared.status_code == 200
            hw3 = client.get(f"/api/projects/{pid}/diagnostics/hardware").json()
            mod3 = next(
                m
                for rack in hw3["racks"]
                for m in rack["modules"]
                if m["module_key"] == key
            )
            assert mod3["designation"] == mod3["label"]
    finally:
        asyncio.run(registry.shutdown_all())
