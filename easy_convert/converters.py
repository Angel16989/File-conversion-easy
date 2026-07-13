"""Core conversion engine for Easy Convert.

Every converter takes a source path, writes the result next to the source
file as "<name> (converted).<ext>" (deduped if that already exists), and
returns the list of output paths it created.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

# Extensions each target format accepts as input.
SUPPORTED = {
    "xlsx": {".csv", ".txt", ".pdf", ".xlsm"},
    "csv": {".xlsx", ".xlsm", ".pdf"},
    "pdf": {".csv", ".xlsx", ".xlsm", ".txt", ".log", ".md",
            ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".gif"},
    "txt": {".pdf"},
    "jpg": {".pdf"},
    "png": {".pdf"},
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".gif"}
TEXT_EXTS = {".txt", ".log", ".md"}

MAX_PDF_ROWS = 5000  # keep table PDFs sane for huge sheets


class ConversionError(Exception):
    """Raised when a conversion cannot be performed."""


def output_path(src: Path, new_ext: str, suffix: str = " (converted)") -> Path:
    """Build '<name> (converted).<ext>' beside src, deduping collisions."""
    base = src.with_name(f"{src.stem}{suffix}.{new_ext}")
    candidate = base
    n = 1
    while candidate.exists():
        candidate = src.with_name(f"{src.stem}{suffix} ({n}).{new_ext}")
        n += 1
    return candidate


def convert(src: str | Path, target: str) -> list[Path]:
    """Convert src to the target format. Returns the created file paths."""
    src = Path(src)
    target = target.lower().lstrip(".")
    if not src.is_file():
        raise ConversionError(f"File not found: {src}")
    ext = src.suffix.lower()
    if target not in SUPPORTED:
        raise ConversionError(f"Unknown target format: {target}")
    if ext not in SUPPORTED[target]:
        raise ConversionError(f"Can't convert {ext or 'this file'} to .{target}")

    if target == "xlsx":
        if ext == ".pdf":
            return [_pdf_to_xlsx(src)]
        if ext == ".xlsm":
            return [_xlsm_to_xlsx(src)]
        return [_csv_to_xlsx(src)]
    if target == "csv":
        return _pdf_to_csv(src) if ext == ".pdf" else _xlsx_to_csv(src)
    if target == "txt":
        return [_pdf_to_txt(src)]
    if target in ("jpg", "png"):
        return _pdf_to_images(src, target)
    if target == "pdf":
        if ext in IMAGE_EXTS:
            return [_image_to_pdf(src)]
        if ext == ".csv":
            return [_table_to_pdf(src, _read_csv_rows(src))]
        if ext in (".xlsx", ".xlsm"):
            return [_table_to_pdf(src, _read_xlsx_rows(src))]
        return [_text_to_pdf(src)]
    raise ConversionError(f"Unhandled target: {target}")


def targets_for(path: str | Path) -> list[str]:
    """Which target formats are available for this file."""
    ext = Path(path).suffix.lower()
    return [t for t, exts in SUPPORTED.items() if ext in exts]


# --------------------------------------------------------------------------
# readers
# --------------------------------------------------------------------------

def _read_text(src: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return src.read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return src.read_text(encoding="utf-8", errors="replace")


def _read_csv_rows(src: Path) -> list[list[str]]:
    text = _read_text(src)
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [row for row in csv.reader(io.StringIO(text), dialect)]


def _read_xlsx_rows(src: Path, sheet=None) -> list[list[str]]:
    from openpyxl import load_workbook

    wb = load_workbook(src, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.active
    rows = [["" if c is None else str(c) for c in row]
            for row in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


# --------------------------------------------------------------------------
# converters
# --------------------------------------------------------------------------

def _csv_to_xlsx(src: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    rows = _read_csv_rows(src)
    wb = Workbook()
    ws = wb.active
    ws.title = src.stem[:31] or "Sheet1"

    col_widths: dict[int, int] = {}
    for row in rows:
        ws.append([_coerce(cell) for cell in row])
        for i, cell in enumerate(row, start=1):
            col_widths[i] = max(col_widths.get(i, 0), len(cell))
    for i, width in col_widths.items():
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)

    dst = output_path(src, "xlsx")
    wb.save(dst)
    return dst


def _coerce(value: str):
    """Turn numeric-looking CSV strings into real numbers for Excel."""
    s = value.strip()
    if not s:
        return value
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return value


def _xlsm_to_xlsx(src: Path) -> Path:
    """Save a macro-enabled workbook as plain .xlsx (VBA macros removed;
    values, formulas and sheets kept)."""
    from openpyxl import load_workbook

    wb = load_workbook(src)  # keep_vba=False drops the macro project
    dst = output_path(src, "xlsx")
    wb.save(dst)
    return dst


def _xlsx_to_csv(src: Path) -> list[Path]:
    from openpyxl import load_workbook

    wb = load_workbook(src, read_only=True, data_only=True)
    sheets = wb.sheetnames
    wb.close()

    outputs = []
    for name in sheets:
        rows = _read_xlsx_rows(src, sheet=name)
        if len(sheets) == 1:
            dst = output_path(src, "csv")
        else:
            dst = output_path(src, "csv", suffix=f" - {_safe(name)} (converted)")
        with open(dst, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)
        outputs.append(dst)
    return outputs


def _safe(name: str) -> str:
    return "".join(c for c in name if c not in '\\/:*?"<>|').strip() or "Sheet"


def _pdf_tables(src: Path) -> list[list[list[str]]]:
    """Extract tables from a PDF, stitching continuation tables across pages
    (same column count) and dropping repeated header rows."""
    import pdfplumber

    def clean(raw_tables) -> list[list[list[str]]]:
        cleaned = []
        for t in raw_tables:
            rows = [["" if c is None else " ".join(str(c).split())
                     for c in row] for row in t]
            rows = [r for r in rows if any(r)]
            if rows:
                cleaned.append(rows)
        return cleaned

    try:
        with pdfplumber.open(src) as pdf:
            tables = clean(t for page in pdf.pages
                           for t in page.extract_tables())
            if not tables:
                # no ruled tables - fall back to text-alignment detection,
                # keeping only shapes that plausibly are tables
                loose = clean(t for page in pdf.pages
                              for t in page.extract_tables(
                                  {"vertical_strategy": "text",
                                   "horizontal_strategy": "text"}))
                tables = [t for t in loose if len(t) >= 2 and len(t[0]) >= 2]
    except Exception as e:
        raise ConversionError(f"Can't read PDF: {e}") from None
    if not tables:
        raise ConversionError(
            "No tables detected in this PDF (scanned pages can't be read)")

    groups = [tables[0]]
    for t in tables[1:]:
        prev = groups[-1]
        if len(t[0]) == len(prev[0]):
            if t[0] == prev[0]:  # repeated header on a new page
                t = t[1:]
            prev.extend(t)
        else:
            groups.append(t)
    return groups


def _pdf_to_xlsx(src: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    groups = _pdf_tables(src)
    wb = Workbook()
    wb.remove(wb.active)
    for i, rows in enumerate(groups, start=1):
        title = (src.stem[:31] or "Table") if len(groups) == 1 else f"Table {i}"
        ws = wb.create_sheet(title=title)
        col_widths: dict[int, int] = {}
        for row in rows:
            ws.append([_coerce(cell) for cell in row])
            for j, cell in enumerate(row, start=1):
                col_widths[j] = max(col_widths.get(j, 0), len(cell))
        for j, width in col_widths.items():
            ws.column_dimensions[get_column_letter(j)].width = \
                min(max(width + 2, 8), 60)

    dst = output_path(src, "xlsx")
    wb.save(dst)
    return dst


def _pdf_to_csv(src: Path) -> list[Path]:
    groups = _pdf_tables(src)
    outputs = []
    for i, rows in enumerate(groups, start=1):
        if len(groups) == 1:
            dst = output_path(src, "csv")
        else:
            dst = output_path(src, "csv", suffix=f" - table {i} (converted)")
        with open(dst, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)
        outputs.append(dst)
    return outputs


def _pdf_to_txt(src: Path) -> Path:
    from pypdf import PdfReader

    reader = PdfReader(src)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            raise ConversionError("PDF is password-protected") from None

    parts = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        parts.append(f"--- Page {i} ---\n{text}" if len(reader.pages) > 1 else text)
    content = "\n\n".join(parts).strip()
    if not content.replace("--- Page", "").replace("---", "").strip("0123456789 \n"):
        raise ConversionError("No extractable text (PDF may be scanned images)")

    dst = output_path(src, "txt")
    dst.write_text(content, encoding="utf-8")
    return dst


def _pdf_to_images(src: Path, fmt: str) -> list[Path]:
    import pypdfium2 as pdfium

    try:
        doc = pdfium.PdfDocument(src)
    except Exception as e:
        raise ConversionError(f"Can't open PDF: {e}") from None

    outputs = []
    n = len(doc)
    for i in range(n):
        img = doc[i].render(scale=2.0).to_pil()  # ~144 dpi
        if fmt == "jpg":
            img = img.convert("RGB")
        if n == 1:
            dst = output_path(src, fmt)
        else:
            dst = output_path(src, fmt, suffix=f" (converted) - page {i + 1:02d}")
        img.save(dst, quality=90) if fmt == "jpg" else img.save(dst)
        outputs.append(dst)
    doc.close()
    return outputs


def _image_to_pdf(src: Path) -> Path:
    from PIL import Image

    dst = output_path(src, "pdf")
    with Image.open(src) as img:
        frames = []
        try:  # animated formats: take every frame as a page
            while True:
                frames.append(img.convert("RGB").copy())
                img.seek(img.tell() + 1)
        except EOFError:
            pass
        first, rest = frames[0], frames[1:]
        first.save(dst, "PDF", save_all=bool(rest), append_images=rest,
                   resolution=96.0)
    return dst


# (regular, bold) unicode font candidates - Windows first, then Linux
_FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
     "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
]


def register_unicode_font(pdf) -> str:
    """Register a unicode TTF on an FPDF object; returns the font name."""
    for regular, bold in _FONT_CANDIDATES:
        regular, bold = Path(regular), Path(bold)
        if not regular.is_file():
            continue
        try:
            pdf.add_font("ecfont", fname=str(regular))
            pdf.add_font("ecfont", style="B",
                         fname=str(bold if bold.is_file() else regular))
            return "ecfont"
        except Exception:
            continue
    return "helvetica"  # latin-1 only fallback


def _new_pdf(landscape: bool = False):
    from fpdf import FPDF

    pdf = FPDF(orientation="L" if landscape else "P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    return pdf, register_unicode_font(pdf)


def _text_to_pdf(src: Path) -> Path:
    pdf, font = _new_pdf()
    pdf.add_page()
    pdf.set_font(font, size=14)
    pdf.cell(0, 10, src.name, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font(font, size=10)
    for line in _read_text(src).splitlines() or [""]:
        pdf.multi_cell(0, 5, line or " ", new_x="LMARGIN", new_y="NEXT")

    dst = output_path(src, "pdf")
    pdf.output(str(dst))
    return dst


def _table_to_pdf(src: Path, rows: list[list[str]]) -> Path:
    if not rows:
        rows = [["(empty file)"]]
    truncated = len(rows) > MAX_PDF_ROWS
    rows = rows[:MAX_PDF_ROWS]
    n_cols = max(len(r) for r in rows)
    rows = [r + [""] * (n_cols - len(r)) for r in rows]

    landscape = n_cols > 6
    pdf, font = _new_pdf(landscape=landscape)
    pdf.add_page()
    pdf.set_font(font, size=13)
    pdf.cell(0, 8, src.name, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    page_w = pdf.w - pdf.l_margin - pdf.r_margin
    font_size = 9 if n_cols <= 10 else 7
    pdf.set_font(font, size=font_size)

    # column widths proportional to content, clamped
    widths = []
    for i in range(n_cols):
        longest = max((len(r[i]) for r in rows[:200]), default=1)
        widths.append(min(max(longest, 4), 40))
    scale = page_w / sum(widths)
    widths = [w * scale for w in widths]

    row_h = font_size * 0.6
    with pdf.table(col_widths=widths, line_height=row_h * 1.6,
                   text_align="LEFT", first_row_as_headings=True) as table:
        for r in rows:
            table.row([_clip(c) for c in r])
    if truncated:
        pdf.ln(3)
        pdf.cell(0, 6, f"... table truncated at {MAX_PDF_ROWS:,} rows",
                 new_x="LMARGIN", new_y="NEXT")

    dst = output_path(src, "pdf")
    pdf.output(str(dst))
    return dst


def _clip(text: str, limit: int = 120) -> str:
    text = text.replace("\r", " ").replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"
