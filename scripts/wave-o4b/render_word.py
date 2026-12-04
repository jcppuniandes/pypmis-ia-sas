"""Render the verified native Word PDF using the bundled document renderer."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    source, pdf, pages = sys.argv[1:]
    bridge_file = ROOT / "scripts/operational-master-architecture/render_word_export.py"
    spec = importlib.util.spec_from_file_location("o4b_word_pdf_bridge", bridge_file)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    bridge.OUT = ROOT / "outputs/wave-o4b-maintenance-management-20261129"
    bridge.QA = ROOT / "outputs/.qa/wave-o4b-20261129"
    bridge.RENDERER = Path("C:/Users/Ricardo/.codex/plugins/cache/openai-primary-runtime/documents/26.1130.10127/skills/documents/render_docx.py")
    sys.argv = [str(bridge_file), source, pdf, pages]
    bridge.main()


if __name__ == "__main__":
    main()
