"""Easy Convert desktop GUI (CustomTkinter).

Two tabs: Convert (any supported format) and PDF Tools (merge, split,
compress, rotate, extract/remove pages, watermark, protect, unlock).
Outputs land next to the source file, same as quick convert.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from easy_convert.converters import convert, targets_for

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False

ACCENT = "#7c3aed"
ACCENT_HOVER = "#6d28d9"

TARGET_LABELS = {
    "xlsx": "Excel (.xlsx)",
    "csv": "CSV (.csv)",
    "pdf": "PDF (.pdf)",
    "txt": "Text (.txt)",
    "jpg": "JPG images",
    "png": "PNG images",
}

BROWSE_TYPES = [
    ("All supported", "*.csv;*.xlsx;*.pdf;*.txt;*.log;*.md;"
                      "*.png;*.jpg;*.jpeg;*.bmp;*.tiff;*.tif;*.webp;*.gif"),
    ("All files", "*.*"),
]


def _open_file(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)])
    else:
        subprocess.run(["xdg-open", str(path)])


def _show_in_folder(path: Path) -> None:
    if sys.platform == "win32":
        subprocess.run(["explorer", "/select,", str(path)])
    elif sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)])
    else:
        _open_file(path.parent)


def _fmt_size(path: Path) -> str:
    n = float(path.stat().st_size)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


class App:
    def __init__(self) -> None:
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("dark-blue")

        if HAS_DND:
            class _CTkDnD(ctk.CTk, TkinterDnD.DnDWrapper):
                def __init__(self, *a, **kw):
                    super().__init__(*a, **kw)
                    self.TkdndVersion = TkinterDnD._require(self)
            self.root = _CTkDnD()
        else:
            self.root = ctk.CTk()

        self.root.title("Easy Convert")
        self.root.geometry("600x720")
        self.root.minsize(540, 620)

        icon = Path(__file__).resolve().parent.parent / "assets" / "easyconvert.ico"
        if icon.is_file():
            try:
                self.root.iconbitmap(str(icon))
            except Exception:
                pass

        self.files: list[Path] = []
        self.pdfs: list[Path] = []
        self.target = ctk.StringVar(value="")
        self._label_to_key: dict[str, str] = {}
        self._build()

        if HAS_DND:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)

    # ------------------------------------------------------------------ UI

    def _build(self) -> None:
        header = ctk.CTkFrame(self.root, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(18, 4))
        ctk.CTkLabel(header, text="⚡ Easy Convert",
                     font=ctk.CTkFont("Segoe UI", 26, "bold")).pack(side="left")
        ctk.CTkLabel(header, text="convert anything, one click",
                     font=ctk.CTkFont("Segoe UI", 12),
                     text_color="gray60").pack(side="left", padx=12, pady=(8, 0))

        self.tabs = ctk.CTkTabview(
            self.root, corner_radius=14,
            segmented_button_selected_color=ACCENT,
            segmented_button_selected_hover_color=ACCENT_HOVER)
        self.tabs.pack(fill="x", padx=20, pady=(0, 4))
        self._build_convert_tab(self.tabs.add("Convert"))
        self._build_pdf_tab(self.tabs.add("PDF Tools"))

        self.progress = ctk.CTkProgressBar(self.root, mode="indeterminate",
                                           progress_color=ACCENT, height=6)

        ctk.CTkLabel(self.root, text="Results",
                     font=ctk.CTkFont("Segoe UI", 13, "bold"),
                     anchor="w").pack(fill="x", padx=28, pady=(6, 0))
        self.history = ctk.CTkScrollableFrame(self.root, corner_radius=12)
        self.history.pack(fill="both", expand=True, padx=24, pady=(4, 18))

    def _build_convert_tab(self, tab) -> None:
        self.drop = ctk.CTkFrame(tab, corner_radius=14,
                                 border_width=2, border_color=ACCENT)
        self.drop.pack(fill="x", padx=8, pady=(8, 6), ipady=14)
        self.drop_label = ctk.CTkLabel(
            self.drop,
            text=("Drop files here  ·  or click to browse" if HAS_DND
                  else "Click to browse for files"),
            font=ctk.CTkFont("Segoe UI", 14), text_color="gray70")
        self.drop_label.pack(expand=True, pady=6)
        for w in (self.drop, self.drop_label):
            w.bind("<Button-1>", lambda e: self._browse())
            w.configure(cursor="hand2")

        self.file_label = ctk.CTkLabel(tab, text="No files selected",
                                       font=ctk.CTkFont("Segoe UI", 12),
                                       text_color="gray60", wraplength=500,
                                       justify="left")
        self.file_label.pack(fill="x", padx=12, pady=(2, 2))

        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(row, text="Convert to:",
                     font=ctk.CTkFont("Segoe UI", 13, "bold")).pack(side="left")
        self.seg = ctk.CTkSegmentedButton(
            row, values=[" — "], state="disabled",
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            command=lambda v: self.target.set(self._label_to_key.get(v, "")))
        self.seg.pack(side="left", padx=12, fill="x", expand=True)

        self.go = ctk.CTkButton(tab, text="Convert",
                                font=ctk.CTkFont("Segoe UI", 15, "bold"),
                                height=42, corner_radius=12,
                                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                state="disabled", command=self._convert)
        self.go.pack(fill="x", padx=8, pady=(8, 8))

    def _build_pdf_tab(self, tab) -> None:
        pick = ctk.CTkFrame(tab, fg_color="transparent")
        pick.pack(fill="x", padx=8, pady=(8, 2))
        ctk.CTkButton(pick, text="Choose PDF(s)…", width=130, height=32,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=self._browse_pdfs).pack(side="left")
        self.pdf_label = ctk.CTkLabel(pick, text="or drop PDFs on this window",
                                      font=ctk.CTkFont("Segoe UI", 12),
                                      text_color="gray60", anchor="w",
                                      wraplength=360, justify="left")
        self.pdf_label.pack(side="left", padx=10, fill="x", expand=True)

        def btn(parent, text, cmd, **kw):
            return ctk.CTkButton(parent, text=text, command=cmd, height=32,
                                 fg_color="transparent", border_width=1,
                                 border_color=ACCENT, **kw)

        r1 = ctk.CTkFrame(tab, fg_color="transparent")
        r1.pack(fill="x", padx=8, pady=4)
        btn(r1, "Merge PDFs", self._op_merge).pack(side="left", expand=True,
                                                   fill="x", padx=(0, 4))
        btn(r1, "Split into pages", lambda: self._op_single("split")).pack(
            side="left", expand=True, fill="x", padx=4)
        btn(r1, "Compress", lambda: self._op_single("compress")).pack(
            side="left", expand=True, fill="x", padx=(4, 0))

        r2 = ctk.CTkFrame(tab, fg_color="transparent")
        r2.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(r2, text="Rotate:",
                     font=ctk.CTkFont("Segoe UI", 12)).pack(side="left")
        self.rot = ctk.CTkOptionMenu(r2, values=["90° ↻", "180°", "270° ↺"],
                                     width=100, fg_color=ACCENT,
                                     button_color=ACCENT_HOVER)
        self.rot.pack(side="left", padx=8)
        btn(r2, "Apply", lambda: self._op_single("rotate"),
            width=90).pack(side="left")

        r3 = ctk.CTkFrame(tab, fg_color="transparent")
        r3.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(r3, text="Pages:",
                     font=ctk.CTkFont("Segoe UI", 12)).pack(side="left")
        self.pages_entry = ctk.CTkEntry(r3, placeholder_text="e.g. 1-3,5",
                                        width=120)
        self.pages_entry.pack(side="left", padx=8)
        btn(r3, "Extract", lambda: self._op_single("extract"),
            width=90).pack(side="left", padx=(0, 4))
        btn(r3, "Remove", lambda: self._op_single("remove"),
            width=90).pack(side="left")

        r4 = ctk.CTkFrame(tab, fg_color="transparent")
        r4.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(r4, text="Watermark:",
                     font=ctk.CTkFont("Segoe UI", 12)).pack(side="left")
        self.wm_entry = ctk.CTkEntry(r4, placeholder_text="e.g. CONFIDENTIAL")
        self.wm_entry.pack(side="left", padx=8, fill="x", expand=True)
        btn(r4, "Apply", lambda: self._op_single("watermark"),
            width=90).pack(side="left")

        r5 = ctk.CTkFrame(tab, fg_color="transparent")
        r5.pack(fill="x", padx=8, pady=(4, 8))
        ctk.CTkLabel(r5, text="Password:",
                     font=ctk.CTkFont("Segoe UI", 12)).pack(side="left")
        self.pw_entry = ctk.CTkEntry(r5, placeholder_text="password", show="•",
                                     width=140)
        self.pw_entry.pack(side="left", padx=8)
        btn(r5, "Protect", lambda: self._op_single("protect"),
            width=90).pack(side="left", padx=(0, 4))
        btn(r5, "Unlock", lambda: self._op_single("unlock"),
            width=90).pack(side="left")

    # -------------------------------------------------------------- inputs

    def _on_drop(self, event) -> None:
        paths = [Path(p) for p in self.root.tk.splitlist(event.data)]
        files = [p for p in paths if p.is_file()]
        if not files:
            return
        if (self.tabs.get() == "PDF Tools"
                and all(f.suffix.lower() == ".pdf" for f in files)):
            self._set_pdfs(files)
        else:
            self.tabs.set("Convert")
            self._set_files(files)

    def _browse(self) -> None:
        picked = filedialog.askopenfilenames(title="Choose files to convert",
                                             filetypes=BROWSE_TYPES)
        if picked:
            self._set_files([Path(p) for p in picked])

    def _browse_pdfs(self) -> None:
        picked = filedialog.askopenfilenames(
            title="Choose PDF(s)", filetypes=[("PDF files", "*.pdf")])
        if picked:
            self._set_pdfs([Path(p) for p in picked])

    def _set_pdfs(self, files: list[Path]) -> None:
        self.pdfs = [f for f in files if f.suffix.lower() == ".pdf"]
        names = ", ".join(f.name for f in self.pdfs[:3])
        if len(self.pdfs) > 3:
            names += f"  (+{len(self.pdfs) - 3} more)"
        self.pdf_label.configure(text=names or "No PDFs selected")

    def _set_files(self, files: list[Path]) -> None:
        files = [f for f in files if targets_for(f)]
        if not files:
            self.file_label.configure(
                text="That file type isn't supported yet.", text_color="#f87171")
            return
        self.files = files
        names = ", ".join(f.name for f in files[:3])
        if len(files) > 3:
            names += f"  (+{len(files) - 3} more)"
        self.file_label.configure(text=f"Selected: {names}", text_color="gray80")

        common = set(targets_for(files[0]))
        for f in files[1:]:
            common &= set(targets_for(f))
        targets = [t for t in TARGET_LABELS if t in common]
        if not targets:
            self.file_label.configure(
                text="Selected files have no common target format — "
                     "convert them one at a time.", text_color="#f87171")
            self.seg.configure(values=[" — "], state="disabled")
            self.go.configure(state="disabled")
            return

        self._label_to_key = {TARGET_LABELS[t]: t for t in targets}
        labels = list(self._label_to_key)
        self.seg.configure(values=labels, state="normal")
        self.seg.set(labels[0])
        self.target.set(targets[0])
        self.go.configure(state="normal")

    # ---------------------------------------------------------- conversion

    def _convert(self) -> None:
        files, target = list(self.files), self.target.get()
        if not files or not target:
            return
        self.go.configure(state="disabled", text="Converting…")
        self._start_progress()

        def work():
            results = []
            for f in files:
                try:
                    outs = convert(f, target)
                    for out in outs:
                        results.append((True, f"{f.name}  →  {out.name}", out))
                except Exception as e:
                    results.append((False, f"{f.name}: {e}", None))
            self.root.after(0, self._convert_done, results)

        threading.Thread(target=work, daemon=True).start()

    def _convert_done(self, results) -> None:
        self._stop_progress()
        self.go.configure(state="normal", text="Convert")
        for ok, text, out in results:
            self._add_result(ok, text, out)

    # ----------------------------------------------------------- PDF tools

    def _op_merge(self) -> None:
        if len(self.pdfs) < 2:
            self._add_result(False, "Merge needs at least two PDFs "
                                    "(use Choose PDF(s) or drop them here)", None)
            return
        pdfs = list(self.pdfs)

        def work():
            from easy_convert import pdf_tools as pt
            try:
                out = pt.merge(pdfs)
                return [(True, f"Merged {len(pdfs)} files  →  {out.name}", out)]
            except Exception as e:
                return [(False, f"Merge failed: {e}", None)]

        self._run_bg(work)

    def _op_single(self, op: str) -> None:
        if not self.pdfs:
            self._add_result(False, "Choose a PDF first", None)
            return
        pdfs = list(self.pdfs)
        pages = self.pages_entry.get().strip()
        wm_text = self.wm_entry.get().strip()
        password = self.pw_entry.get()
        degrees = {"90° ↻": 90, "180°": 180, "270° ↺": 270}[self.rot.get()]

        def work():
            from easy_convert import pdf_tools as pt
            results = []
            for src in pdfs:
                try:
                    if op == "split":
                        outs = pt.split(src)
                        results.append(
                            (True, f"{src.name}  →  {len(outs)} pages",
                             outs[0]))
                    elif op == "compress":
                        before = _fmt_size(src)
                        out = pt.compress(src)
                        results.append(
                            (True, f"{out.name}   ({before} → {_fmt_size(out)})",
                             out))
                    elif op == "rotate":
                        out = pt.rotate(src, degrees)
                        results.append((True, f"Rotated  →  {out.name}", out))
                    elif op == "extract":
                        out = pt.extract_pages(src, pages)
                        results.append((True, f"Extracted  →  {out.name}", out))
                    elif op == "remove":
                        out = pt.remove_pages(src, pages)
                        results.append((True, f"Removed pages  →  {out.name}",
                                        out))
                    elif op == "watermark":
                        out = pt.watermark(src, wm_text)
                        results.append((True, f"Watermarked  →  {out.name}",
                                        out))
                    elif op == "protect":
                        out = pt.protect(src, password)
                        results.append((True, f"Protected  →  {out.name}", out))
                    elif op == "unlock":
                        out = pt.unlock(src, password)
                        results.append((True, f"Unlocked  →  {out.name}", out))
                except Exception as e:
                    results.append((False, f"{src.name}: {e}", None))
            return results

        self._run_bg(work)

    def _run_bg(self, work) -> None:
        self._start_progress()

        def runner():
            results = work()
            self.root.after(0, self._bg_done, results)

        threading.Thread(target=runner, daemon=True).start()

    def _bg_done(self, results) -> None:
        self._stop_progress()
        for ok, text, out in results:
            self._add_result(ok, text, out)

    # -------------------------------------------------------------- shared

    def _start_progress(self) -> None:
        self.progress.pack(fill="x", padx=24, pady=(2, 2),
                           before=self.history)
        self.progress.start()

    def _stop_progress(self) -> None:
        self.progress.stop()
        self.progress.pack_forget()

    def _add_result(self, ok: bool, text: str, out: Path | None) -> None:
        row = ctk.CTkFrame(self.history, corner_radius=10)
        row.pack(fill="x", pady=3, padx=2)
        color = "#4ade80" if ok else "#f87171"
        mark = "✓" if ok else "✕"
        ctk.CTkLabel(row, text=f"{mark}  {text}",
                     font=ctk.CTkFont("Segoe UI", 12), text_color=color,
                     anchor="w", wraplength=350, justify="left").pack(
            side="left", padx=10, pady=8, fill="x", expand=True)
        if ok and out is not None:
            ctk.CTkButton(row, text="Open", width=54, height=26,
                          fg_color="transparent", border_width=1,
                          command=lambda p=out: _open_file(p)).pack(
                side="right", padx=(2, 8))
            ctk.CTkButton(row, text="Folder", width=60, height=26,
                          fg_color="transparent", border_width=1,
                          command=lambda p=out: _show_in_folder(p)).pack(
                side="right", padx=2)

    # ---------------------------------------------------------------- run

    def preload(self, paths: list[str]) -> None:
        files = [Path(p) for p in paths if Path(p).is_file()]
        if not files:
            return
        if all(f.suffix.lower() == ".pdf" for f in files):
            self._set_pdfs(files)
        self._set_files(files)

    def run(self) -> None:
        self.root.mainloop()


def main(argv: list[str] | None = None) -> None:
    import sys
    app = App()
    app.preload(argv if argv is not None else sys.argv[1:])
    app.run()


if __name__ == "__main__":
    main()
