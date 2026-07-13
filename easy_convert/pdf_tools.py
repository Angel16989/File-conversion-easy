"""PDF toolkit: merge, split, compress, rotate, extract/remove pages,
watermark, password-protect and unlock.

Same conventions as converters.py: outputs land next to the source with a
descriptive suffix, and every function returns the created path(s).
"""

from __future__ import annotations

import io
import math
from pathlib import Path

from easy_convert.converters import (ConversionError, output_path,
                                     register_unicode_font)


def _reader(src: Path, password: str | None = None):
    from pypdf import PdfReader

    try:
        reader = PdfReader(src)
    except Exception as e:
        raise ConversionError(f"Can't open {src.name}: {e}") from None
    if reader.is_encrypted:
        for pwd in ([password] if password else []) + [""]:
            try:
                if reader.decrypt(pwd):
                    return reader
            except Exception:
                pass
        raise ConversionError(
            f"{src.name} is password-protected"
            + (" (wrong password)" if password else ""))
    return reader


def _save(writer, dst: Path) -> Path:
    with open(dst, "wb") as f:
        writer.write(f)
    return dst


def _pages(reader) -> int:
    return len(reader.pages)


def parse_pages(spec: str, total: int) -> list[int]:
    """'1-3,5' -> zero-based page indexes, validated against total."""
    indexes: list[int] = []
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            lo, _, hi = part.partition("-")
            try:
                start = int(lo) if lo else 1
                end = int(hi) if hi else total
            except ValueError:
                raise ConversionError(f"Bad page range: '{part}'") from None
        else:
            try:
                start = end = int(part)
            except ValueError:
                raise ConversionError(f"Bad page number: '{part}'") from None
        if start < 1 or end > total or start > end:
            raise ConversionError(
                f"Page range '{part}' outside 1-{total}")
        indexes.extend(range(start - 1, end))
    if not indexes:
        raise ConversionError("No pages given (e.g. '1-3,5')")
    return sorted(set(indexes))


# --------------------------------------------------------------------------
# operations
# --------------------------------------------------------------------------

def merge(sources: list[str | Path]) -> Path:
    from pypdf import PdfWriter

    paths = [Path(s) for s in sources]
    if len(paths) < 2:
        raise ConversionError("Merging needs at least two PDFs")
    writer = PdfWriter()
    for p in paths:
        reader = _reader(p)
        for page in reader.pages:
            writer.add_page(page)
    dst = output_path(paths[0], "pdf",
                      suffix=f" (merged {len(paths)} files)")
    return _save(writer, dst)


def split(src: str | Path) -> list[Path]:
    from pypdf import PdfWriter

    src = Path(src)
    reader = _reader(src)
    total = _pages(reader)
    if total == 1:
        raise ConversionError("PDF has only one page - nothing to split")
    outputs = []
    for i, page in enumerate(reader.pages, start=1):
        writer = PdfWriter()
        writer.add_page(page)
        dst = output_path(src, "pdf", suffix=f" - page {i:02d}")
        outputs.append(_save(writer, dst))
    return outputs


def extract_pages(src: str | Path, spec: str) -> Path:
    from pypdf import PdfWriter

    src = Path(src)
    reader = _reader(src)
    keep = parse_pages(spec, _pages(reader))
    writer = PdfWriter()
    for i in keep:
        writer.add_page(reader.pages[i])
    dst = output_path(src, "pdf", suffix=f" (pages {spec.replace(' ', '')})")
    return _save(writer, dst)


def remove_pages(src: str | Path, spec: str) -> Path:
    from pypdf import PdfWriter

    src = Path(src)
    reader = _reader(src)
    total = _pages(reader)
    drop = set(parse_pages(spec, total))
    if len(drop) >= total:
        raise ConversionError("Can't remove every page")
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if i not in drop:
            writer.add_page(page)
    dst = output_path(src, "pdf", suffix=" (pages removed)")
    return _save(writer, dst)


