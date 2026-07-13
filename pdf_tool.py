"""Headless PDF-toolkit entry point (used by the right-click menu and CLI).

Usage:
    pdf_tool.py split file.pdf
    pdf_tool.py compress file.pdf
    pdf_tool.py rotate file.pdf --deg 90
    pdf_tool.py merge a.pdf b.pdf c.pdf
    pdf_tool.py extract file.pdf --pages 1-3,5
    pdf_tool.py remove file.pdf --pages 2
    pdf_tool.py watermark file.pdf --text "CONFIDENTIAL"
    pdf_tool.py protect file.pdf --password secret
    pdf_tool.py unlock file.pdf --password secret

Like quick_convert.py: converts in place, shows a toast, never opens a window.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _size(path: Path) -> str:
    n = path.stat().st_size
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def main() -> int:
    parser = argparse.ArgumentParser(description="Easy Convert PDF toolkit")
    parser.add_argument("op", choices=["split", "compress", "rotate", "merge",
                                       "extract", "remove", "watermark",
                                       "protect", "unlock"])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--deg", type=int, default=90)
    parser.add_argument("--pages", default="")
    parser.add_argument("--text", default="")
    parser.add_argument("--password", default="")
    parser.add_argument("--no-toast", action="store_true")
    args = parser.parse_args()

    from easy_convert import pdf_tools as pt
    from easy_convert.converters import ConversionError

    src = Path(args.files[0])
    title, message, ok = "Done", "", True
    try:
        if args.op == "merge":
            out = pt.merge(args.files)
            title, message = "Merged", out.name
        elif args.op == "split":
            outs = pt.split(src)
            title = "Split"
            message = f"{src.name} → {len(outs)} pages"
        elif args.op == "compress":
            before = _size(src)
            out = pt.compress(src)
            title = "Compressed"
            message = f"{out.name}\n{before} → {_size(out)}"
        elif args.op == "rotate":
            out = pt.rotate(src, args.deg, args.pages or None)
            title, message = "Rotated", out.name
        elif args.op == "extract":
            out = pt.extract_pages(src, args.pages)
            title, message = "Pages extracted", out.name
        elif args.op == "remove":
            out = pt.remove_pages(src, args.pages)
            title, message = "Pages removed", out.name
        elif args.op == "watermark":
            out = pt.watermark(src, args.text)
            title, message = "Watermarked", out.name
        elif args.op == "protect":
            out = pt.protect(src, args.password)
            title, message = "Protected", out.name
        elif args.op == "unlock":
            out = pt.unlock(src, args.password)
            title, message = "Unlocked", out.name
    except ConversionError as e:
        title, message, ok = "PDF operation failed", str(e), False
    except Exception as e:
        title, message, ok = "PDF operation failed", f"{type(e).__name__}: {e}", False

    if not args.no_toast:
        from easy_convert.notify import toast
        toast(title, message, ok=ok, ms=3500 if ok else 6000)

    stream = sys.stdout if ok else sys.stderr
    if stream:  # pythonw has no console streams
        _safe_print(f"{title}: {message}", stream)
    return 0 if ok else 1


def _safe_print(text: str, stream) -> None:
    try:
        print(text, file=stream)
    except UnicodeEncodeError:  # legacy cp1252 console
        print(text.encode("ascii", "replace").decode(), file=stream)


if __name__ == "__main__":
    sys.exit(main())
