"""Fail when the app ZIP grew by more than 5 MB over the latest GitHub Release (PLAN.md budget).

Uses the gh CLI with GH_TOKEN. No release yet, or no gh: nothing to compare. SIZE_OK=true (the pull request
label size-ok) turns the failure into a notice."""
import json
import os
import subprocess
import sys
from pathlib import Path

LIMIT = 5_000_000
ROOT = Path(__file__).resolve().parent.parent


def main():
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    built = ROOT / "release" / f"Luma-{version}-Windows-x64.zip"
    size = built.stat().st_size
    try:
        out = subprocess.run(["gh", "release", "view", "--json", "tagName,assets"], capture_output=True, text=True,
                             cwd=ROOT, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        print("size check: gh unavailable, nothing to compare")
        return 0
    if out.returncode:
        print("size check: no earlier release, nothing to compare")
        return 0
    info = json.loads(out.stdout)
    old = next((a["size"] for a in info["assets"] if a["name"].endswith("-Windows-x64.zip")), None)
    if old is None:
        print(f"size check: {info['tagName']} has no app ZIP, nothing to compare")
        return 0
    grew = size - old
    print(f"size check: {size / 1e6:.1f} MB now, {old / 1e6:.1f} MB in {info['tagName']} ({grew / 1e6:+.1f} MB)")
    if grew > LIMIT:
        if os.environ.get("SIZE_OK", "").lower() == "true":
            print("::notice::App ZIP grew more than 5 MB; allowed by the size-ok label.")
            return 0
        print("::error::App ZIP grew more than 5 MB. Shrink it, or add the size-ok label if the growth is intended.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
