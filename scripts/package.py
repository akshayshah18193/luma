"""Package release\\Luma into release\\Luma-<version>-Windows-x64.zip, optionally add a source zip, and write
SHA256SUMS.txt for what was made. Run after Build.bat's PyInstaller step.

python scripts/package.py [--source]"""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "release"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(args):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    app = OUT / "Luma"
    if not (app / "Luma.exe").is_file():
        sys.exit("release\\Luma\\Luma.exe not found. Run the PyInstaller build first.")
    made = []
    target = OUT / f"Luma-{version}-Windows-x64.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                z.write(path, Path("Luma") / path.relative_to(app))
    made.append(target)
    if "--source" in args:
        source = OUT / f"Luma-{version}-source.zip"
        subprocess.run(["git", "archive", "--format", "zip", "--prefix", f"Luma-{version}-source/", "-o", str(source),
                        "HEAD"], cwd=ROOT, check=True)
        made.append(source)
    sums = OUT / "SHA256SUMS.txt"
    # LF endings, so `sha256sum -c` works on every system, not only on Windows.
    sums.write_text("".join(f"{sha256(p)}  {p.name}\n" for p in made), encoding="utf-8", newline="\n")
    for p in made + [sums]:
        print(f"{p.name}  {p.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
