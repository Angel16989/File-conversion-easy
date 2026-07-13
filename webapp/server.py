"""Easy Convert web app: download site + online converter.

Run (development):
    python webapp/server.py            -> http://localhost:8000

Run (production, e.g. on a home Linux server):
    pip install waitress
    waitress-serve --listen=0.0.0.0:8000 webapp.server:app

Every conversion runs in a per-request temp directory that is deleted
after the response is built; nothing uploaded is kept.
"""

from __future__ import annotations

import io
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from easy_convert import pdf_tools as pt                    # noqa: E402
from easy_convert.converters import (ConversionError,      # noqa: E402
                                     SUPPORTED, convert)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB

CONVERT_ACTIONS = set(SUPPORTED)  # xlsx, csv, pdf, txt, jpg, png
PDF_ACTIONS = {"merge", "split", "compress", "rotate",
               "extract", "remove", "watermark", "protect", "unlock"}
ALLOWED_EXTS = {".pdf"} | {e for exts in SUPPORTED.values() for e in exts}


def _safe_stem(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", stem).strip(". ")
    return stem[:80] or "file"


def _save_uploads(tmp: Path) -> list[Path]:
    saved = []
    for f in request.files.getlist("files"):
        if not f.filename:
            continue
        ext = Path(f.filename).suffix.lower()
        if ext not in ALLOWED_EXTS:
            raise ConversionError(f"Unsupported file type: {ext or 'none'}")
        dst = tmp / f"{_safe_stem(f.filename)}{ext}"
        n = 1
        while dst.exists():
            dst = tmp / f"{_safe_stem(f.filename)} ({n}){ext}"
            n += 1
        f.save(dst)
        saved.append(dst)
    if not saved:
        raise ConversionError("No files uploaded")
    return saved


def _respond(outputs: list[Path], zip_name: str):
    """Send one file directly, or several as a zip - from memory, so the
    temp dir can be deleted immediately."""
    if len(outputs) == 1:
        out = outputs[0]
        data = io.BytesIO(out.read_bytes())
        return send_file(data, as_attachment=True, download_name=out.name)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for out in outputs:
            z.write(out, arcname=out.name)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=zip_name)


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/process")
def process():
    action = request.form.get("action", "").lower()
    tmp = Path(tempfile.mkdtemp(prefix="easyconvert_"))
    try:
        files = _save_uploads(tmp)
        params = {
            "pages": request.form.get("pages", "").strip(),
            "text": request.form.get("text", "").strip(),
            "password": request.form.get("password", ""),
            "deg": int(request.form.get("deg", 90) or 90),
        }
        outputs: list[Path] = []

        if action in CONVERT_ACTIONS:
            for f in files:
                outputs.extend(convert(f, action))
        elif action == "merge":
            outputs.append(pt.merge(files))
        elif action in PDF_ACTIONS:
            for f in files:
                if action == "split":
                    outputs.extend(pt.split(f))
                elif action == "compress":
                    outputs.append(pt.compress(f))
                elif action == "rotate":
                    outputs.append(pt.rotate(f, params["deg"]))
                elif action == "extract":
                    outputs.append(pt.extract_pages(f, params["pages"]))
                elif action == "remove":
                    outputs.append(pt.remove_pages(f, params["pages"]))
                elif action == "watermark":
                    outputs.append(pt.watermark(f, params["text"]))
                elif action == "protect":
                    outputs.append(pt.protect(f, params["password"]))
                elif action == "unlock":
                    outputs.append(pt.unlock(f, params["password"]))
        else:
            raise ConversionError(f"Unknown action: {action or 'none'}")

        zip_name = f"{files[0].stem} ({action}).zip"
        return _respond(outputs, zip_name)
    except ConversionError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        app.logger.exception("conversion failed")
        return jsonify(error=f"{type(e).__name__}: {e}"), 500
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.errorhandler(413)
def too_large(e):
    return jsonify(error="File too large (max 200 MB)"), 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
