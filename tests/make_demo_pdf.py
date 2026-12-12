"""Write the non-fiction demo document (chart, table, vignette) for manual runs.

    uv run python -m tests.make_demo_pdf [ZIELDATEI]

Default target: output/demo/sachbuch-demo.pdf. Afterwards, for example:

    uv run book2audio script output/demo/sachbuch-demo.pdf
"""

from __future__ import annotations

import sys
from pathlib import Path

from tests.pdf_factory import build_nonfiction_demo_pdf

DEFAULT_TARGET = Path("output") / "demo" / "sachbuch-demo.pdf"


def main(argv: list[str]) -> int:
    target = Path(argv[0]) if argv else DEFAULT_TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    build_nonfiction_demo_pdf(target)
    print(f"Demo-Dokument geschrieben: {target}")
    print(f"Weiter mit: uv run book2audio script {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
