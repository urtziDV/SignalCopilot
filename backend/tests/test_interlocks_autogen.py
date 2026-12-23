import asyncio

from fastapi.testclient import TestClient

from app.drivers.registry import registry
from app.main import app


def test_interlocks_auto_generate_crud_and_evaluate():
    try:
        with TestClient(app) as client:
            # Create a project with representative industrial DI signals
            proj = client.post(
                "/api/projects",
                json={
                    "name": "Test Interlocks",
                    "connection": {"name": "Mock", "driver_type": "mock", "vendor": "siemens"},
                },
            )
            assert proj.status_code in (200, 201), proj.text
            pid = proj.json()["id"]

            def _add_di(tag: str, desc: str, addr: str, nc: bool = False, safety: bool = False, plc_ref: str = ""):
                r = client.post(
                    f"/api/projects/{pid}/signals",
                    json={
                        "tag": tag,
                        "description": desc,
                        "io_type": "DI",
                        "data_type": "BOOL",
                        "address": addr,
                        "normal_state": "NC" if nc else "NO",
                        "is_safety": safety,
                        "plc_ref": plc_ref,
                    },
                )
                assert r.status_code in (200, 201), r.text
                return r.json()

            s1 = _add_di("IN053_59S1", "SETA EMERGENCIA PUPITRE", "%I1018.0", nc=True, safety=True, plc_ref="PLC.IN[53]")
            _add_di("IN055_272B1", "PUERTA ACCESO ZONA ENF", "%I1020.4", nc=True, plc_ref="PLC.IN[55]")
            _add_di("IN010_AIR", "PRESOSTATO AIRE GENERAL", "%I1001.2", nc=True, plc_ref="PLC.IN[10]")
            _add_di("IN090_ALM", "FALLO VARIADOR CINTA", "%I1010.0", nc=False, plc_ref="PLC.IN[90]")

            # Auto-generate interlock tree
            ag1 = client.post(f"/api/projects/{pid}/diagnostics/interlocks/auto-generate")
            assert ag1.status_code == 200, ag1.text
            d1 = ag1.json()
            assert d1["name"] == "Permisivos de arranque (Auto)"
            assert d1["condition_count"] == 4
            tree_id = d1["id"]

            # Idempotent upsert when called again
            ag2 = client.post(f"/api/projects/{pid}/diagnostics/interlocks/auto-generate")
            assert ag2.status_code == 200
            assert ag2.json()["id"] == tree_id

            # PATCH auto-generated tree (rename + modify conditions)
            patched = client.patch(
                f"/api/projects/{pid}/diagnostics/interlocks/{tree_id}",
                json={
                    "name": "Permisivos JUNO Editado",
                    "tree": {
                        "id": "root-auto",
                        "label": "Permisivos JUNO Editado",
                        "op": "AND",
                        "children": [
                            {
                                "id": "grp-safety",
                                "label": "Seguridad",
                                "op": "AND",
                                "children": [
                                    {"id": f"sig-{s1['id']}", "label": "Seta OK", "signal_id": s1["id"], "expected_value": True}
                                ],
                            }
                        ],
                    },
                },
            )
            assert patched.status_code == 200, patched.text
            assert patched.json()["name"] == "Permisivos JUNO Editado"
            assert len(patched.json()["tree"]["children"][0]["children"]) == 1

            # Evaluate tree -> returns plc_ref on leaves
            ev = client.get(f"/api/projects/{pid}/diagnostics/interlocks/{tree_id}/evaluate")
            assert ev.status_code == 200, ev.text
            ev_data = ev.json()
            assert "root" in ev_data
            all_leaves = [ch for grp in ev_data["root"]["children"] for ch in grp["children"]]
            assert any(lf.get("plc_ref") == "PLC.IN[53]" for lf in all_leaves)

            # Custom create + delete
            custom = client.post(
                f"/api/projects/{pid}/diagnostics/interlocks",
                json={
                    "name": "Arranque Manual",
                    "description": "Prueba custom",
                    "tree": {
                        "id": "r",
                        "label": "Manual",
                        "op": "AND",
                        "children": [{"id": "c1", "label": "Seta", "signal_id": s1["id"], "expected_value": True}],
                    },
                },
            )
            assert custom.status_code == 201
            cid = custom.json()["id"]
            assert client.delete(f"/api/projects/{pid}/diagnostics/interlocks/{cid}").status_code == 204
    finally:
        asyncio.run(registry.shutdown_all())
