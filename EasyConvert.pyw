"""Launcher for the Easy Convert GUI (double-click me, no console window).

Optionally pass file paths to preload them: EasyConvert.pyw "file.csv"
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from easy_convert.gui import main

main(sys.argv[1:])
