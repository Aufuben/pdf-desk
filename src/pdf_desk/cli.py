from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pdf_desk import __version__
from pdf_desk.core import (
    CannotShrinkError,
    PdfDeskError,
    compress_pdf,
    merge_pdfs,
    rotate_pdf,
    split_pdf,
    stamp_pdf,
    strip_meta_pdf,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdf-desk",
        description=(
            "Local PDF toolkit for homework, reimbursement, and contracts. "
            "Files stay on this machine. Inputs are never overwritten."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"pdf-desk {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    merge = sub.add_parser("merge", help="Concatenate PDFs into one file")
    merge.add_argument("inputs", nargs="+", type=Path, help="Input PDF files, in order")
    merge.add_argument("-o", "--output", required=True, type=Path, help="Output PDF")
    merge.add_argument(
        "--keep-meta",
        action="store_true",
        help="Keep document metadata (default: strip)",
    )

    split = sub.add_parser("split", help="Export selected pages as individual PDFs")
    split.add_argument("input", type=Path, help="Input PDF")
    split.add_argument(
        "--pages",
        default="all",
        help="Pages to export, 1-based, e.g. 1-3,5 (default: all)",
    )
    split.add_argument("-o", "--output", required=True, type=Path, help="Output directory")

    rotate = sub.add_parser("rotate", help="Rotate selected pages")
    rotate.add_argument("input", type=Path, help="Input PDF")
    rotate.add_argument(
        "--pages",
        required=True,
        help="Pages to rotate, 1-based, e.g. 2 or 1-3,5",
    )
    rotate.add_argument(
        "--degrees",
        required=True,
        type=int,
        help="Rotation in degrees; must be a multiple of 90",
    )
    rotate.add_argument("-o", "--output", required=True, type=Path, help="Output PDF")

    compress = sub.add_parser("compress", help="Best-effort shrink (downsample images)")
    compress.add_argument("input", type=Path, help="Input PDF")
    compress.add_argument("-o", "--output", required=True, type=Path, help="Output PDF")
    compress.add_argument(
        "--max-image-px",
        type=int,
        default=1280,
        help="Max image width/height in pixels (default: 1280)",
    )
    compress.add_argument(
        "--jpeg-quality",
        type=int,
        default=55,
        help="JPEG quality 1-95 (default: 55)",
    )
    compress.add_argument(
        "--keep-meta",
        action="store_true",
        help="Keep document metadata (default: strip)",
    )

    strip = sub.add_parser("strip-meta", help="Remove common document metadata fields")
    strip.add_argument("input", type=Path, help="Input PDF")
    strip.add_argument("-o", "--output", required=True, type=Path, help="Output PDF")

    stamp = sub.add_parser("stamp", help="Draw a diagonal watermark on every page")
    stamp.add_argument("input", type=Path, help="Input PDF")
    stamp.add_argument("--text", required=True, help="Watermark text, e.g. 仅供报销")
    stamp.add_argument("-o", "--output", required=True, type=Path, help="Output PDF")
    stamp.add_argument(
        "--font",
        type=Path,
        help="TTF/OTF font (needed for characters outside the bundled stamp font)",
    )
    stamp.add_argument("--opacity", type=float, default=0.28, help="Fill opacity 0-1")
    stamp.add_argument("--angle", type=float, default=35.0, help="Rotation angle")

    sub.add_parser("gui", help="Open the local graphical interface")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "merge":
            merge_pdfs(args.inputs, args.output, strip_meta=not args.keep_meta)
        elif args.command == "split":
            split_pdf(args.input, args.output, pages=args.pages)
        elif args.command == "rotate":
            rotate_pdf(args.input, args.output, pages=args.pages, degrees=args.degrees)
        elif args.command == "compress":
            compress_pdf(
                args.input,
                args.output,
                max_image_px=args.max_image_px,
                jpeg_quality=args.jpeg_quality,
                strip_meta=not args.keep_meta,
            )
        elif args.command == "strip-meta":
            strip_meta_pdf(args.input, args.output)
        elif args.command == "stamp":
            stamp_pdf(
                args.input,
                args.output,
                text=args.text,
                font=args.font,
                opacity=args.opacity,
                angle=args.angle,
            )
        elif args.command == "gui":
            from pdf_desk.gui import launch

            return launch()
        else:
            parser.print_help()
            return 1
    except CannotShrinkError as exc:
        print(f"pdf-desk: {exc}", file=sys.stderr)
        return 2
    except PdfDeskError as exc:
        print(f"pdf-desk: {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
