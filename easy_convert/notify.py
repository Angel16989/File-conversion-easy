"""Tiny dependency-free toast popup shown after a quick conversion.

Uses a frameless always-on-top tkinter window in the bottom-right corner
that closes itself, so the right-click flow never opens a real app window.
"""

from __future__ import annotations

import tkinter as tk

ACCENT_OK = "#16a34a"
ACCENT_ERR = "#dc2626"
BG = "#1e1e2e"
FG = "#f4f4f5"
FG_DIM = "#a1a1aa"


def toast(title: str, message: str, ok: bool = True, ms: int = 3500) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        return  # no display; conversion already happened, just exit quietly

    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=BG)

    accent = ACCENT_OK if ok else ACCENT_ERR
    tk.Frame(root, bg=accent, width=5).pack(side="left", fill="y")

    body = tk.Frame(root, bg=BG, padx=14, pady=10)
    body.pack(side="left", fill="both", expand=True)
    icon = "✓" if ok else "✕"
    tk.Label(body, text=f"{icon}  {title}", bg=BG, fg=accent,
             font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
    tk.Label(body, text=message, bg=BG, fg=FG if ok else FG_DIM,
             font=("Segoe UI", 9), anchor="w", justify="left",
             wraplength=340).pack(fill="x", pady=(3, 0))

    root.update_idletasks()
    w = max(root.winfo_reqwidth(), 300)
    h = root.winfo_reqheight()
    x = root.winfo_screenwidth() - w - 16
    y = root.winfo_screenheight() - h - 60
    root.geometry(f"{w}x{h}+{x}+{y}")

    root.bind("<Button-1>", lambda e: root.destroy())
    root.after(ms, root.destroy)

    # gentle fade-in
    try:
        root.attributes("-alpha", 0.0)
        for i in range(1, 11):
            root.after(i * 18, lambda a=i / 10: root.attributes("-alpha", a))
    except tk.TclError:
        pass

    root.mainloop()
