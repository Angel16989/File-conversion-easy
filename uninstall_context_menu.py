"""Remove the Easy Convert right-click menu entries added by
install_context_menu.py."""

from __future__ import annotations

import winreg

from install_context_menu import MENUS, refresh_shell, start_menu_lnk


def delete_tree(root, path: str) -> bool:
    try:
        with winreg.OpenKey(root, path, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                except OSError:
                    break
                delete_tree(root, path + "\\" + child)
        winreg.DeleteKey(root, path)
        return True
    except FileNotFoundError:
        return False


def uninstall() -> None:
    removed = 0
    for exts in MENUS:
        for ext in exts:
            path = (rf"Software\Classes\SystemFileAssociations"
                    rf"\{ext}\shell\EasyConvert")
            if delete_tree(winreg.HKEY_CURRENT_USER, path):
                removed += 1
    print(f"Removed Easy Convert menu entries for {removed} file types.")

    lnk = start_menu_lnk()
    if lnk.is_file():
        lnk.unlink()
        print("Removed Start Menu shortcut.")
    refresh_shell()


if __name__ == "__main__":
    uninstall()
