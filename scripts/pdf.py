"""Print site/plan-a4.html to src/plan-a4.pdf with headless Chromium, and record
the SHA-256 of the page it was printed from in src/plan-a4.pdf.sha256, which
`build.py --check` compares with the page it builds.

Usage: make pdf   (builds, prints, then builds again to copy the PDF into site/)
The browser is $CHROMIUM, otherwise the first of BROWSERS found on PATH.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE, PDF = ROOT / "site" / "plan-a4.html", ROOT / "src" / "plan-a4.pdf"
DIGEST = ROOT / "src" / "plan-a4.pdf.sha256"
BROWSERS = ("chromium", "chromium-browser", "google-chrome")


def browser() -> str:
    found = os.environ.get("CHROMIUM") or next(filter(None, map(shutil.which, BROWSERS)), None)
    if not found:
        raise SystemExit(f"no browser: set CHROMIUM or install one of {', '.join(BROWSERS)}")
    return found


def main() -> int:
    if not PAGE.exists():
        raise SystemExit(f"{PAGE} is missing: run python3 scripts/build.py first")
    command = [browser(), "--headless", "--disable-gpu", "--no-pdf-header-footer",
               f"--print-to-pdf={PDF}", PAGE.as_uri()]
    subprocess.run(command, check=True, capture_output=True, timeout=120)
    DIGEST.write_text(hashlib.sha256(PAGE.read_bytes()).hexdigest() + "\n")
    print(f"printed {PDF.relative_to(ROOT)} from {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
