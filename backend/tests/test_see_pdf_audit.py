from io import BytesIO

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.services.see_pdf_auditor import audit_see_electrical_pdf


def _make_pdf(pages: list[list[str]], valve_bookmarks: list[tuple[str, int]]) -> bytes:
    """Create a small synthetic SEE Electrical-like PDF with valve bookmarks."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for page_index, lines in enumerate(pages, start=1):
        y = 800
        for line in lines:
            pdf.drawString(40, y, line)
            y -= 18
        for title, bookmark_page in valve_bookmarks:
            if bookmark_page == page_index:
                key = f"bm_{title}_{page_index}"
                pdf.bookmarkPage(key)
                pdf.addOutlineEntry(title, key, level=0)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _make_positioned_valve_pdf(
    first_direction: str,
    first_marker: str,
    second_direction: str,
    second_marker: str,
) -> bytes:
    """Create a PDF where wire .1/.2 share x positions with their direction labels."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(40, 800, "Esquemas de circuitos")
    pdf.drawString(40, 780, "-58QC1")
    pdf.drawString(100, 740, f"{first_direction} ({first_marker})")
    pdf.drawString(250, 740, f"{second_direction} ({second_marker})")
    pdf.drawString(100, 720, "- W58QC1.1")
    pdf.drawString(250, 720, "- W58QC1.2")
    pdf.bookmarkPage("coil_valve")
    pdf.addOutlineEntry("-58QC1", "coil_valve", level=0)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _make_cable_pdf(pages: list[list[str]]) -> bytes:
    """Create a synthetic PDF with a 'Lista de cables' outline section and children."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for page_index, lines in enumerate(pages, start=1):
        y = 800
        for line in lines:
            pdf.drawString(40, y, line)
            y -= 18
        if page_index == 1:
            pdf.bookmarkPage("cable_parent")
            pdf.addOutlineEntry("Lista de cables", "cable_parent", level=0)
        child_key = f"cable_page_{page_index}"
        pdf.bookmarkPage(child_key)
        pdf.addOutlineEntry(f"{page_index:04d}", child_key, level=1)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _page(
    blocks: list[tuple[str, str, str | None, str | None, str | None, list[str]]]
) -> list[str]:
    """Build page text. Each block: (tag, avance, avance_mark, retroceso, retroceso_mark, wires)."""
    lines = ["Esquemas de circuitos"]
    for tag, avance, avance_mark, retroceso, retroceso_mark, wires in blocks:
        lines.extend([f"-{tag}", "A1A2"])
        if avance:
            lines.extend(["AVANCE", f"CILINDRO {avance} {avance_mark or ''}".rstrip()])
        if retroceso:
            lines.extend(["RETROCESO", f"CILINDRO {retroceso} {retroceso_mark or ''}".rstrip()])
        lines.extend([f"- W{w}" for w in wires])
    return lines


def test_see_pdf_polarity_and_endpoint_history():
    pdf_bytes = _make_pdf(
        [_page([("58QC1", "CIERRE INFERIOR", "(+)", "CIERRE INFERIOR", "(+)", ["58QC1.1", "58QC1.2"])])],
        [("-58QC1", 1)],
    )
    report = audit_see_electrical_pdf("scheme.pdf", pdf_bytes)
    assert report["source_type"] == "see_pdf"
    assert any(
        f["category"] == "NEUMATICA_POLARIDAD" and f["tag"] == "58QC1" and f["severity"] == "CRITICAL"
        for f in report["findings"]
    )
    assert report["summary"]["checked_valves"] == 1

    with TestClient(app) as client:
        pid = client.post("/api/projects/demo").json()["id"]
        response = client.post(
            f"/api/projects/{pid}/audit/see-pdf",
            files={"file": ("esquema.pdf", pdf_bytes, "application/pdf")},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["source_type"] == "see_pdf"
        assert body["summary"]["critical"] >= 1
        critical = next(item for item in body["findings"] if item["category"] == "NEUMATICA_POLARIDAD")
        assert isinstance(critical.get("page"), int) and critical["page"] == 1
        assert isinstance(critical.get("doc_id"), int)
        schematics = client.get(f"/api/projects/{pid}/schematics").json()
        assert any(doc["id"] == critical["doc_id"] for doc in schematics)

        # Re-auditing the same bytes reuses the indexed schematic.
        response2 = client.post(
            f"/api/projects/{pid}/audit/see-pdf",
            files={"file": ("esquema.pdf", pdf_bytes, "application/pdf")},
        )
        assert response2.status_code == 200
        assert response2.json()["schematic_doc_id"] == body["schematic_doc_id"]
        schematics_after = client.get(f"/api/projects/{pid}/schematics").json()
        assert len([doc for doc in schematics_after if doc["filename"] == "esquema.pdf"]) == 1

        # An already indexed project schematic can be audited without uploading it again.
        existing = client.post(
            f"/api/projects/{pid}/audit/see-pdf/existing",
            params={"doc_id": critical["doc_id"]},
        )
        assert existing.status_code == 200
        existing_body = existing.json()
        assert existing_body["schematic_doc_id"] == critical["doc_id"]
        assert any(
            item["category"] == "NEUMATICA_POLARIDAD" and item.get("doc_id") == critical["doc_id"]
            for item in existing_body["findings"]
        )

        history = client.get(f"/api/projects/{pid}/audit/history").json()
        assert any(item["source_type"] == "see_pdf" and item["filename"] == "esquema.pdf" for item in history)


def test_see_pdf_correct_and_missing_wire():
    good = _make_pdf(
        [_page([("57QC1", "DOBLADO", "(+)", "DOBLADO", "(-)", ["57QC1.1", "57QC1.2"])])],
        [("-57QC1", 1)],
    )
    report = audit_see_electrical_pdf("good.pdf", good)
    assert not any(f["category"].startswith("NEUMATICA") for f in report["findings"])

    missing_wire = _make_pdf(
        [_page([("57QC1", "DOBLADO", "(+)", "DOBLADO", "(-)", ["57QC1.1"])])],
        [("-57QC1", 1)],
    )
    report = audit_see_electrical_pdf("missing-wire.pdf", missing_wire)
    assert any(f["category"] == "NEUMATICA_HILO" and f["severity"] == "WARNING" for f in report["findings"])


def test_see_pdf_duplicate_valve_wire():
    pdf_bytes = _make_pdf(
        [
            _page(
                [
                    ("57QC1", "DOBLADO", "(+)", "DOBLADO", "(-)", ["57QC1.1", "57QC1.2"]),
                    ("58QC1", "CIERRE", "(+)", "CIERRE", "(-)", ["57QC1.1", "58QC1.2"]),
                ]
            )
        ],
        [("-57QC1", 1), ("-58QC1", 1)],
    )
    report = audit_see_electrical_pdf("duplicate.pdf", pdf_bytes)
    assert any(f["category"] == "NEUMATICA_HILO_DUPLICADO" and f["severity"] == "CRITICAL" for f in report["findings"])


def test_see_pdf_ignores_sensor_blocks_and_handles_wires_before_valve():
    # The wire labels are printed before the valve symbol, as in SEE Electrical
    # layouts, while a detector block uses similar direction words but is not a
    # valve and must not be audited by the pneumatic polarity rule.
    lines = [
        "Esquemas de circuitos",
        "- W57QC1.1",
        "- W57QC1.2",
        "-57QC1",
        "A1A2",
        "ADELANTE (+)",
        "ATRAS (-)",
        "-57BM5",
        "AVANCE (+)",
        "RETROCESO (+)",
    ]
    pdf_bytes = _make_pdf([lines], [("-57QC1", 1)])
    report = audit_see_electrical_pdf("sensor.pdf", pdf_bytes)
    assert not any(f["category"].startswith("NEUMATICA") for f in report["findings"])


def test_see_pdf_checks_subir_bajar_and_abrir_cerrar():
    valid = [
        "Esquemas de circuitos",
        "- W57QC1.1",
        "- W57QC1.2",
        "-57QC1",
        "SUBIR",
        "CILINDRO (+)",
        "BAJAR",
        "CILINDRO (-)",
    ]
    report = audit_see_electrical_pdf(
        "up-down.pdf", _make_pdf([valid], [("-57QC1", 1)])
    )
    assert not any(f["category"].startswith("NEUMATICA") for f in report["findings"])

    wrong = [
        "Esquemas de circuitos",
        "- W57QC1.1",
        "- W57QC1.2",
        "-57QC1",
        "ABRIR",
        "PINZA (+)",
        "CERRAR",
        "PINZA (+)",
    ]
    report = audit_see_electrical_pdf(
        "open-close.pdf", _make_pdf([wrong], [("-57QC1", 1)])
    )
    assert any(
        f["category"] == "NEUMATICA_POLARIDAD" and "ABRIR/CERRAR" in f["message"]
        for f in report["findings"]
    )

    reversed_take = [
        "Esquemas de circuitos",
        "- W57QC1.1",
        "- W57QC1.2",
        "-57QC1",
        "SACAR",
        "CILINDRO (-)",
        "RECOGER",
        "CILINDRO (+)",
    ]
    report = audit_see_electrical_pdf(
        "take-return.pdf", _make_pdf([reversed_take], [("-57QC1", 1)])
    )
    assert any(
        f["category"] == "NEUMATICA_POLARIDAD" and "SACAR/RECOGER" in f["message"]
        for f in report["findings"]
    )


def test_see_pdf_reports_wire_prefix_mismatch():
    lines = [
        "Esquemas de circuitos",
        "-124QC1",
        "- W122QC1.1",
        "- W122QC1.2",
        "SUBIR",
        "CILINDRO (+)",
        "BAJAR",
        "CILINDRO (-)",
    ]
    report = audit_see_electrical_pdf(
        "wire-mismatch.pdf", _make_pdf([lines], [("-124QC1", 1)])
    )
    assert any(
        f["category"] == "NEUMATICA_HILO"
        and f["severity"] == "CRITICAL"
        and "W122QC1" in f["message"]
        for f in report["findings"]
    )


def test_see_pdf_audits_cable_list_duplicates_and_unparsed_rows():
    pages = [
        [
            "Lista de cables-mangueras",
            "+C1 -W1 +C1-X1 +C1-Y1",
            "+C1 -W1 +C1-X2 +C1-Y2",
            "+C2 -W10 +C2-X3 +C2-Y3",
            "+C2 SIN-HILO",
        ],
        [
            "+C2 -W2 +C2-X4 +C2-Y4",
            "+C2 -W1 +C2-X5 +C2-Y5",
        ],
    ]
    report = audit_see_electrical_pdf("cables.pdf", _make_cable_pdf(pages))
    assert any(
        f["category"] == "ELECTRICO_CABLE_DUPLICADO"
        and f["severity"] == "CRITICAL"
        and f["tag"] == "W1"
        for f in report["findings"]
    )
    assert any(
        f["category"] == "ELECTRICO_CABLE_REPETIDO"
        and f["severity"] == "WARNING"
        and f["tag"] == "W1"
        for f in report["findings"]
    )
    assert any(f["category"] == "ELECTRICO_CABLE_SIN_IDENTIFICAR" for f in report["findings"])
    summary = report["summary"]
    assert summary["cable_list_rows"] == 5
    assert summary["cable_same_location_duplicates"] == 1
    assert summary["cable_cross_location_repeats"] == 1
    assert summary["cable_unparsed_rows"] == 1


def test_see_pdf_coil_1_must_be_positive_and_coil_2_negative():
    wrong = _make_positioned_valve_pdf("AVANCE", "+", "RETROCESO", "+")
    report = audit_see_electrical_pdf("coil-wrong.pdf", wrong)
    assert any(
        f["category"] == "NEUMATICA_BOBINA"
        and f["severity"] == "CRITICAL"
        and f["tag"] == "58QC1"
        for f in report["findings"]
    )

    correct = _make_positioned_valve_pdf("AVANCE", "+", "RETROCESO", "-")
    report = audit_see_electrical_pdf("coil-correct.pdf", correct)
    assert not any(f["category"] == "NEUMATICA_BOBINA" for f in report["findings"])

    crossed = _make_positioned_valve_pdf("AVANCE", "-", "RETROCESO", "+")
    report = audit_see_electrical_pdf("coil-crossed.pdf", crossed)
    assert any(f["category"] == "NEUMATICA_BOBINA" for f in report["findings"])


def test_see_pdf_rejects_non_pdf():
    with TestClient(app) as client:
        pid = client.post("/api/projects/demo").json()["id"]
        response = client.post(
            f"/api/projects/{pid}/audit/see-pdf",
            files={"file": ("not-a-pdf.txt", b"hello", "text/plain")},
        )
        assert response.status_code == 400
