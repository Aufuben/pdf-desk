from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from tests.conftest import (
    file_digest,
    make_noisy_image_pdf,
    make_text_pdf,
    metadata_map,
    run_cli,
)


def test_merge_two_pdfs_adds_page_counts(tmp_path: Path) -> None:
    a = make_text_pdf(tmp_path / "a.pdf", pages=2, text="A")
    b = make_text_pdf(tmp_path / "b.pdf", pages=3, text="B")
    before_a, before_b = file_digest(a), file_digest(b)
    out = tmp_path / "merged.pdf"

    result = run_cli("merge", a, b, "-o", out)
    assert result.returncode == 0, result.stderr
    assert len(PdfReader(str(out)).pages) == 5
    assert file_digest(a) == before_a
    assert file_digest(b) == before_b
    meta = metadata_map(out)
    assert "/Author" not in meta
    assert "/Title" not in meta


def test_split_selected_pages(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "in.pdf", pages=5, text="SplitMe")
    before = file_digest(src)
    out_dir = tmp_path / "pages"

    result = run_cli("split", src, "--pages", "1-3,5", "-o", out_dir)
    assert result.returncode == 0, result.stderr
    produced = sorted(out_dir.glob("*.pdf"))
    assert [p.name for p in produced] == [
        "in_p001.pdf",
        "in_p002.pdf",
        "in_p003.pdf",
        "in_p005.pdf",
    ]
    assert all(len(PdfReader(str(p)).pages) == 1 for p in produced)
    assert "page 1" in (PdfReader(str(produced[0])).pages[0].extract_text() or "")
    assert "page 5" in (PdfReader(str(produced[-1])).pages[0].extract_text() or "")
    assert file_digest(src) == before


def test_rotate_selected_page(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "in.pdf", pages=3, text="Rotate")
    before = file_digest(src)
    out = tmp_path / "rotated.pdf"

    result = run_cli("rotate", src, "--pages", "2", "--degrees", "90", "-o", out)
    assert result.returncode == 0, result.stderr
    pages = PdfReader(str(out)).pages
    assert pages[0].rotation % 360 == 0
    assert pages[1].rotation % 360 == 90
    assert pages[2].rotation % 360 == 0
    assert file_digest(src) == before


def test_strip_meta_removes_author_and_standard_fields(tmp_path: Path) -> None:
    src = make_text_pdf(
        tmp_path / "meta.pdf",
        pages=1,
        author="Secret Author",
        title="Secret Title",
        creator="Secret Creator",
        producer="Secret Producer",
        mod_date="D:20240202151515+00'00'",
    )
    before = file_digest(src)
    src_meta = metadata_map(src)
    assert src_meta.get("/Author") == "Secret Author"
    out = tmp_path / "clean.pdf"

    result = run_cli("strip-meta", src, "-o", out)
    assert result.returncode == 0, result.stderr
    meta = metadata_map(out)
    for key in ("/Author", "/Title", "/Creator", "/Producer", "/ModDate"):
        assert key not in meta, f"{key} still present: {meta}"
    assert file_digest(src) == before
    assert file_digest(src) != file_digest(out)


def test_stamp_adds_visible_content(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "in.pdf", pages=2, text="Body")
    before = file_digest(src)
    out = tmp_path / "stamped.pdf"

    result = run_cli("stamp", src, "--text", "CONFIDENTIAL", "-o", out)
    assert result.returncode == 0, result.stderr
    reader = PdfReader(str(out))
    assert len(reader.pages) == 2
    extracted = "\n".join((page.extract_text() or "") for page in reader.pages)
    raw = out.read_bytes()
    contents = b""
    for page in reader.pages:
        stream = page.get_contents()
        if stream is not None:
            contents += stream.get_data()
    assert (
        "CONFIDENTIAL" in extracted
        or b"CONFIDENTIAL" in contents
        or b"CONFIDENTIAL" in raw
    )
    assert len(contents) > 0
    assert file_digest(src) == before


def test_input_files_unchanged_across_commands(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "keep.pdf", pages=2, author="Keep Me")
    other = make_text_pdf(tmp_path / "other.pdf", pages=1, text="Other")
    before_src, before_other = file_digest(src), file_digest(other)

    commands = [
        ["merge", src, other, "-o", tmp_path / "m.pdf"],
        ["split", src, "--pages", "1", "-o", tmp_path / "split-out"],
        ["rotate", src, "--pages", "1", "--degrees", "180", "-o", tmp_path / "r.pdf"],
        ["strip-meta", src, "-o", tmp_path / "s.pdf"],
        ["stamp", src, "--text", "DRAFT", "-o", tmp_path / "w.pdf"],
    ]
    for args in commands:
        result = run_cli(*args)
        assert result.returncode == 0, result.stderr
        assert file_digest(src) == before_src
        assert file_digest(other) == before_other


def test_refuses_to_overwrite_input(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "same.pdf", pages=1)
    before = file_digest(src)
    result = run_cli("strip-meta", src, "-o", src)
    assert result.returncode != 0
    assert file_digest(src) == before
    assert "overwrite" in (result.stderr + result.stdout).lower()


def test_compress_shrinks_image_pdf_or_explains_failure(tmp_path: Path) -> None:
    src = make_noisy_image_pdf(tmp_path / "scan.pdf")
    before = file_digest(src)
    out = tmp_path / "scan-small.pdf"

    result = run_cli("compress", src, "-o", out)
    assert result.returncode == 0, result.stderr
    assert out.exists()
    assert out.stat().st_size < src.stat().st_size
    assert file_digest(src) == before
    assert "/Author" not in metadata_map(out)

    tiny = make_text_pdf(tmp_path / "tiny.pdf", pages=1, text="Tiny")
    clean = tmp_path / "tiny-clean.pdf"
    assert run_cli("strip-meta", tiny, "-o", clean).returncode == 0
    packed = tmp_path / "tiny-packed.pdf"
    first_tiny = run_cli("compress", clean, "-o", packed)
    if first_tiny.returncode == 0:
        second = run_cli("compress", packed, "-o", tmp_path / "tiny-2.pdf")
        assert second.returncode != 0
        assert "could not shrink" in (second.stderr + second.stdout).lower()
    else:
        assert "could not shrink" in (first_tiny.stderr + first_tiny.stdout).lower()
