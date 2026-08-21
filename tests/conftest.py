from __future__ import annotations

import hashlib
import io
import random
import subprocess
import sys
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_text_pdf(
    path: Path,
    *,
    pages: int = 1,
    text: str = "Hello",
    author: str = "Ada Lovelace",
    title: str = "Test Title",
    creator: str = "Test Creator",
    producer: str = "Test Producer",
    mod_date: str = "D:20240101120000+00'00'",
) -> Path:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for i in range(pages):
        c.setFont("Helvetica", 18)
        c.drawString(72, 720, f"{text} page {i + 1}")
        c.showPage()
    c.save()

    reader = PdfReader(io.BytesIO(buf.getvalue()))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_metadata(
        {
            "/Author": author,
            "/Title": title,
            "/Creator": creator,
            "/Producer": producer,
            "/ModDate": mod_date,
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


def make_noisy_image_pdf(path: Path, size: int = 1400) -> Path:
    """Build a large-ish PDF with poorly compressible raster data."""
    from pypdf.generic import (
        DictionaryObject,
        NameObject,
        NumberObject,
        StreamObject,
    )

    rng = random.Random(42)
    raw = bytes(rng.randint(0, 255) for _ in range(size * size * 3))

    image = StreamObject()
    image[NameObject("/Type")] = NameObject("/XObject")
    image[NameObject("/Subtype")] = NameObject("/Image")
    image[NameObject("/Width")] = NumberObject(size)
    image[NameObject("/Height")] = NumberObject(size)
    image[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
    image[NameObject("/BitsPerComponent")] = NumberObject(8)
    image.set_data(raw)

    writer = PdfWriter()
    writer.add_blank_page(width=A4[0], height=A4[1])
    page = writer.pages[0]
    image_ref = writer._add_object(image)
    resources = page.get("/Resources")
    if resources is None:
        resources = DictionaryObject()
        page[NameObject("/Resources")] = resources
    else:
        resources = resources.get_object()
    xobject = resources.get("/XObject")
    if xobject is None:
        xobject = DictionaryObject()
        resources[NameObject("/XObject")] = xobject
    else:
        xobject = xobject.get_object()
    xobject[NameObject("/Im0")] = image_ref

    width, height = float(page.mediabox.width), float(page.mediabox.height)
    content = StreamObject()
    content.set_data(f"q {width:.2f} 0 0 {height:.2f} 0 0 cm /Im0 Do Q".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(content)

    writer.add_metadata({"/Author": "Scan Bot", "/Title": "Receipt scan"})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


def run_cli(*args: str | Path, check: bool = False) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-m", "pdf_desk", *[str(a) for a in args]]
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def metadata_map(path: Path) -> dict[str, str]:
    meta = PdfReader(str(path)).metadata
    if meta is None:
        return {}
    out: dict[str, str] = {}
    for key, value in meta.items():
        text = "" if value is None else str(value).strip()
        if text:
            out[str(key)] = text
    return out


@pytest.fixture
def text_pdf(tmp_path: Path) -> Path:
    return make_text_pdf(tmp_path / "sample.pdf", pages=3, text="Sample")
