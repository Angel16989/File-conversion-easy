# ⚡ Easy Convert

One-click file conversion built into Windows. Right-click any supported file
in Explorer → **Easy Convert** → pick a format. The converted file appears
next to the original as `<name> (converted).<ext>` — no app window, no
dialogs, just a small toast when it's done.

There's also a full desktop GUI (search **Easy Convert** in the Start Menu)
with drag-and-drop and batch conversion.

## Conversions

| From | To |
|------|----|
| `.csv` | Excel `.xlsx` (real numbers, auto column widths) / PDF table |
| `.xlsx` | `.csv` (one per sheet if multi-sheet) / PDF table |
| `.xlsm` | `.csv` / `.xlsx` (macros removed) / PDF table |
| `.pdf` | `.txt` (text extraction) / Excel or CSV (table extraction — stitches tables that continue across pages, drops repeated headers) / JPG or PNG (one image per page) |
| `.txt` `.log` `.md` | PDF |
| `.png` `.jpg` `.jpeg` `.bmp` `.tiff` `.webp` `.gif` | PDF (animated GIFs become multi-page) |

## PDF toolkit

All the usually-paid PDF features, free:

| Feature | Right-click menu | GUI (PDF Tools tab) | CLI (`pdf_tool.py`) |
|---------|:---:|:---:|---|
| Merge PDFs | | ✓ | `merge a.pdf b.pdf` |
| Split into pages | ✓ | ✓ | `split f.pdf` |
| Compress | ✓ | ✓ | `compress f.pdf` |
| Rotate 90/180/270° | ✓ (90°) | ✓ | `rotate f.pdf --deg 90` |
| Extract pages | | ✓ | `extract f.pdf --pages 1-3,5` |
| Remove pages | | ✓ | `remove f.pdf --pages 2` |
| Watermark | | ✓ | `watermark f.pdf --text "DRAFT"` |
| Password-protect (AES-256) | | ✓ | `protect f.pdf --password x` |
| Unlock (with password) | | ✓ | `unlock f.pdf --password x` |
| Pages → JPG | ✓ | ✓ | `quick_convert.py --to jpg f.pdf` |

Compression re-encodes embedded images and deflates content streams; if the
result wouldn't be smaller than the original, it tells you instead of writing
a bigger "compressed" file.

## Install

Requires Python 3.9+.

```powershell
pip install -r requirements.txt
python install_context_menu.py
```

That's it. The installer:

- adds the **Easy Convert** cascading right-click menu for 14 file types
  (per-user registry, no admin needed)
- creates a Start Menu shortcut for the GUI

> **Windows 11:** the menu lives in the classic context menu — right-click a
> file and choose **Show more options** (or press `Shift+F10`).

The first conversion after install can take ~10 s (Python cold start +
antivirus scan); after that it's a couple of seconds.

## Use

- **Quick convert (no app):** right-click a file → Show more options →
  Easy Convert → e.g. *Convert to Excel (.xlsx)*. A toast confirms the result.
- **GUI:** Start Menu → *Easy Convert*, or double-click `EasyConvert.pyw`.
  Drag files in, pick a target, convert. Batch-select multiple files at once.
- **Command line:**
  `python quick_convert.py --to pdf "report.csv"` (add `--no-toast` for scripts).

## Uninstall

```powershell
python uninstall_context_menu.py
```

## Web app

A small website with a download page and a full **online converter** — every
conversion and PDF tool above works in the browser (upload → convert →
download; multi-file results come back as a zip). Files are processed in a
per-request temp folder and deleted immediately; nothing is stored.

```bash
python webapp/server.py                # development, http://localhost:8000
```

For hosting (e.g. a home Linux server):

```bash
pip install waitress
waitress-serve --listen=0.0.0.0:8000 webapp.server:app
```

Uploads are capped at 200 MB per request.

## Linux

The conversion engine, PDF toolkit, GUI, and both CLIs are cross-platform:

```bash
pip install -r requirements.txt        # tkinter comes from: sudo apt install python3-tk
python quick_convert.py --to xlsx data.csv
python pdf_tool.py merge a.pdf b.pdf
python EasyConvert.pyw                 # the GUI
```

Only the Explorer right-click integration (`install_context_menu.py`) is
Windows-specific — file-manager context menus on Linux use their own
mechanisms (e.g. Nautilus scripts), which the CLIs plug into easily.

## Notes

- The right-click menu points at this folder's absolute path. If you move or
  rename the project folder, re-run `python install_context_menu.py`.
- Scanned/image-only PDFs have no embedded text to extract; you'll get a
  clear error toast instead of an empty file.

## Project layout

```
easy_convert/
  converters.py   conversion engine (openpyxl, pypdf, fpdf2, Pillow, pypdfium2)
  pdf_tools.py    PDF toolkit: merge/split/compress/rotate/watermark/protect...
  notify.py       toast popup shown after quick conversions
  gui.py          CustomTkinter desktop app (Convert + PDF Tools tabs)
quick_convert.py           headless converter used by the right-click menu
pdf_tool.py                headless PDF toolkit used by the right-click menu
EasyConvert.pyw            GUI launcher (no console window)
install_context_menu.py    adds registry entries + Start Menu shortcut
uninstall_context_menu.py  removes them
```
