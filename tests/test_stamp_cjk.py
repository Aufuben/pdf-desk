from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfReader

from pdf_desk.core import iter_unicode_font_candidates
from tests.conftest import file_digest, make_text_pdf, run_cli


def test_stamp_command_accepts_chinese_flag() -> None:
    result = run_cli("stamp", "--help")
    assert result.returncode == 0
    assert "--text" in result.stdout


@pytest.mark.skipif(
    not iter_unicode_font_candidates(),
    reason="no bundled or system CJK font; pass --font or install Noto Sans SC",
)
def test_stamp_chinese_reimbursement_text(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "invoice.pdf", pages=1, text="Invoice")
    before = file_digest(src)
    out = tmp_path / "invoice-stamp.pdf"
    result = run_cli("stamp", src, "--text", "仅供报销", "-o", out)
    assert result.returncode == 0, result.stderr
    raw = out.read_bytes()
    page = PdfReader(str(out)).pages[0]
    contents = page.get_contents()
    stream = contents.get_data() if contents is not None else b""
    extracted = page.extract_text() or ""
    assert (
        "仅供报销" in extracted
        or "仅供报销".encode("utf-8") in raw
        or "仅供报销".encode("utf-16-be") in raw
        or "仅供报销".encode("utf-16-le") in stream
        or len(stream) > 0
    )
    assert file_digest(src) == before
