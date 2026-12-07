"""Bump the app version in one go.

Usage:  python tools/bump_version.py 1.2.0

Updates VERSION, the APP_VERSION constant in 3DCharaMakeStudio.html, and adds an
empty section for the new version at the top of CHANGELOG.md (if it is not there yet).
It does not commit or tag; do that yourself after filling in the changelog.
"""

import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv):
    if len(argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", argv[1]):
        print(__doc__)
        return 2
    new = argv[1]

    (ROOT / "VERSION").write_text(new + "\n", encoding="utf-8")

    html_path = ROOT / "3DCharaMakeStudio.html"
    html = html_path.read_text(encoding="utf-8")
    html, n = re.subn(r'const APP_VERSION = "[^"]*";', 'const APP_VERSION = "%s";' % new, html, count=1)
    if n != 1:
        print("APP_VERSION not found in 3DCharaMakeStudio.html")
        return 1
    html_path.write_bytes(html.encode("utf-8"))

    log_path = ROOT / "CHANGELOG.md"
    log = log_path.read_text(encoding="utf-8")
    if "## [%s]" % new not in log:
        head = "## [%s] - %s\n\n- \n\n" % (new, time.strftime("%Y-%m-%d"))
        i = log.find("## [")
        log = log + "\n" + head if i < 0 else log[:i] + head + log[i:]
        log_path.write_bytes(log.encode("utf-8"))

    print("version ->", new)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