def rotate(src: str | Path, degrees: int, spec: str | None = None) -> Path:
    from pypdf import PdfWriter

    if degrees % 90:
        raise ConversionError("Rotation must be a multiple of 90")
    src = Path(src)
    reader = _reader(src)
    which = (set(parse_pages(spec, _pages(reader))) if spec
             else set(range(_pages(reader))))
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if i in which:
            page.rotate(degrees)
        writer.add_page(page)
    dst = output_path(src, "pdf", suffix=f" (rotated {degrees % 360})")
    return _save(writer, dst)


def compress(src: str | Path) -> Path:
    from pypdf import PdfWriter

    src = Path(src)
    reader = _reader(src)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    for page in writer.pages:
        for img in page.images:  # re-encode embedded images
            try:
                img.replace(img.image, quality=60)
            except Exception:
                pass  # unsupported color spaces etc. - keep original
        try:
            page.compress_content_streams(level=9)
        except Exception:
            pass
    writer.compress_identical_objects(remove_identicals=True,
                                      remove_orphans=True)
    dst = output_path(src, "pdf", suffix=" (compressed)")
    _save(writer, dst)
    if dst.stat().st_size >= src.stat().st_size:
        dst.unlink()  # keep the smaller original instead of a bigger "compressed" file
        raise ConversionError(
            "Already optimally compressed - no smaller file possible")
    return dst


def watermark(src: str | Path, text: str) -> Path:
    from pypdf import PdfReader, PdfWriter

    text = text.strip()
    if not text:
        raise ConversionError("Watermark text is empty")
    src = Path(src)
    reader = _reader(src)
    writer = PdfWriter()
    overlays: dict[tuple[int, int], object] = {}
    for page in reader.pages:
        box = page.mediabox
        key = (round(float(box.width)), round(float(box.height)))
        if key not in overlays:
            overlays[key] = PdfReader(
                io.BytesIO(_overlay_pdf(key[0], key[1], text))).pages[0]
        page.merge_page(overlays[key], over=True)
        writer.add_page(page)
    dst = output_path(src, "pdf", suffix=" (watermarked)")
    return _save(writer, dst)


def _overlay_pdf(w_pt: int, h_pt: int, text: str) -> bytes:
    """Single transparent page with diagonal gray text, as PDF bytes."""
    from fpdf import FPDF

    pdf = FPDF(unit="pt", format=(w_pt, h_pt))
    pdf.add_page()
    font = register_unicode_font(pdf)
    diag = math.hypot(w_pt, h_pt)
    size = 72.0
    pdf.set_font(font, "B", size)
    while size > 8 and pdf.get_string_width(text) > diag * 0.6:
        size *= 0.9
        pdf.set_font(font, "B", size)
    width = pdf.get_string_width(text)
    pdf.set_text_color(128, 128, 128)
    angle = math.degrees(math.atan2(h_pt, w_pt))
    with pdf.local_context(fill_opacity=0.30):
        with pdf.rotation(angle, w_pt / 2, h_pt / 2):
            pdf.text(w_pt / 2 - width / 2, h_pt / 2 + size / 3, text)
    return bytes(pdf.output())


def protect(src: str | Path, password: str) -> Path:
    from pypdf import PdfWriter

    if not password:
        raise ConversionError("Password is empty")
    src = Path(src)
    reader = _reader(src)
    writer = PdfWriter(clone_from=reader)
    try:
        writer.encrypt(password, algorithm="AES-256")
    except Exception:
        writer.encrypt(password)  # fall back to pypdf's default algorithm
    dst = output_path(src, "pdf", suffix=" (protected)")
    return _save(writer, dst)


def unlock(src: str | Path, password: str) -> Path:
    from pypdf import PdfReader, PdfWriter

    src = Path(src)
    reader = PdfReader(src)
    if not reader.is_encrypted:
        raise ConversionError(f"{src.name} isn't password-protected")
    reader = _reader(src, password=password)
    writer = PdfWriter(clone_from=reader)
    dst = output_path(src, "pdf", suffix=" (unlocked)")
    return _save(writer, dst)
