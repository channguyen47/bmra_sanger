"""Generate a deterministic, explicitly synthetic six-project seed bundle."""
from __future__ import annotations

import json
import struct
import textwrap
import zlib
import zipfile
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
PROJECTS = [
    ("campus-water-quality-survey", "Campus Water Quality Survey", "completed", "2026-01-15", "2026-06-15",
     "A classroom demonstration of sampling design and basic water-quality measurements at fictional campus sites.",
     "Compare five simulated sampling sites using pH and turbidity observations.",
     "Students assembled a synthetic table, checked units, and plotted summary values. No real water samples were collected.",
     "The simulated sites showed modest variation. This illustration does not support a claim about actual drinking-water safety.",
     (38, 60, 44, 72, 55), ("Demo Student 01", "Demo Supervisor A")),
    ("yeast-growth-temperature", "Yeast Growth at Different Temperatures", "completed", "2026-02-01", "2026-07-01",
     "A teaching example showing how temperature may be compared in a simple microbial growth experiment.",
     "Design a controlled comparison and explain how replicate measurements would be summarized.",
     "Synthetic optical-density readings were generated for five temperature conditions. No live cultures were used.",
     "The sample chart peaks at a middle condition by design; it is demonstration data, not an experimental finding.",
     (20, 42, 75, 52, 18), ("Demo Student 02", "Demo Supervisor A")),
    ("seedling-drought-response", "Seedling Drought Response", "ongoing", "2026-03-10", None,
     "A mock plant-science project that illustrates a watering schedule and growth-measurement plan.",
     "Compare simulated leaf-length trajectories under three fictional watering schedules.",
     "The example dataset was generated to practice plotting and reporting uncertainty. No plant observations are included.",
     "The project is ongoing in the demonstration catalogue; all displayed numbers are invented for interface testing.",
     (67, 54, 43, 32, 25), ("Demo Student 03", "Demo Supervisor B")),
    ("gene-annotation-workflow", "Introductory Gene Annotation Workflow", "completed", "2026-01-20", "2026-05-30",
     "A bioinformatics teaching project about documenting reference sequences and annotation decisions.",
     "Create a transparent annotation workflow using non-identifiable toy sequences.",
     "Students compared fictional short sequence features and recorded how each label was assigned.",
     "The example illustrates provenance and review steps. It is not a clinical interpretation or a validated gene call.",
     (35, 49, 63, 57, 78), ("Demo Student 04", "Demo Supervisor B")),
    ("biosensor-calibration-demo", "Biosensor Calibration Demonstration", "planned", "2027-02-01", None,
     "A proposed engineering exercise for visualizing a calibration curve with fabricated measurements.",
     "Describe calibration standards, controls, and a simple acceptance check.",
     "The graph and document use made-up instrument response values solely to test the portal display.",
     "This planned project has no collected data or performance claim.",
     (15, 31, 48, 66, 82), ("Demo Student 05", "Demo Supervisor C")),
    ("laboratory-waste-sorting", "Laboratory Waste Sorting Education", "ongoing", "2026-04-05", None,
     "A student education concept for presenting clear categories of routine laboratory waste.",
     "Prototype an educational poster and compare fictional quiz scores before and after reading it.",
     "The poster and chart contain generic categories and simulated quiz values; they are not institutional disposal instructions.",
     "The displayed example suggests how an exhibition page can combine an image and report without personal data.",
     (28, 39, 56, 69, 77), ("Demo Student 06", "Demo Supervisor C")),
]


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)


def chart_png(values: tuple[int, ...], hue: int) -> bytes:
    width, height = 480, 280
    rows = []
    color = ((32 + hue * 17) % 150, (75 + hue * 11) % 130 + 75, (110 + hue * 7) % 120 + 90)
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            rgb = (250, 252, 253)
            if 30 <= x < 450 and 30 <= y < 52:
                rgb = color
            if 40 <= x < 445 and 62 <= y < 240 and (x == 40 or y == 240):
                rgb = (105, 125, 135)
            for i, value in enumerate(values):
                left = 63 + i * 78
                if left <= x < left + 45 and 238 - value * 2 <= y < 238:
                    rgb = color
            row.extend(rgb)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def pdf(title: str, abstract: str) -> bytes:
    lines = ["SYNTHETIC DEMONSTRATION PROJECT", title, "", *textwrap.wrap(abstract, width=60),
             "", "All content and chart values in this file are fictional."]
    def pdf_text(value: str) -> str:
        return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "BT /F1 13 Tf 48 780 Td 18 TL " + " ".join(
        f"({pdf_text(line)}) Tj T*" for line in lines) + " ET"
    body = stream.encode("latin-1")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream"]
    output = bytearray(b"%PDF-1.4\n"); positions = [0]
    for index, obj in enumerate(objects, 1):
        positions.append(len(output)); output.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(output); output.extend(f"xref\n0 {len(positions)}\n0000000000 65535 f \n".encode())
    for position in positions[1:]: output.extend(f"{position:010} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(positions)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(output)


def docx(title: str) -> bytes:
    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        archive.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>' + escape(title) + '</w:t></w:r></w:p><w:p><w:r><w:t>Synthetic demonstration content only.</w:t></w:r></w:p></w:body></w:document>')
    return out.getvalue()


def generate(root: Path = ROOT) -> None:
    for index, (slug, title, status, start, end, abstract, objective, methods, result, bars, people) in enumerate(PROJECTS):
        folder = root / "projects" / slug
        (folder / "sections").mkdir(parents=True, exist_ok=True)
        (folder / "assets").mkdir(exist_ok=True)
        sections = [
            ("Background", abstract), ("Objectives", objective),
            ("Methodology", methods), ("Results and conclusions", result),
        ]
        for order, (heading, content) in enumerate(sections):
            (folder / "sections" / f"{order:02d}-{heading.lower().replace(' ', '-')}.md").write_text(
                f"# {heading}\n\n{content}\n", encoding="utf-8")
        (folder / "assets" / "overview.png").write_bytes(chart_png(bars, index))
        (folder / "assets" / "project-summary.pdf").write_bytes(pdf(title, abstract))
        assets = [
            {"path": "assets/overview.png", "label": "Synthetic overview chart", "kind": "graphic", "media_type": "image/png"},
            {"path": "assets/project-summary.pdf", "label": "Demonstration project summary", "kind": "document", "media_type": "application/pdf"},
        ]
        if index == 3:
            (folder / "assets" / "project-notes.docx").write_bytes(docx(title))
            assets.append({"path": "assets/project-notes.docx", "label": "Demonstration notes", "kind": "supplement",
                           "media_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"})
        manifest = {
            "title": title, "slug": slug, "abstract": abstract, "research_status": status,
            "publication_status": "published", "start_date": start, "end_date": end,
            "members": [
                {"name": people[0], "affiliation": "BMRA Demo Programme", "academic_title": "", "role": "student", "display_order": 0},
                {"name": people[1], "affiliation": "BMRA Demo Programme", "academic_title": "Dr.", "role": "supervisor", "display_order": 1},
            ],
            "sections": [{"heading": heading, "path": f"sections/{order:02d}-{heading.lower().replace(' ', '-')}.md", "display_order": order}
                         for order, (heading, _) in enumerate(sections)],
            "assets": assets,
            "links": [{"label": "About this synthetic example", "url": "https://example.org/", "display_order": 0}],
        }
        (folder / "project.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate()
