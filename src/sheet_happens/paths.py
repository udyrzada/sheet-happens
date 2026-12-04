"""Localização dos recursos no código-fonte, no wheel e no executável."""
from __future__ import annotations

import sys
from pathlib import Path


def assets_dir() -> Path:
    return Path(__file__).resolve().parent / "assets"


def bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
