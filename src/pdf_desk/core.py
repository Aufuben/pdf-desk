from __future__ import annotations

import io
import os
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    NumberObject,
    StreamObject,
)


INFO_KEYS = ("/Author", "/Title", "/Creator", "/Producer", "/ModDate")

BUNDLED_FONT_CANDIDATES = (
    Path(__file__).resolve().parent / "fonts" / "PdfDeskSC.otf",
    Path(__file__).resolve().parent / "fonts" / "PdfDeskSC.ttf",
)

# Runtime fallbacks only — never vendored (licensing / size).
SYSTEM_UNICODE_FONTS = (
    Path("/System/Library/Fonts/STHeiti Light.ttc"),
    Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    Path("/System/Library/Fonts/Supplemental/Songti.ttc"),
    Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansSC-Regular.otf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansSC-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
)


class PdfDeskError(Exception):
    """User-facing error with a clear message."""


class CannotShrinkError(PdfDeskError):
    """Compress ran, but the result was not smaller than the input."""


def parse_page_spec(spec: str, page_count: int) -> list[int]:
    if page_count < 1:
        raise PdfDeskError("PDF has no pages")
    text = (spec or "").strip().lower()
    if text in {"", "all", "*"}:
        return list(range(1, page_count + 1))

    pages: list[int] = []
    for raw_part in text.split(","):
        part = raw_part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                start_s, end_s = part.split("-", 1)
                start, end = int(start_s), int(end_s)
            else:
                start = end = int(part)
        except ValueError as exc:
            raise PdfDeskError(f"invalid page spec: {spec!r}") from exc
        if start < 1 or end < 1 or end < start:
            raise PdfDeskError(f"invalid page range: {part!r}")
        pages.extend(range(start, end + 1))

    if not pages:
        raise PdfDeskError(f"invalid page spec: {spec!r}")

    seen: set[int] = set()
    unique: list[int] = []
    for page in pages:
        if page > page_count:
            raise PdfDeskError(f"page {page} is out of range (1-{page_count})")
        if page not in seen:
            seen.add(page)
            unique.append(page)
    return unique


def _resolve(path: Path) -> Path:
    return path.expanduser().resolve()


def _require_file(path: Path, label: str = "input") -> Path:
    resolved = _resolve(path)
    if not resolved.is_file():
        raise PdfDeskError(f"{label} not found: {path}")
    return resolved


def _guard_output(output: Path, inputs: Sequence[Path]) -> Path:
    resolved = _resolve(output)
    input_set = {_resolve(p) for p in inputs}
    if resolved in input_set:
        raise PdfDeskError(
            f"refusing to overwrite input file: {output} "
            "(choose a different -o path)"
        )
    return resolved


def _open_reader(path: Path) -> PdfReader:
    try:
        return PdfReader(str(path))
    except Exception as exc:  # noqa: BLE001 — surface pypdf parse errors
        raise PdfDeskError(f"could not read PDF: {path} ({exc})") from exc


def _new_writer_from_pages(reader: PdfReader, pages: Iterable[int] | None = None) -> PdfWriter:
    writer = PdfWriter()
    indices = (
        [p - 1 for p in pages] if pages is not None else list(range(len(reader.pages)))
    )
    for index in indices:
        writer.add_page(reader.pages[index])
    return writer


def _as_dict(obj: object) -> DictionaryObject | None:
    if obj is None:
        return None
    if isinstance(obj, IndirectObject):
        obj = obj.get_object()
    if isinstance(obj, DictionaryObject):
        return obj
    return None


def strip_writer_metadata(writer: PdfWriter) -> None:
    """Remove the document Info dictionary and XMP stream when pypdf allows it."""
    try:
        writer.xmp_metadata = None
    except Exception:
        root_dict = _as_dict(getattr(writer, "root_object", None))
        if root_dict is not None and NameObject("/Metadata") in root_dict:
            del root_dict[NameObject("/Metadata")]
    writer.metadata = None


