from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfReader

from pdf_desk.cli import main
from pdf_desk.gui import extra_option_keys, run_operation, to_absolute_path
from tests.conftest import file_digest, make_text_pdf, metadata_map, run_cli


def test_help_lists_gui_command() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    assert "gui" in result.stdout.lower()


def test_gui_help_does_not_require_paths() -> None:
    result = run_cli("gui", "--help")
    assert result.returncode == 0
    assert "graphical" in result.stdout.lower() or "gui" in result.stdout.lower()


def test_gui_command_launches_window(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[int] = []

    def fake_launch() -> int:
        called.append(1)
        return 0

    monkeypatch.setattr("pdf_desk.gui.launch", fake_launch)
    assert main(["gui"]) == 0
    assert called == [1]


def test_to_absolute_path_is_always_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    relative = Path("notes.pdf")
    relative.write_bytes(b"%PDF-1.4")
    resolved = to_absolute_path(str(relative))
    assert Path(resolved).is_absolute()
    assert resolved == str(relative.resolve())


def test_extra_options_only_when_needed() -> None:
    assert extra_option_keys("merge") == ()
    assert extra_option_keys("compress") == ()
    assert extra_option_keys("strip-meta") == ()
    assert extra_option_keys("split") == ("pages",)
    assert extra_option_keys("rotate") == ("pages", "degrees")
    assert extra_option_keys("stamp") == ("text",)


def test_gui_merge_uses_same_core_as_cli(tmp_path: Path) -> None:
    a = make_text_pdf(tmp_path / "a.pdf", pages=2, text="A")
    b = make_text_pdf(tmp_path / "b.pdf", pages=1, text="B")
    before_a, before_b = file_digest(a), file_digest(b)
    out = tmp_path / "merged.pdf"

    written = run_operation(
        "merge",
        inputs=[a, b],
        output=out,
    )

    assert written == out.resolve()
    assert len(PdfReader(str(out)).pages) == 3
    assert file_digest(a) == before_a
    assert file_digest(b) == before_b
    assert "/Author" not in metadata_map(out)


def test_gui_split_rotate_stamp_match_cli(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "in.pdf", pages=3, text="Body")
    before = file_digest(src)

    split_dir = tmp_path / "pages"
    written = run_operation("split", inputs=[src], output=split_dir, pages="1,3")
    assert [p.name for p in written] == ["in_p001.pdf", "in_p003.pdf"]

    rotated = tmp_path / "rotated.pdf"
    run_operation("rotate", inputs=[src], output=rotated, pages="2", degrees=90)
    pages = PdfReader(str(rotated)).pages
    assert pages[0].rotation % 360 == 0
    assert pages[1].rotation % 360 == 90

    stamped = tmp_path / "stamped.pdf"
    run_operation("stamp", inputs=[src], output=stamped, text="CONFIDENTIAL")
    raw = stamped.read_bytes()
    assert b"CONFIDENTIAL" in raw or "CONFIDENTIAL" in (
        PdfReader(str(stamped)).pages[0].extract_text() or ""
    )

    assert file_digest(src) == before


def test_gui_strip_meta_and_compress(tmp_path: Path) -> None:
    src = make_text_pdf(tmp_path / "meta.pdf", pages=1, author="Secret Author")
    clean = tmp_path / "clean.pdf"
    run_operation("strip-meta", inputs=[src], output=clean)
    assert "/Author" not in metadata_map(clean)

    from tests.conftest import make_noisy_image_pdf

    scan = make_noisy_image_pdf(tmp_path / "scan.pdf")
    small = tmp_path / "scan-small.pdf"
    run_operation("compress", inputs=[scan], output=small)
    assert small.exists()
    assert small.stat().st_size < scan.stat().st_size


def test_window_shows_extra_options_only_when_needed() -> None:
    tkinter = pytest.importorskip("tkinter")
    from tkinter import filedialog, messagebox, ttk

    from pdf_desk.gui import PdfDeskApp

    try:
        root = tkinter.Tk()
        root.withdraw()
    except tkinter.TclError:
        pytest.skip("no display for tkinter")

    app = PdfDeskApp(
        root, tk=tkinter, ttk=ttk, filedialog=filedialog, messagebox=messagebox
    )
    try:
        assert app.pages_entry.winfo_manager() == ""
        assert app.degrees_entry.winfo_manager() == ""
        assert app.text_entry.winfo_manager() == ""
        app.operation.set("rotate")
        app._on_operation_changed()
        assert app.pages_entry.winfo_manager() == "grid"
        assert app.degrees_entry.winfo_manager() == "grid"
        app.operation.set("stamp")
        app._on_operation_changed()
        assert app.text_entry.winfo_manager() == "grid"
        assert app.pages_entry.winfo_manager() == ""
        assert app.output_entry.winfo_manager() == "grid"
    finally:
        root.destroy()
