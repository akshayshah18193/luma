"""Print the CHANGELOG.md section for a version, used as the GitHub Release notes.

python scripts/release_notes.py 0.8.0"""
import sys
from pathlib import Path


def section(text, version):
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("# "):
            if inside:
                break
            inside = line.startswith(f"# {version} ")
            if inside:
                out.append("## " + line[2:])
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip()


if __name__ == "__main__":
    notes = section((Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8"), sys.argv[1])
    if not notes:
        sys.exit(f"No CHANGELOG.md section for {sys.argv[1]}")
    print(notes)
    print("\nWindows x64, portable: extract the whole ZIP and run Luma\\Luma.exe. The build is unsigned, so Windows "
          "SmartScreen may ask for confirmation. Verify downloads against SHA256SUMS.txt.")