def _write_writer(writer: PdfWriter, output: Path, *, strip_meta: bool) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if strip_meta:
        strip_writer_metadata(writer)

    fd, tmp_name = tempfile.mkstemp(prefix="pdf-desk-", suffix=".pdf", dir=output.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            writer.write(handle)
        tmp_path.replace(output)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def merge_pdfs(inputs: Sequence[Path], output: Path, *, strip_meta: bool = True) -> Path:
    if len(inputs) < 1:
        raise PdfDeskError("merge requires at least one input PDF")
    srcs = [_require_file(p, f"input {i + 1}") for i, p in enumerate(inputs)]
    dest = _guard_output(output, srcs)
    writer = PdfWriter()
    for src in srcs:
        reader = _open_reader(src)
        for page in reader.pages:
            writer.add_page(page)
    _write_writer(writer, dest, strip_meta=strip_meta)
    return dest


def split_pdf(input_path: Path, output_dir: Path, *, pages: str = "all") -> list[Path]:
    src = _require_file(input_path)
    dest_dir = _resolve(output_dir)
    if dest_dir == src:
        raise PdfDeskError("refusing to overwrite input file: use a directory for -o")
    dest_dir.mkdir(parents=True, exist_ok=True)
    reader = _open_reader(src)
    selected = parse_page_spec(pages, len(reader.pages))
    written: list[Path] = []
    for number in selected:
        dest = dest_dir / f"{src.stem}_p{number:03d}.pdf"
        dest = _guard_output(dest, [src])
        writer = _new_writer_from_pages(reader, [number])
        _write_writer(writer, dest, strip_meta=True)
        written.append(dest)
    return written


def rotate_pdf(input_path: Path, output: Path, *, pages: str, degrees: int) -> Path:
    if degrees % 90 != 0:
        raise PdfDeskError("--degrees must be a multiple of 90")
    src = _require_file(input_path)
    dest = _guard_output(output, [src])
    reader = _open_reader(src)
    selected = set(parse_page_spec(pages, len(reader.pages)))
    writer = PdfWriter()
    for index, page in enumerate(reader.pages, start=1):
        writer.add_page(page)
        if index in selected:
            writer.pages[-1].rotate(degrees)
    _write_writer(writer, dest, strip_meta=False)
    return dest


def strip_meta_pdf(input_path: Path, output: Path) -> Path:
    src = _require_file(input_path)
    dest = _guard_output(output, [src])
    reader = _open_reader(src)
    writer = _new_writer_from_pages(reader)
    _write_writer(writer, dest, strip_meta=True)
    return dest


def stamp_pdf(
    input_path: Path,
    output: Path,
    *,
    text: str,
    font: Path | None = None,
    opacity: float = 0.28,
    angle: float = 35.0,
) -> Path:
    if not text.strip():
        raise PdfDeskError("--text must not be empty")
    if not 0.0 <= opacity <= 1.0:
        raise PdfDeskError("--opacity must be between 0 and 1")
    src = _require_file(input_path)
    dest = _guard_output(output, [src])
    font_name = _register_stamp_font(text, font)

    reader = _open_reader(src)
    writer = PdfWriter()
    overlays: dict[tuple[float, float], PdfReader] = {}
    for page in reader.pages:
        writer.add_page(page)
        box = writer.pages[-1].mediabox
        width, height = float(box.width), float(box.height)
        key = (round(width, 2), round(height, 2))
        if key not in overlays:
            overlays[key] = _build_stamp_overlay(
                width, height, text, font_name, opacity, angle
            )
        writer.pages[-1].merge_page(overlays[key].pages[0])
    _write_writer(writer, dest, strip_meta=False)
    return dest


def iter_unicode_font_candidates() -> list[Path]:
    return [path for path in (*BUNDLED_FONT_CANDIDATES, *SYSTEM_UNICODE_FONTS) if path.is_file()]


def _register_font_file(name: str, path: Path) -> str:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    last_error: Exception | None = None
    if path.suffix.lower() == ".ttc":
        for index in range(4):
            try:
                pdfmetrics.registerFont(TTFont(name, str(path), subfontIndex=index))
                return name
            except Exception as exc:  # noqa: BLE001 — try the next collection member
                last_error = exc
        raise PdfDeskError(f"could not load font {path}: {last_error}")
    pdfmetrics.registerFont(TTFont(name, str(path)))
    return name


def _register_stamp_font(text: str, font: Path | None) -> str:
    from reportlab.pdfbase import pdfmetrics

    if font is not None:
        return _register_font_file("PdfDeskUserFont", _require_file(font, "font"))

    for candidate in BUNDLED_FONT_CANDIDATES:
        if candidate.is_file():
            if "PdfDeskSC" not in pdfmetrics.getRegisteredFontNames():
                _register_font_file("PdfDeskSC", candidate)
            return "PdfDeskSC"

    needs_unicode = any(ord(ch) > 127 for ch in text)
    if needs_unicode:
        for candidate in SYSTEM_UNICODE_FONTS:
            if not candidate.is_file():
                continue
            try:
                return _register_font_file("PdfDeskSystemFont", candidate)
            except PdfDeskError:
                continue
        raise PdfDeskError(
            "this text needs a Unicode/CJK font. "
            "Pass --font /path/to/NotoSansSC.ttf (OFL fonts work well)"
        )
    return "Helvetica"


def _build_stamp_overlay(
    width: float,
    height: float,
    text: str,
    font_name: str,
    opacity: float,
    angle: float,
) -> PdfReader:
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas

    font_size = max(18.0, min(width, height) / max(6.0, len(text) * 0.42))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    c.saveState()
    c.setFillColor(Color(0.35, 0.35, 0.35, alpha=opacity))
    c.translate(width / 2.0, height / 2.0)
    c.rotate(angle)
    c.setFont(font_name, font_size)
    step = font_size * 2.4
    for offset in (-step, 0.0, step):
        c.drawCentredString(0, offset, text)
    c.restoreState()
    c.save()
    buf.seek(0)
    return PdfReader(buf)


def compress_pdf(
    input_path: Path,
    output: Path,
    *,
    max_image_px: int = 1280,
    jpeg_quality: int = 55,
    strip_meta: bool = True,
) -> Path:
    if max_image_px < 32:
        raise PdfDeskError("--max-image-px is too small")
    if not 1 <= jpeg_quality <= 95:
        raise PdfDeskError("--jpeg-quality must be between 1 and 95")

    src = _require_file(input_path)
    dest = _guard_output(output, [src])
    in_size = src.stat().st_size
    reader = _open_reader(src)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    _downsample_images(writer, max_image_px=max_image_px, jpeg_quality=jpeg_quality)
    for page in writer.pages:
        try:
            page.compress_content_streams()
        except Exception:
            continue
    if hasattr(writer, "compress_identical_objects"):
        try:
            writer.compress_identical_objects()
        except Exception:
            pass

    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="pdf-desk-", suffix=".pdf", dir=output.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            if strip_meta:
                strip_writer_metadata(writer)
            writer.write(handle)
        out_size = tmp_path.stat().st_size
        if out_size >= in_size:
            tmp_path.unlink(missing_ok=True)
            raise CannotShrinkError(
                f"could not shrink the PDF (output would be {out_size} bytes "
                f"vs input {in_size} bytes). The file may already be compressed "
                "or contain only vector text."
            )
        tmp_path.replace(dest)
    except CannotShrinkError:
        raise
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return dest


def _filter_names(filter_obj: object) -> list[str]:
    if filter_obj is None:
        return []
    if isinstance(filter_obj, IndirectObject):
        filter_obj = filter_obj.get_object()
    if isinstance(filter_obj, (list, tuple)):
        return [str(item) for item in filter_obj]
    return [str(filter_obj)]


def _already_compact_jpeg(obj, pil, max_image_px: int) -> bool:
    width, height = pil.size
    if max(width, height) > max_image_px:
        return False
    return "/DCTDecode" in _filter_names(obj.get("/Filter"))


def _downsample_images(writer: PdfWriter, *, max_image_px: int, jpeg_quality: int) -> None:
    from PIL import Image

    seen: set[int] = set()
    for page in writer.pages:
        resources = page.get("/Resources")
        resources = _as_dict(resources)
        if resources is None:
            continue
        xobject = _as_dict(resources.get("/XObject"))
        if xobject is None:
            continue
        for name in list(xobject.keys()):
            obj = xobject[name]
            ident = id(obj)
            if isinstance(obj, IndirectObject):
                ident = obj.idnum
                obj = obj.get_object()
            if ident in seen:
                continue
            seen.add(ident)
            if not isinstance(obj, (DictionaryObject, StreamObject, DecodedStreamObject)):
                continue
            if obj.get("/Subtype") != "/Image":
                continue
            try:
                _replace_image_xobject(obj, max_image_px, jpeg_quality, Image)
            except Exception:
                continue


def _prepare_pil(pil, max_image_px: int):
    from PIL import Image

    if pil.mode not in ("RGB", "L"):
        if pil.mode in ("RGBA", "LA"):
            background = Image.new("RGB", pil.size, (255, 255, 255))
            background.paste(pil, mask=pil.split()[-1])
            pil = background
        else:
            pil = pil.convert("RGB")
    width, height = pil.size
    longest = max(width, height)
    if longest > max_image_px:
        scale = max_image_px / float(longest)
        pil = pil.resize(
            (max(1, int(width * scale)), max(1, int(height * scale))),
            Image.Resampling.LANCZOS,
        )
    return pil


def _replace_image_xobject(obj, max_image_px: int, jpeg_quality: int, Image) -> None:
    pil = None
    if hasattr(obj, "image"):
        try:
            pil = obj.image
        except Exception:
            pil = None
    if pil is None:
        data = obj.get_data()
        width = int(obj.get("/Width", 0))
        height = int(obj.get("/Height", 0))
        colorspace = str(obj.get("/ColorSpace", ""))
        try:
            if colorspace == "/DeviceRGB" and width and height and len(data) >= width * height * 3:
                pil = Image.frombytes("RGB", (width, height), data[: width * height * 3])
            elif colorspace == "/DeviceGray" and width and height and len(data) >= width * height:
                pil = Image.frombytes("L", (width, height), data[: width * height])
            else:
                pil = Image.open(io.BytesIO(data))
                pil.load()
        except Exception as exc:
            raise PdfDeskError("unsupported image") from exc

    if _already_compact_jpeg(obj, pil, max_image_px):
        return

    prepared = _prepare_pil(pil, max_image_px)
    if prepared.mode == "L":
        prepared = prepared.convert("RGB")
    buf = io.BytesIO()
    prepared.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
    jpeg = buf.getvalue()

    for key in list(obj.keys()):
        if key not in (
            NameObject("/Type"),
            NameObject("/Subtype"),
            NameObject("/Length"),
        ):
            try:
                del obj[key]
            except Exception:
                pass
    obj[NameObject("/Type")] = NameObject("/XObject")
    obj[NameObject("/Subtype")] = NameObject("/Image")
    obj[NameObject("/Filter")] = NameObject("/DCTDecode")
    obj[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
    obj[NameObject("/BitsPerComponent")] = NumberObject(8)
    obj[NameObject("/Width")] = NumberObject(prepared.size[0])
    obj[NameObject("/Height")] = NumberObject(prepared.size[1])
    if hasattr(obj, "_data"):
        obj._data = jpeg
    if hasattr(obj, "set_data"):
        try:
            # Keep JPEG bytes; avoid Flate-wrapping already-encoded DCT data.
            obj[NameObject("/Filter")] = NameObject("/DCTDecode")
            obj._data = jpeg
        except Exception:
            obj.set_data(jpeg)
    if NameObject("/DecodeParms") in obj:
        del obj[NameObject("/DecodeParms")]
    if NameObject("/SMask") in obj:
        del obj[NameObject("/SMask")]
    obj[NameObject("/Length")] = NumberObject(len(jpeg))
