"""Check that README.txt and CHANGELOG.md name the version in VERSION.

With --against <git ref> (pull requests), also warn when app code changed but VERSION did not."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE = re.compile(r"\.(py|qml|spec|bat|c)$")


def main(args):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    problems = []
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        problems.append(f"VERSION must look like 1.2.3, found {version!r}")
    readme = (ROOT / "README.txt").read_text(encoding="utf-8").splitlines()[0]
    if f"Luma Desktop {version} " not in readme + " ":
        problems.append(f"README.txt first line should name {version}: {readme!r}")
    heading = next((l for l in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines() if l.startswith("# ")), "")
    if not heading.startswith(f"# {version} "):
        problems.append(f"CHANGELOG.md should start with '# {version} <title>', found {heading!r}")
    if "--against" in args:
        ref = args[args.index("--against") + 1]
        changed = subprocess.run(["git", "diff", "--name-only", f"{ref}...HEAD"], capture_output=True, text=True,
                                 cwd=ROOT).stdout.split()
        old = subprocess.run(["git", "show", f"{ref}:VERSION"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        if any(CODE.search(f) for f in changed) and old == version:
            # A warning, not a failure: some code changes are not worth a release (D4 in RELEASE_PLAN.md).
            print(f"::warning::App code changed but VERSION is still {version}. Merging will not publish a release.")
    for p in problems:
        print(f"::error::{p}")
    print(f"version {version}: {'ok' if not problems else 'mismatch'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
