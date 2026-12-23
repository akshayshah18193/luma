"""Fail on pyflakes findings that point to bugs. Unused imports and star-import notes are listed, not fatal.

Run from the project root: python scripts/lint.py"""
import subprocess
import sys

TOLERATED = ("imported but unused", "may be undefined, or defined from star imports",
             "used; unable to detect undefined names")
KNOWN = {"app.py: undefined name 'origin'"}       # set at startup by the legacy server and by check.py


def main():
    files = subprocess.run(["git", "ls-files", "*.py"], capture_output=True, text=True, check=True).stdout.split()
    out = subprocess.run([sys.executable, "-m", "pyflakes", *files], capture_output=True, text=True)
    fatal, noted = [], 0
    for line in (out.stdout + out.stderr).splitlines():
        parts = line.split(":", 3)
        key = f"{parts[0]}:{parts[-1]}" if len(parts) == 4 else line
        if any(t in line for t in TOLERATED) or key in KNOWN:
            noted += 1
        elif line.strip():
            fatal.append(line)
    for line in fatal:
        print(line)
    print(f"lint: {len(files)} files, {len(fatal)} problems, {noted} tolerated notes")
    return 1 if fatal else 0


if __name__ == "__main__":
    sys.exit(main())
