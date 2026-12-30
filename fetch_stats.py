"""Stáhne statistiky do data.json, spouští ho GitHub Actions."""
from pathlib import Path

from api.data import collect

Path("data.json").write_text(collect(), encoding="utf-8")
