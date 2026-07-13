"""Headless quick-convert entry point for the Explorer right-click menu.

Usage:  pythonw quick_convert.py --to xlsx "C:\\path\\to\\file.csv"

Converts in place (output lands beside the source, named
"<name> (converted).<ext>"), shows a small toast, and exits.
No app window ever opens.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> int:
    parser = argparse.ArgumentParser(description="Easy Convert quick converter")
    parser.add_argument("--to", required=True, dest="target",
                        help="target format: xlsx, csv, pdf, txt")
    parser.add_argument("files", nargs="+", help="file(s) to convert")
    parser.add_argument("--no-toast", action="store_true",
                        help="suppress the notification popup")
    args = parser.parse_args()

    from easy_convert.converters import ConversionError, convert

    done: list[Path] = []
    errors: list[str] = []
    for f in args.files:
        try:
            done.extend(convert(f, args.target))
        except ConversionError as e:
            errors.append(f"{Path(f).name}: {e}")
        except Exception as e:  # never die silently under pythonw
            errors.append(f"{Path(f).name}: {type(e).__name__}: {e}")

    if not args.no_toast:
        from easy_convert.notify import toast

        if done and not errors:
            names = "\n".join(p.name for p in done[:4])
            if len(done) > 4:
                names += f"\n… and {len(done) - 4} more"
            toast("Converted", names, ok=True)
        elif errors:
            toast("Conversion failed", "\n".join(errors[:4]), ok=False, ms=6000)

    if errors:
        if sys.stderr:  # pythonw has no console streams
            _safe_print("\n".join(errors), sys.stderr)
        return 1
    if sys.stdout:
        _safe_print("\n".join(str(p) for p in done), sys.stdout)
    return 0


def _safe_print(text: str, stream) -> None:
    try:
        print(text, file=stream)
    except UnicodeEncodeError:  # legacy cp1252 console
        print(text.encode("ascii", "replace").decode(), file=stream)


if __name__ == "__main__":
    sys.exit(main())
