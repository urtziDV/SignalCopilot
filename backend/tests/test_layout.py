from pathlib import Path

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.services.layout_extractor import extract_layout_positions, layout_page_candidates


def test_layout_api_demo_auto_positions_and_manual_save():
    with TestClient(app) as client:
        demo = client.post("/api/projects/demo")
        assert demo.status_code == 200
        pid = demo.json()["id"]

        res = client.get(f"/api/projects/{pid}/layout")
        assert res.status_code == 200
        data = res.json()
        assert data["summary"]["signals"] == 30
        assert data["summary"]["elements"] == 12
        assert data["summary"]["drives"] == 4
        assert data["summary"]["robots"] == 2
        assert data["summary"]["total"] == len(data["nodes"])
        first = data["nodes"][0]
        assert first["kind"] == "signal"
        assert 0 <= first["x"] <= 1000 and 0 <= first["y"] <= 1000
        assert first["source"] == "auto"

        saved = client.put(
            f"/api/projects/{pid}/layout/positions",
            json={"positions": [{"node_key": first["node_key"], "x": 123, "y": 456, "z": 0}]},
        )
        assert saved.status_code == 200
        assert saved.json()["saved"] == 1

        refreshed = client.get(f"/api/projects/{pid}/layout").json()
        moved = next(n for n in refreshed["nodes"] if n["node_key"] == first["node_key"])
        assert (moved["x"], moved["y"]) == (123, 456)
        assert moved["source"] == "manual"
        assert refreshed["summary"]["positioned"] == 1

        reset = client.delete(f"/api/projects/{pid}/layout/positions")
        assert reset.status_code == 200
        assert client.get(f"/api/projects/{pid}/layout").json()["summary"]["positioned"] == 0


def test_layout_extractor_reads_tags_with_normalised_coordinates(tmp_path: Path):
    pdf = tmp_path / "layout.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(800, 600))
    c.setFont("Helvetica", 12)
    c.drawString(100, 400, "-406B4")
    c.drawString(300, 200, "-44B1")
    c.save()

    positions, stats = extract_layout_positions(
        [{"doc_id": 7, "path": str(pdf), "page": 1, "title": "LAYOUT INSTALACION"}],
        {"signal:1": ["406B4"], "signal:2": ["44B1"]},
    )
    assert set(positions) == {"signal:1", "signal:2"}
    assert positions["signal:1"]["page"] == 1
    assert positions["signal:1"]["doc_id"] == 7
    assert 0 <= positions["signal:1"]["x"] <= 1000
    assert 0 <= positions["signal:1"]["y"] <= 1000
    assert stats[0]["matches"] == 2
    assert layout_page_candidates(
        [
            {"title": "LAYOUT INSTALACION", "section": "Armarios", "page": 149},
            {"title": "0002 +C1 LAYOUT INTERIOR C1", "section": "Armarios", "page": 140},
            {"title": "0006 FOTOCELULAS", "section": "LAYOUT INSTALACION", "page": 155},
        ]
    ) == [
        {"page": 149, "title": "LAYOUT INSTALACION", "section": "Armarios"},
        {"page": 155, "title": "0006 FOTOCELULAS", "section": "LAYOUT INSTALACION"},
    ]
