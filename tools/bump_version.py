"""Bump the app version in one go.

Usage: python tools/bump_version.py bugfix|revision|feature|major|1.5.6.1

Updates VERSION, APP_VERSION and both README headings, and adds an
empty section for the new version at the top of CHANGELOG.md (if it is not there yet).
It does not commit or tag; do that yourself after filling in the changelog.
"""

import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def next_version(current, change):
    """Treat historical three-part versions as having a zero bugfix component."""
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+){3}", change):
        return change
    levels = ("major", "feature", "revision", "bugfix")
    if change not in levels or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,3}", current):
        raise ValueError("Invalid version or change type")
    parts = list(map(int, current.split(".")))
    if len(parts) == 3:
        parts.append(0)
    index = levels.index(change)
    parts[index] += 1
    parts[index + 1:] = [0] * (3 - index)
    return ".".join(map(str, parts))


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        new = next_version((ROOT / "VERSION").read_text(encoding="utf-8").strip(), argv[1])
    except ValueError:
        print(__doc__)
        return 2

    headings = {}
    for name in ("README.md", "README.en.md"):
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        updated, n = re.subn(
            r"\A# Lida3DCharaMakeStudio v[0-9]+(?:\.[0-9]+){0,3}(?=（|\n|$)",
            "# Lida3DCharaMakeStudio v" + new, text, count=1,
        )
        if n != 1:
            print("Version heading not found in", name)
            return 1
        headings[path] = updated

    html_path = ROOT / "3DCharaMakeStudio.html"
    html = html_path.read_text(encoding="utf-8")
    html, n = re.subn(r'const APP_VERSION = "[^"]*";', 'const APP_VERSION = "%s";' % new, html, count=1)
    if n != 1:
        print("APP_VERSION not found in 3DCharaMakeStudio.html")
        return 1
    (ROOT / "VERSION").write_text(new + "\n", encoding="utf-8")
    for path, updated in headings.items():
        path.write_bytes(updated.encode("utf-8"))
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
