"""Reuse the independent Project 14 read-only observer, with a new O4B cut."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("o4b_project14_observer", ROOT / "scripts/wave-o2c/preservation.py")
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)
observer.OUT = ROOT / "outputs/.qa/wave-o4b-20261129/project-14"

if __name__ == "__main__":
    observer.main()
