import io
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.db.models import SchematicDocument
from app.main import app
from app.services.schematic_indexer import index_schematic_pdf, lookup_schematic_matches


def _build_synthetic_schematic_pdf() -> bytes:
    writer = PdfWriter()
    for _ in range(6):
        writer.add_blank_page(width=842, height=595)

    writer.add_outline_item("0001 PORTADA", 0)
    c1 = writer.add_outline_item("C1 ARMARIO PALETIZADO", 1)
    writer.add_outline_item("0009 +C1 NODOS ASI", 2, parent=c1)
    writer.add_outline_item("0059 +C1 SERIE EMERGENCIAS", 3, parent=c1)
    writer.add_outline_item("0145 +C1 TRA2397", 4, parent=c1)
    writer.add_outline_item("0316 +C1 SERVO GARRA", 5, parent=c1)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_schematic_indexer_and_lookup(tmp_path: Path):
    pdf_path = tmp_path / "synthetic_schematic.pdf"
    pdf_path.write_bytes(_build_synthetic_schematic_pdf())

    idx = index_schematic_pdf(pdf_path)
    assert idx["page_count"] == 6
    assert idx["bookmark_count"] == 6

    import json

    doc = SchematicDocument(
        id=1,
        project_id=1,
        filename="synthetic_schematic.pdf",
        stored_path=str(pdf_path),
        file_size_bytes=pdf_path.stat().st_size,
        page_count=idx["page_count"],
        bookmark_count=idx["bookmark_count"],
        bookmarks_json=json.dumps(idx["bookmarks"]),
    )

    # Servo tag 316M1 -> sheet 0316 (page 6)
    m_servo = lookup_schematic_matches([doc], query="316M1")
    assert len(m_servo) >= 1
    assert m_servo[0]["page"] == 6
    assert "SERVO GARRA" in m_servo[0]["title"]

    # Signal tag IN001_59S1 -> sheet 0059 (page 4)
    m_emerg = lookup_schematic_matches([doc], query="IN001_59S1", wire_number="59S1")
    assert len(m_emerg) >= 1
    assert m_emerg[0]["page"] == 4
    assert "0059" in m_emerg[0]["title"]

    # ASi bus lookup -> sheet 0009 (page 3)
    m_asi = lookup_schematic_matches([doc], query="806A1", bus_type="ASI", bus_node="1-1")
    assert len(m_asi) >= 1
    assert m_asi[0]["page"] == 3
    assert "NODOS ASI" in m_asi[0]["title"]


def test_schematics_api_lifecycle():
    pdf_bytes = _build_synthetic_schematic_pdf()
    with TestClient(app) as client:
        proj = client.post("/api/projects", json={"name": "Schematic API Test"}).json()
        pid = proj["id"]

        r_up = client.post(
            f"/api/projects/{pid}/schematics",
            files={"file": ("TEST_ESQUEMA.pdf", pdf_bytes, "application/pdf")},
        )
        assert r_up.status_code == 200
        doc = r_up.json()
        doc_id = doc["id"]
        assert doc["page_count"] == 6
        assert doc["bookmark_count"] == 6

        r_list = client.get(f"/api/projects/{pid}/schematics")
        assert r_list.status_code == 200
        assert any(d["id"] == doc_id for d in r_list.json())

        r_bm = client.get(f"/api/schematics/{doc_id}/bookmarks", params={"q": "SERVO"})
        assert r_bm.status_code == 200
        assert len(r_bm.json()) == 1
        assert r_bm.json()[0]["page"] == 6

        r_look = client.get(f"/api/projects/{pid}/schematics/lookup", params={"q": "316M1"})
        assert r_look.status_code == 200
        assert r_look.json()[0]["page"] == 6

        r_file = client.get(f"/api/schematics/{doc_id}/file")
        assert r_file.status_code == 200
        assert r_file.headers["content-type"] == "application/pdf"
        assert r_file.content.startswith(b"%PDF")

        r_del = client.delete(f"/api/schematics/{doc_id}")
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] is True

        client.delete(f"/api/projects/{pid}")
