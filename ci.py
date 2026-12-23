"""Make test failures readable on GitHub without signing in: on Actions, each failure also becomes an error
annotation, which the public API shows. Locally this does nothing beyond the usual traceback."""
import os
import sys
import traceback

ON_ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"


def annotate(title, text):
    if ON_ACTIONS:
        body = text[-6000:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::error title={title}::{body}", flush=True)


def install(title):
    """Report an uncaught exception of a test script as an annotation, then fail as usual."""
    previous = sys.excepthook

    def hook(kind, value, tb):
        annotate(title, "".join(traceback.format_exception(kind, value, tb)))
        previous(kind, value, tb)
    sys.excepthook = hook
