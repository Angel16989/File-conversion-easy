"""Register Easy Convert in the Windows Explorer right-click menu.

Writes per-user registry keys (HKCU - no admin required) so that supported
file types get an "Easy Convert" cascading submenu. Each menu item launches
quick_convert.py headlessly via pythonw.exe.

Run:      python install_context_menu.py
Remove:   python uninstall_context_menu.py

Note: on Windows 11 the entries live in the classic menu - right-click a
file and choose "Show more options" (or press Shift+F10).
"""

from __future__ import annotations

import os
import subprocess
import sys
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUICK = ROOT / "quick_convert.py"
PDFTOOL = ROOT / "pdf_tool.py"
GUI = ROOT / "EasyConvert.pyw"
ICON = ROOT / "assets" / "easyconvert.ico"

# extension -> list of (key order/name, menu label, script, extra args)
MENUS: dict[tuple[str, ...], list[tuple[str, str, Path, str]]] = {
    (".csv",): [
        ("01_xlsx", "Convert to Excel (.xlsx)", QUICK, "--to xlsx"),
        ("02_pdf", "Convert to PDF", QUICK, "--to pdf"),
    ],
    (".xlsx",): [
        ("01_csv", "Convert to CSV", QUICK, "--to csv"),
        ("02_pdf", "Convert to PDF", QUICK, "--to pdf"),
    ],
    (".xlsm",): [
        ("01_csv", "Convert to CSV", QUICK, "--to csv"),
        ("02_xlsx", "Convert to Excel (.xlsx, macros removed)", QUICK,
         "--to xlsx"),
        ("03_pdf", "Convert to PDF", QUICK, "--to pdf"),
    ],
    (".txt", ".log", ".md"): [
        ("01_pdf", "Convert to PDF", QUICK, "--to pdf"),
    ],
    (".pdf",): [
        ("01_txt", "Extract text (.txt)", QUICK, "--to txt"),
        ("02_xlsx", "Extract tables to Excel (.xlsx)", QUICK, "--to xlsx"),
        ("03_csv", "Extract tables to CSV", QUICK, "--to csv"),
        ("04_jpg", "Convert pages to JPG", QUICK, "--to jpg"),
        ("05_split", "Split into pages", PDFTOOL, "split"),
        ("06_compress", "Compress", PDFTOOL, "compress"),
        ("07_rotate", "Rotate 90° clockwise", PDFTOOL, "rotate --deg 90"),
    ],
    (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".gif"): [
        ("01_pdf", "Convert to PDF", QUICK, "--to pdf"),
    ],
}


def pythonw() -> Path:
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return w if w.is_file() else exe


def refresh_shell() -> None:
    """Tell Explorer the file associations changed so menus update
    without a restart (SHChangeNotify SHCNE_ASSOCCHANGED)."""
    import ctypes
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def set_value(key, name: str | None, value: str) -> None:
    winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def install() -> None:
    for script in (QUICK, PDFTOOL):
        if not script.is_file():
            sys.exit(f"{script.name} not found at {script}")
    pyw = pythonw()
    icon = str(ICON) if ICON.is_file() else ""

    count = 0
    for exts, items in MENUS.items():
        for ext in exts:
            base = rf"Software\Classes\SystemFileAssociations\{ext}\shell\EasyConvert"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as key:
                set_value(key, "MUIVerb", "Easy Convert")
                set_value(key, "SubCommands", "")  # makes it a cascading menu
                if icon:
                    set_value(key, "Icon", icon)

            for order, label, script, extra in items:
                item = rf"{base}\shell\{order}"
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, item) as key:
                    set_value(key, "MUIVerb", label)
                    if icon:
                        set_value(key, "Icon", icon)
                cmd = f'"{pyw}" "{script}" {extra} "%1"'
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                      item + r"\command") as key:
                    set_value(key, None, cmd)

            # extra item: open the file in the full GUI
            if GUI.is_file():
                item = rf"{base}\shell\99_gui"
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, item) as key:
                    set_value(key, "MUIVerb", "Open in Easy Convert…")
                    set_value(key, "CommandFlags", "")
                    if icon:
                        set_value(key, "Icon", icon)
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                      item + r"\command") as key:
                    set_value(key, None, f'"{pyw}" "{GUI}" "%1"')
            count += 1

    refresh_shell()
    print(f"Installed 'Easy Convert' right-click menu for {count} file types.")
    print("Windows 11: entries appear under 'Show more options' (Shift+F10).")

    if create_start_menu_shortcut():
        print("Start Menu shortcut created - search 'Easy Convert' to open the app.")


def start_menu_lnk() -> Path:
    return (Path(os.environ["APPDATA"]) /
            r"Microsoft\Windows\Start Menu\Programs\Easy Convert.lnk")


def create_start_menu_shortcut() -> bool:
    if not GUI.is_file():
        return False
    lnk = start_menu_lnk()
    ps = (
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}'); "
        f"$s.TargetPath = '{pythonw()}'; "
        f"$s.Arguments = '\"{GUI}\"'; "
        f"$s.WorkingDirectory = '{ROOT}'; "
        + (f"$s.IconLocation = '{ICON}'; " if ICON.is_file() else "")
        + "$s.Save()"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True)
    return r.returncode == 0 and lnk.is_file()


if __name__ == "__main__":
    install()
