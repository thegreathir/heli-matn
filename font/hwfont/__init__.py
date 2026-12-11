"""Handwriting-to-font pipeline for the two committed Persian handwriting collections."""

from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent.parent
REPO = FONT_DIR.parent
WORK = FONT_DIR / "work"
OUTPUT = FONT_DIR / "output"
VENDOR = FONT_DIR / "vendor"
VAZIR_DIR = VENDOR / "vazirmatn" / "fonts" / "ttf"
FAMILY = "Heli Matn Hand"
PS_NAME = "HeliMatnHand"
