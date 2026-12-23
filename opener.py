"""Decide whether a document may be handed to its default app, and say why not.

Luma itself never runs anything in a file. Handing a file to another app does let that app run what is in
it, so only document types are offered, after a confirmation, and files that visibly carry code are refused:
Office macros, OpenDocument Basic or scripts, embedded objects in RTF, JavaScript or launch actions in a PDF.
The checks look at what can be seen without running anything; the other app's own protections still apply."""
import re
import zipfile
from pathlib import Path

KINDS = {
    "pdf": "PDF document", "docx": "Word document", "doc": "Word 97-2003 document",
    "xlsx": "Excel workbook", "xls": "Excel 97-2003 workbook", "pptx": "PowerPoint presentation",
    "ppt": "PowerPoint 97-2003 presentation", "odt": "OpenDocument text", "ods": "OpenDocument spreadsheet",
    "odp": "OpenDocument presentation", "rtf": "Rich Text document", "epub": "EPUB e-book",
    "txt": "text file", "md": "Markdown file", "csv": "CSV file",
}
SCAN = 50_000_000            # bytes read when looking for code in a file

OLE_MACROS = re.compile(rb"_\x00V\x00B\x00A\x00_\x00P\x00R\x00O\x00J\x00E\x00C\x00T|M\x00a\x00c\x00r\x00o\x00s\x00\x00\x00"
                        rb"|_VBA_PROJECT|V\x00B\x00A\x00\x00\x00")
PDF_CODE = re.compile(rb"/(JavaScript|Launch)\b")
RTF_OBJECT = re.compile(rb"\\obj(data|ocx|emb|link|autlink|sub|pub|class)\b|\\object\b")


def check(path):
    """(allowed, kind, reason). kind names the type for the confirmation; reason says why it is refused."""
    path = Path(path)
    ext = path.suffix[1:].lower()
    kind = KINDS.get(ext)
    if not kind:
        return False, "", "Luma opens only documents in other apps."
    try:
        if ext in ("docx", "xlsx", "pptx", "odt", "ods", "odp", "epub"):
            with zipfile.ZipFile(path) as z:
                names = [n.lower() for n in z.namelist()]
            if any(n.endswith(("vbaproject.bin", "vbadata.xml")) for n in names):
                return False, kind, "This file contains macros, so Luma will not open it in another app."
            if any(n.startswith(("basic/", "scripts/")) for n in names):
                return False, kind, "This file contains scripts, so Luma will not open it in another app."
        elif ext in ("doc", "xls", "ppt", "pdf", "rtf"):
            with open(path, "rb") as f:
                data = f.read(SCAN)
            if ext == "pdf" and PDF_CODE.search(data):
                return False, kind, "This PDF contains scripts or launch actions, so Luma will not open it in another app."
            if ext == "rtf" and RTF_OBJECT.search(data):
                return False, kind, "This file contains embedded objects, so Luma will not open it in another app."
            if ext in ("doc", "xls", "ppt") and OLE_MACROS.search(data):
                return False, kind, "This file contains macros, so Luma will not open it in another app."
    except (OSError, zipfile.BadZipFile, ValueError, RuntimeError):
        return False, kind, "This file could not be checked, so Luma will not open it in another app."
    return True, kind, ""
