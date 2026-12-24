"""Read the text inside documents, for search. Read-only: files are opened for reading and nothing in them
is ever run, loaded or followed (no macros, scripts, embedded objects, external links or entities).

extract(path) returns a list of pages, each (label, text). A page is a PDF page, a slide, a sheet, an
e-book chapter, or about PAGE_CHARS characters of other text; label is what a search hit shows next to its
snippet ("p. 12", "Slide 4", "Sheet: Budget") or "" when the position needs no name.

It raises Skipped for files that are not read on purpose (type not indexed, too big) and Unreadable for
files that cannot be read (damaged, encrypted, over a budget, too slow). Both are remembered by the index
until the file changes, so a bad file is never retried in a loop."""
import html.parser
import io
import posixpath
import re
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_FILE = 50_000_000        # bytes; bigger files are skipped
MAX_CHARS = 200_000          # characters kept per file
MAX_PDF_PAGES = 300
ZIP_BUDGET = 20_000_000      # uncompressed bytes read from one archive
TEXT_READ = 400_000          # bytes read from a plain-text file
BINARY_READ = 20_000_000     # bytes scanned in an old binary Office file
PAGE_CHARS = 10_000          # size of a "page" of flowing text
TIME_LIMIT = 20.0            # seconds per file

PLAIN = {"txt", "md", "csv"}
ZIPPED = {"docx", "xlsx", "pptx", "odt", "ods", "odp", "epub"}
BINARY = {"doc", "xls", "ppt"}
INDEXED = PLAIN | ZIPPED | BINARY | {"rtf", "pdf"}


class Skipped(Exception):
    """Not read on purpose."""


class Unreadable(Exception):
    """Could not be read."""


def extract(path, ext=None, deadline=None):
    path = Path(path)
    ext = (ext or path.suffix[1:]).lower()
    if ext not in INDEXED:
        raise Skipped("not a searchable type")
    size = path.stat().st_size
    if size > MAX_FILE:
        raise Skipped("too big")
    if size == 0:
        return []
    clock = Clock(deadline or time.monotonic() + TIME_LIMIT)
    try:
        if ext in PLAIN:
            pages = paginate(read_plain(path))
        elif ext == "rtf":
            pages = paginate(rtf_text(read_bytes(path, MAX_FILE), clock))
        elif ext == "pdf":
            pages = pdf_pages(path, clock)
        elif ext in BINARY:
            pages = paginate(rough_text(read_bytes(path, BINARY_READ), clock))
        else:
            with zipfile.ZipFile(path) as z:
                pages = READERS[ext](Archive(z, clock), clock)
    except (Skipped, Unreadable):
        raise
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, IndexError, UnicodeError,
            EOFError, OSError, RuntimeError, NotImplementedError) as e:
        raise Unreadable(type(e).__name__) from e
    return cap(pages)


# ---- shared helpers -------------------------------------------------------------------------------------

class Clock:
    def __init__(self, deadline):
        self.deadline = deadline

    def check(self):
        if time.monotonic() > self.deadline:
            raise Unreadable("took too long")


def read_bytes(path, limit):
    with open(path, "rb") as f:
        return f.read(limit)


def decode(data, truncated=False):
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf16", "replace")
    if truncated:                                   # do not judge the encoding by a character cut in half
        data = data[:data.rfind(b"\n") + 1] or data
    try:
        return data.decode("utf8")
    except UnicodeDecodeError:
        pass
    if data[1:200:2].count(0) > 40:                 # UTF-16 LE without a BOM
        return data.decode("utf-16-le", "replace")
    return data.decode("cp1252", "replace")


def read_plain(path):
    data = read_bytes(path, TEXT_READ + 1)
    return decode(data[:TEXT_READ], truncated=len(data) > TEXT_READ)


def tidy(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\u00a0]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def paginate(text, label=""):
    """Split flowing text into pages of about PAGE_CHARS, at line breaks where possible."""
    text = tidy(text)
    pages = []
    while text:
        if len(text) <= PAGE_CHARS:
            cut = len(text)
        else:
            cut = text.rfind("\n", PAGE_CHARS // 2, PAGE_CHARS)
            if cut < 0:
                cut = text.rfind(" ", PAGE_CHARS // 2, PAGE_CHARS)
            if cut < 0:
                cut = PAGE_CHARS
        pages.append((label, text[:cut].strip()))
        text = text[cut:].lstrip()
    return pages


def cap(pages):
    """Keep at most MAX_CHARS characters, dropping empty pages but keeping page labels honest."""
    out, left = [], MAX_CHARS
    for label, text in pages:
        text = tidy(text)
        if not text:
            continue
        if left <= 0:
            break
        out.append((label, text[:left]))
        left -= len(text)
    return out


# ---- zipped XML formats ---------------------------------------------------------------------------------

class Archive:
    """Members of a zip read within a shared budget; XML with a DOCTYPE or entity declaration is refused."""

    def __init__(self, z, clock):
        self.z, self.clock, self.budget = z, clock, ZIP_BUDGET
        self.names = set(z.namelist())

    def has(self, name):
        return name in self.names

    def read(self, name):
        self.clock.check()
        info = self.z.getinfo(name)
        self.budget -= info.file_size
        if self.budget < 0:
            raise Unreadable("archive too large")
        with self.z.open(info) as f:                 # file_size is only a claim: stop reading at the budget
            data = f.read(info.file_size + 1)
        if len(data) > info.file_size:
            raise Unreadable("archive member larger than declared")
        return data

    def xml(self, name):
        data = self.read(name)
        head = data[:4096]
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data or b"<!doctype" in head:
            raise Unreadable("XML with a DOCTYPE")
        return data

    def iterparse(self, name, tags):
        """Yield finished elements whose tag is in tags, clearing them afterwards. An element nested inside
        another wanted element is yielded first and then cleared, so the outer one does not repeat it."""
        for _, el in ET.iterparse(io.BytesIO(self.xml(name)), events=("end",)):
            if el.tag in tags:
                self.clock.check()
                yield el
                tail = el.tail
                el.clear()
                el.tail = tail

    def tree(self, name):
        return ET.fromstring(self.xml(name))

    def rels(self, name):
        """Relationship id -> member path, for the part `name`. External targets are dropped."""
        folder, base = posixpath.split(name)
        rels = posixpath.join(folder, "_rels", base + ".rels")
        out = {}
        if not self.has(rels):
            return out
        for r in self.tree(rels):
            if r.get("TargetMode") == "External":
                continue
            target = r.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
            out[r.get("Id")] = path
        return out


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def word_paragraph(p):
    parts = []
    for el in p.iter():
        if el.tag == W + "t":
            parts.append(el.text or "")
        elif el.tag == W + "tab":
            parts.append("\t")
        elif el.tag in (W + "br", W + "cr"):
            parts.append("\n")
    return "".join(parts)


def read_docx(a, clock):
    lines = []
    for name in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
        if a.has(name):
            lines.extend(word_paragraph(p) for p in a.iterparse(name, {W + "p"}))
    return paginate("\n".join(lines))


def cell_ref(ref):
    letters = re.match(r"[A-Z]*", ref or "")[0]
    col = 0
    for ch in letters:
        col = col * 26 + ord(ch) - 64
    return col


def read_xlsx(a, clock):
    strings = []
    if a.has("xl/sharedStrings.xml"):
        strings = ["".join(t.text or "" for t in si.iter(S + "t"))
                   for si in a.iterparse("xl/sharedStrings.xml", {S + "si"})]
    sheets = []
    if a.has("xl/workbook.xml"):
        rels = a.rels("xl/workbook.xml")
        for sh in a.tree("xl/workbook.xml").iter(S + "sheet"):
            target = rels.get(sh.get(R + "id"))
            if target and a.has(target):
                sheets.append((sh.get("name", ""), target))
    if not sheets:
        found = [n for n in a.names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
        sheets = [(n.split("/")[-1][:-4], n) for n in sorted(found, key=lambda n: int(re.findall(r"\d+", n)[-1]))]
    pages = []
    for title, name in sheets:
        rows = []
        for row in a.iterparse(name, {S + "row"}):
            cells = []
            for c in row.iter(S + "c"):
                kind, v = c.get("t"), c.findtext(S + "v")
                if kind == "s" and v is not None:
                    v = strings[int(v)] if v.isdigit() and int(v) < len(strings) else ""
                elif kind == "inlineStr":
                    v = "".join(t.text or "" for t in c.iter(S + "t"))
                elif kind == "b":
                    v = "TRUE" if v == "1" else "FALSE"
                if v:
                    cells.append(v)
            if cells:
                rows.append("\t".join(cells))
        pages.append(("Sheet: " + title, "\n".join(rows)))
    return pages


def slide_text(a, name):
    return "\n".join("".join(t.text or "" for t in p.iter(A + "t")) for p in a.iterparse(name, {A + "p"}))


def read_pptx(a, clock):
    slides = []
    if a.has("ppt/presentation.xml"):
        rels = a.rels("ppt/presentation.xml")
        for s in a.tree("ppt/presentation.xml").iter(P + "sldId"):
            target = rels.get(s.get(R + "id"))
            if target and a.has(target):
                slides.append(target)
    if not slides:
        found = [n for n in a.names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        slides = sorted(found, key=lambda n: int(re.findall(r"\d+", n)[-1]))
    pages = []
    for i, name in enumerate(slides, 1):
        text = slide_text(a, name)
        notes = [t for t in a.rels(name).values() if "notesSlide" in t and a.has(t)]
        if notes:
            text += "\n\nNotes: " + slide_text(a, notes[0])
        pages.append((f"Slide {i}", text))
    return pages


ODF_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
ODF_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
ODF_DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
ODF_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"


def odf_text(el):
    """Text of an ODF paragraph, keeping spaces (text:s), tabs and line breaks."""
    parts = [el.text or ""]
    for child in el:
        if child.tag == ODF_TEXT + "s":
            parts.append(" " * min(int(child.get(ODF_TEXT + "c", "1") or 1), 100))
        elif child.tag == ODF_TEXT + "tab":
            parts.append("\t")
        elif child.tag == ODF_TEXT + "line-break":
            parts.append("\n")
        else:
            parts.append(odf_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def odf_body(a):
    if not a.has("content.xml"):
        raise Unreadable("no content.xml")
    return "content.xml"


def read_odt(a, clock):
    lines = [odf_text(p) for p in a.iterparse(odf_body(a), {ODF_TEXT + "p", ODF_TEXT + "h"})]
    return paginate("\n".join(lines))


def read_ods(a, clock):
    pages = []
    for table in a.iterparse(odf_body(a), {ODF_TABLE + "table"}):
        rows = []
        for row in table.iter(ODF_TABLE + "table-row"):
            cells = []
            for cell in row:
                if cell.tag not in (ODF_TABLE + "table-cell", ODF_TABLE + "covered-table-cell"):
                    continue
                text = "\n".join(odf_text(p) for p in cell.iter(ODF_TEXT + "p")).strip()
                if text:
                    repeat = min(int(cell.get(ODF_TABLE + "number-columns-repeated", "1") or 1), 20)
                    cells.extend([text] * repeat)
            if cells:
                repeat = min(int(row.get(ODF_TABLE + "number-rows-repeated", "1") or 1), 20)
                rows.extend(["\t".join(cells)] * repeat)
            clock.check()
        pages.append(("Sheet: " + table.get(ODF_TABLE + "name", ""), "\n".join(rows)))
    return pages


def read_odp(a, clock):
    pages = []
    for i, page in enumerate(a.iterparse(odf_body(a), {ODF_DRAW + "page"}), 1):
        lines = [odf_text(p) for p in page.iter() if p.tag in (ODF_TEXT + "p", ODF_TEXT + "h")]
        pages.append((f"Slide {i}", "\n".join(lines)))
    return pages


class Markup(html.parser.HTMLParser):
    """Visible text of an XHTML chapter. html.parser never fetches anything and knows only the standard
    named entities, so a DOCTYPE here is harmless (e-books always have one)."""
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "blockquote", "pre", "td", "th"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.hidden += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def text(self):
        return re.sub(r"[ \t]+", " ", "".join(self.parts))


def read_epub(a, clock):
    container = a.tree("META-INF/container.xml")
    root = next((r.get("full-path") for r in container.iter() if r.tag.endswith("rootfile")), None)
    if not root or not a.has(root):
        raise Unreadable("no package file")
    opf = a.tree(root)
    folder = posixpath.dirname(root)
    manifest = {i.get("id"): i.get("href", "") for i in opf.iter() if i.tag.endswith("}item")}
    pages = []
    for ref in (i for i in opf.iter() if i.tag.endswith("}itemref")):
        href = manifest.get(ref.get("idref"), "").split("#")[0]
        name = posixpath.normpath(posixpath.join(folder, href)) if href else ""
        if not name or not a.has(name):
            continue
        reader = Markup()
        reader.feed(decode(a.read(name)))
        reader.close()
        pages.append(("", reader.text()))
    return pages


READERS = {"docx": read_docx, "xlsx": read_xlsx, "pptx": read_pptx,
           "odt": read_odt, "ods": read_ods, "odp": read_odp, "epub": read_epub}


# ---- RTF ------------------------------------------------------------------------------------------------

RTF_TOKEN = re.compile(rb"\\([a-zA-Z]{1,32})(-?\d{1,10})? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|[\r\n]+|([^\\{}\r\n]+)")
RTF_SKIP = {b"fonttbl", b"colortbl", b"stylesheet", b"info", b"pict", b"object", b"themedata", b"datastore",
            b"listtable", b"listoverridetable", b"rsidtbl", b"generator", b"xmlnstbl", b"mmathPr",
            b"latentstyles", b"fldinst", b"header", b"footer", b"headerl", b"headerr", b"headerf",
            b"footerl", b"footerr", b"footerf", b"filetbl", b"revtbl", b"userprops", b"bkmkstart", b"bkmkend"}
RTF_BREAK = {b"par": "\n", b"line": "\n", b"sect": "\n\n", b"page": "\n\n", b"row": "\n",
             b"tab": "\t", b"cell": "\t", b"emdash": "\u2014", b"endash": "\u2013", b"bullet": "\u2022",
             b"lquote": "\u2018", b"rquote": "\u2019", b"ldblquote": "\u201c", b"rdblquote": "\u201d"}


def rtf_text(data, clock):
    if not data.lstrip().startswith(b"{\\rtf"):
        raise Unreadable("not RTF")
    codepage = "cp1252"
    m = re.search(rb"\\ansicpg(\d+)", data[:2000])
    if m:
        try:
            "".encode("cp" + m[1].decode())
            codepage = "cp" + m[1].decode()
        except LookupError:
            pass
    out = []
    skip_group = 0           # depth at which an ignored destination started (0 = none)
    depth = 0
    uc_stack, uc = [], 1     # characters to drop after \uN
    pending = 0              # fallback characters still to drop
    star = False
    pos, end = 0, len(data)
    steps = 0
    while pos < end:
        m = RTF_TOKEN.match(data, pos)
        if not m:
            pos += 1
            continue
        pos = m.end()
        steps += 1
        if steps % 20000 == 0:
            clock.check()
        word, number, hexa, symbol, brace, text = m.groups()
        if brace == b"{":
            depth += 1
            uc_stack.append(uc)
            star = False
            continue
        if brace == b"}":
            if skip_group and depth <= skip_group:
                skip_group = 0
            depth -= 1
            uc = uc_stack.pop() if uc_stack else 1
            pending = 0
            continue
        if skip_group:
            if word == b"bin" and number:
                pos += max(0, int(number))
            continue
        if symbol == b"*":
            star = True
            continue
        if word is not None:
            if star or word in RTF_SKIP:
                skip_group = depth
                star = False
                continue
            if word == b"bin" and number:
                pos += max(0, int(number))
            elif word == b"uc" and number:
                uc = max(0, int(number))
            elif word == b"u" and number:
                n = int(number)
                out.append(chr(n + 65536 if n < 0 else n) if -65536 < n < 0x110000 else "")
                pending = uc
            elif word in RTF_BREAK:
                out.append(RTF_BREAK[word])
            continue
        if hexa is not None:
            if pending:
                pending -= 1
            else:
                out.append(bytes([int(hexa, 16)]).decode(codepage, "replace"))
            continue
        if symbol is not None:
            if pending:
                pending -= 1
            elif symbol in b"\\{}":
                out.append(symbol.decode())
            elif symbol == b"~":
                out.append("\u00a0")
            elif symbol == b"_":
                out.append("-")
            continue
        if text:
            if pending:
                drop = min(pending, len(text))
                text, pending = text[drop:], pending - drop
            out.append(text.decode(codepage, "replace"))
    return "".join(out)


# ---- PDF ------------------------------------------------------------------------------------------------

def pdf_pages(path, clock):
    """Loaded from memory, so the file is never held open: a held file would stop the user renaming it."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice     # loaded only when a PDF is read
    from PySide6.QtPdf import QPdfDocument
    import shiboken6
    buffer = QBuffer()
    buffer.setData(QByteArray(read_bytes(path, MAX_FILE)))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    doc = QPdfDocument(None)
    try:
        doc.load(buffer)
        error = doc.error()
        if error != QPdfDocument.Error.None_ or doc.status() != QPdfDocument.Status.Ready:
            raise Unreadable("encrypted" if error == QPdfDocument.Error.IncorrectPassword else "damaged PDF")
        pages = []
        for i in range(min(doc.pageCount(), MAX_PDF_PAGES)):
            clock.check()
            pages.append((f"p. {i + 1}", doc.getAllText(i).text()))
        return pages
    finally:
        doc.close()
        shiboken6.delete(doc)
        buffer.close()


# ---- old binary Office formats --------------------------------------------------------------------------

UTF16_RUN = re.compile(rb"(?:[\x20-\x7e\xa0-\xff\t\r\n]\x00){4,}")      # Latin-1 text stored as UTF-16
BYTE_RUN = re.compile(rb"[\x20-\x7e\x80-\xff\t]{4,}")


def plausible(text):
    letters = sum(ch.isalpha() for ch in text)
    return letters >= 3 and letters + text.count(" ") >= len(text) * 0.7


def rough_text(data, clock):
    """Best-effort text from a doc, xls or ppt: runs of readable UTF-16 and 8-bit text, in file order."""
    found, seen = [], set()
    for pattern, codec in ((UTF16_RUN, "utf-16-le"), (BYTE_RUN, "cp1252")):
        for i, m in enumerate(pattern.finditer(data)):
            if i % 5000 == 0:
                clock.check()
            text = m[0].decode(codec, "replace").strip()
            if len(text) >= 4 and plausible(text) and text not in seen:
                seen.add(text)
                found.append((m.start(), text))
    found.sort()
    return "\n".join(t for _, t in found)


# ---- previews -------------------------------------------------------------------------------------------
#
# preview(path) returns what the document viewer draws, as plain data (dicts, lists and strings), with the same
# limits and refusals as extract(). Its "kind" says how:
#   flow:   blocks [{"t": "h", "level": 1-6, "text"}, {"t": "p", "text"}, {"t": "table", "rows": [[text]]}]
#   sheets: sheets [{"name", "rows": [[text]], "widths": [chars per column], "more": bool}]
#   slides: slides [{"title", "body": [line], "notes"}]
#   text:   text
#   error:  nothing to show
# and "note", a line shown above it ("" when there is nothing to say).

PREVIEW_TYPES = INDEXED | {"json", "log"}
SHEET_ROWS = 200
SHEET_COLS = 50
MAX_BLOCKS = 3000
MAX_SLIDES = 500
TABLE_ROWS = 200


def preview(path, ext=None, deadline=None):
    path = Path(path)
    ext = (ext or path.suffix[1:]).lower()
    if ext not in PREVIEW_TYPES:
        return {"kind": "error", "note": "No preview for this type of file."}
    try:
        size = path.stat().st_size
        if size > MAX_FILE:
            return {"kind": "error", "note": "Too big to preview."}
        if size == 0:
            return {"kind": "error", "note": "This file is empty."}
        clock = Clock(deadline or time.monotonic() + TIME_LIMIT)
        if ext == "csv":
            out = csv_preview(read_plain(path), clock)
        elif ext in PLAIN or ext in ("json", "log"):
            out = {"kind": "text", "text": tidy(read_plain(path))}
        elif ext == "rtf":
            out = flow_from_text(rtf_text(read_bytes(path, MAX_FILE), clock))
        elif ext in BINARY:
            out = {"kind": "text", "text": tidy(rough_text(read_bytes(path, BINARY_READ), clock))[:MAX_CHARS],
                   "note": "Old Office format: Luma shows only the text it can find, without layout."}
        elif ext == "pdf":
            return {"kind": "error", "note": "PDFs open in the reader."}
        else:
            with zipfile.ZipFile(path) as z:
                out = PREVIEWS[ext](Archive(z, clock), clock)
    except Skipped as e:
        return {"kind": "error", "note": f"No preview: {e}."}
    except Unreadable as e:
        return {"kind": "error", "note": f"This file could not be read ({e})."}
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, IndexError, UnicodeError,
            EOFError, OSError, RuntimeError, NotImplementedError):
        return {"kind": "error", "note": "This file could not be read: it may be damaged."}
    out.setdefault("note", "")
    if not has_content(out):
        return {"kind": "error", "note": out["note"] or "No readable text in this file."}
    return out


def has_content(out):
    kind = out["kind"]
    if kind == "flow":
        return bool(out["blocks"])
    if kind == "sheets":
        return any(s["rows"] for s in out["sheets"])
    if kind == "slides":
        return bool(out["slides"])
    return bool(out.get("text"))


class Flow:
    """Collects blocks for a flow preview, within MAX_BLOCKS and MAX_CHARS."""

    def __init__(self, clock):
        self.blocks, self.chars, self.clock, self.more = [], 0, clock, False

    @property
    def full(self):
        return len(self.blocks) >= MAX_BLOCKS or self.chars >= MAX_CHARS

    def add(self, block, chars):
        if self.full:
            self.more = True
            return
        if len(self.blocks) % 200 == 0:
            self.clock.check()
        self.blocks.append(block)
        self.chars += chars

    def heading(self, text, level):
        text = " ".join(text.split())
        if text:
            self.add({"t": "h", "level": max(1, min(6, level)), "text": text}, len(text))

    def paragraph(self, text):
        text = tidy(text)
        if text:
            self.add({"t": "p", "text": text}, len(text))

    def table(self, rows):
        rows = [[" ".join(c.split()) for c in r] for r in rows[:TABLE_ROWS] if any(c.strip() for c in r)]
        if rows:
            width = max(len(r) for r in rows)
            rows = [r + [""] * (width - len(r)) for r in rows]
            self.add({"t": "table", "rows": rows}, sum(len(c) for r in rows for c in r))

    def result(self):
        note = "Preview shows the beginning of this document." if self.more else ""
        return {"kind": "flow", "blocks": self.blocks, "note": note}


def flow_from_text(text, clock=None):
    flow = Flow(clock or Clock(time.monotonic() + TIME_LIMIT))
    for para in re.split(r"\n\s*\n|\n", tidy(text)):
        flow.paragraph(para)
    return flow.result()


# Word

def word_styles(a):
    """Style id -> heading level, from styles.xml names ("heading 2", "Title"), which do not depend on the
    language the document was written in, unlike the style ids."""
    levels = {}
    if not a.has("word/styles.xml"):
        return levels
    for st in a.tree("word/styles.xml").iter(W + "style"):
        name = (st.find(W + "name").get(W + "val", "") if st.find(W + "name") is not None else "").lower()
        m = re.fullmatch(r"heading (\d)", name)
        if m:
            levels[st.get(W + "styleId")] = int(m[1])
        elif name == "title":
            levels[st.get(W + "styleId")] = 1
        elif name == "subtitle":
            levels[st.get(W + "styleId")] = 2
    return levels


def word_level(p, styles):
    ppr = p.find(W + "pPr")
    if ppr is None:
        return 0
    style = ppr.find(W + "pStyle")
    if style is not None:
        sid = style.get(W + "val") or ""
        if sid in styles:
            return styles[sid]
        m = re.fullmatch(r"(?i)heading(\d)|(title)", sid)   # files without styles.xml use the English ids
        if m:
            return int(m[1]) if m[1] else 1
    outline = ppr.find(W + "outlineLvl")
    if outline is not None and (outline.get(W + "val") or "").isdigit() and int(outline.get(W + "val")) < 6:
        return int(outline.get(W + "val")) + 1
    return 0


def word_cell(tc):
    return "\n".join(word_paragraph(p) for p in tc.iter(W + "p"))


def preview_docx(a, clock):
    styles = word_styles(a)
    body = a.tree("word/document.xml").find(W + "body")
    flow = Flow(clock)
    for el in (body if body is not None else []):
        if flow.full:
            flow.more = True
            break
        if el.tag == W + "p":
            level = word_level(el, styles)
            if level:
                flow.heading(word_paragraph(el), level)
            else:
                flow.paragraph(word_paragraph(el))
        elif el.tag == W + "tbl":
            flow.table([[word_cell(tc) for tc in tr.iter(W + "tc")] for tr in el.iter(W + "tr")])
        elif el.tag == W + "sdt":                      # content controls wrap ordinary paragraphs
            for p in el.iter(W + "p"):
                flow.paragraph(word_paragraph(p))
    return flow.result()


# OpenDocument text

def odf_walk(el, flow):
    for child in el:
        if flow.full:
            flow.more = True
            return
        tag = child.tag
        if tag == ODF_TEXT + "h":
            level = child.get(ODF_TEXT + "outline-level", "1")
            flow.heading(odf_text(child), int(level) if level.isdigit() else 1)
        elif tag == ODF_TEXT + "p":
            flow.paragraph(odf_text(child))
        elif tag == ODF_TABLE + "table":
            rows = []
            for row in child.iter(ODF_TABLE + "table-row"):
                rows.append(["\n".join(odf_text(p) for p in cell.iter(ODF_TEXT + "p"))
                             for cell in row if cell.tag == ODF_TABLE + "table-cell"])
            flow.table(rows)
        elif tag == ODF_TEXT + "list":
            for item in child.iter(ODF_TEXT + "list-item"):
                text = "\n".join(odf_text(p) for p in item if p.tag in (ODF_TEXT + "p", ODF_TEXT + "h"))
                flow.paragraph("\u2022 " + text if text.strip() else "")
        elif tag in (ODF_TEXT + "section", ODF_OFFICE + "text", ODF_OFFICE + "body"):
            odf_walk(child, flow)


def preview_odt(a, clock):
    flow = Flow(clock)
    odf_walk(a.tree(odf_body(a)), flow)
    return flow.result()


# E-books

class BlockMarkup(Markup):
    """Headings and paragraphs of an XHTML chapter."""
    HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}

    def __init__(self, flow):
        super().__init__()
        self.flow, self.level = flow, 0

    def flush(self):
        text = re.sub(r"[ \t]+", " ", "".join(self.parts))
        self.parts = []
        if self.level:
            self.flow.heading(text, self.level)
        else:
            for para in text.split("\n"):
                self.flow.paragraph(para)

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK and not self.hidden:
            self.flush()
            self.level = self.HEADINGS.get(tag, 0)
        if tag in ("script", "style", "head"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in self.BLOCK and not self.hidden:
            self.flush()
            self.level = 0

    def close(self):
        super().close()
        self.flush()


def preview_epub(a, clock):
    flow = Flow(clock)
    container = a.tree("META-INF/container.xml")
    root = next((r.get("full-path") for r in container.iter() if r.tag.endswith("rootfile")), None)
    if not root or not a.has(root):
        raise Unreadable("no package file")
    opf = a.tree(root)
    folder = posixpath.dirname(root)
    manifest = {i.get("id"): i.get("href", "") for i in opf.iter() if i.tag.endswith("}item")}
    for ref in (i for i in opf.iter() if i.tag.endswith("}itemref")):
        if flow.full:
            flow.more = True
            break
        href = manifest.get(ref.get("idref"), "").split("#")[0]
        name = posixpath.normpath(posixpath.join(folder, href)) if href else ""
        if name and a.has(name):
            reader = BlockMarkup(flow)
            reader.feed(decode(a.read(name)))
            reader.close()
    return flow.result()


# Spreadsheets

def column_name(n):
    """1 -> A, 27 -> AA."""
    name = ""
    while n:
        n, r = divmod(n - 1, 26)
        name = chr(65 + r) + name
    return name


def sheet(name, cells, more=False):
    """cells: {(row, col): text}, 0-based, already limited to SHEET_ROWS x SHEET_COLS."""
    if not cells:
        return {"name": name, "rows": [], "widths": [], "more": more}
    height = max(r for r, _ in cells) + 1
    width = max(c for _, c in cells) + 1
    rows = [[""] * width for _ in range(height)]
    for (r, c), text in cells.items():
        rows[r][c] = text
    widths = [min(40, max(4, max(len(rows[r][c]) for r in range(height)))) for c in range(width)]
    return {"name": name, "rows": rows, "widths": widths, "more": more}


def number_text(v):
    try:
        f = float(v)
    except ValueError:
        return v
    if f.is_integer() and abs(f) < 1e15:
        return str(int(f))
    return format(f, ".10g")


DATE_FORMATS = set(range(14, 23)) | {45, 46, 47}


def xlsx_date_styles(a):
    """Indexes of cell styles that show a date or time, so their serial numbers can be shown as dates."""
    if not a.has("xl/styles.xml"):
        return {}
    root = a.tree("xl/styles.xml")
    custom = {}
    for f in root.iter(S + "numFmt"):
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", f.get("formatCode", "")).lower()
        if re.search(r"[dy]", code) or re.search(r"h|s", code):
            custom[f.get("numFmtId")] = ("y" in code or "d" in code, "h" in code or "s" in code)
    xfs = root.find(S + "cellXfs")
    styles = {}
    for i, xf in enumerate(xfs if xfs is not None else []):
        fmt = xf.get("numFmtId", "0")
        if fmt.isdigit() and int(fmt) in DATE_FORMATS:
            styles[i] = (int(fmt) not in (18, 19, 20, 21, 45, 46, 47), int(fmt) >= 18)
        elif fmt in custom:
            styles[i] = custom[fmt]
    return styles


def serial_date(v, kind):
    import datetime
    try:
        f = float(v)
        when = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=f)
    except (ValueError, OverflowError):
        return v
    has_date, has_time = kind
    if has_date and (not has_time or f.is_integer()):
        return when.strftime("%Y-%m-%d")
    if has_date:
        return when.strftime("%Y-%m-%d %H:%M")
    return when.strftime("%H:%M:%S" if when.second else "%H:%M")


def preview_xlsx(a, clock):
    strings = []
    if a.has("xl/sharedStrings.xml"):
        strings = ["".join(t.text or "" for t in si.iter(S + "t"))
                   for si in a.iterparse("xl/sharedStrings.xml", {S + "si"})]
    dates = xlsx_date_styles(a)
    sheets = []
    if a.has("xl/workbook.xml"):
        rels = a.rels("xl/workbook.xml")
        for sh in a.tree("xl/workbook.xml").iter(S + "sheet"):
            target = rels.get(sh.get(R + "id"))
            if target and a.has(target):
                sheets.append((sh.get("name", ""), target))
    if not sheets:
        found = [n for n in a.names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
        sheets = [(n.split("/")[-1][:-4], n) for n in sorted(found, key=lambda n: int(re.findall(r"\d+", n)[-1]))]
    out = []
    for title, name in sheets:
        cells, more, next_row = {}, False, 0
        for row in a.iterparse(name, {S + "row"}):
            r = int(row.get("r")) - 1 if (row.get("r") or "").isdigit() else next_row
            next_row = r + 1
            if r >= SHEET_ROWS:
                more = True
                break
            next_col = 0
            for c in row.iter(S + "c"):
                col = cell_ref(c.get("r")) - 1 if c.get("r") else next_col
                if col < 0:
                    col = next_col
                next_col = col + 1
                if col >= SHEET_COLS:
                    more = True
                    continue
                kind, v = c.get("t"), c.findtext(S + "v")
                if kind == "s" and v is not None:
                    v = strings[int(v)] if v.isdigit() and int(v) < len(strings) else ""
                elif kind == "inlineStr":
                    v = "".join(t.text or "" for t in c.iter(S + "t"))
                elif kind == "b":
                    v = "TRUE" if v == "1" else "FALSE"
                elif v is not None and kind in (None, "n"):
                    style = c.get("s")
                    v = serial_date(v, dates[int(style)]) if style and style.isdigit() and int(style) in dates \
                        else number_text(v)
                if v:
                    cells[(r, col)] = v
        out.append(sheet(title, cells, more))
    return {"kind": "sheets", "sheets": out}


def preview_ods(a, clock):
    out = []
    for table in a.iterparse(odf_body(a), {ODF_TABLE + "table"}):
        cells, more, r = {}, False, 0
        for row in table.iter(ODF_TABLE + "table-row"):
            if r >= SHEET_ROWS:
                more = True
                break
            values, col = {}, 0
            for cell in row:
                if cell.tag not in (ODF_TABLE + "table-cell", ODF_TABLE + "covered-table-cell"):
                    continue
                repeat = int(cell.get(ODF_TABLE + "number-columns-repeated", "1") or 1)
                text = "\n".join(odf_text(p) for p in cell.iter(ODF_TEXT + "p")).strip()
                if text:
                    for k in range(min(repeat, SHEET_COLS - col)):
                        values[col + k] = text
                col += repeat
                if col >= SHEET_COLS:
                    more = more or bool(text)
                    break
            repeat = int(row.get(ODF_TABLE + "number-rows-repeated", "1") or 1)
            if values:
                for k in range(min(repeat, SHEET_ROWS - r)):
                    cells.update({(r + k, c): t for c, t in values.items()})
            r += repeat
            clock.check()
        out.append(sheet(table.get(ODF_TABLE + "name", ""), cells, more))
    return {"kind": "sheets", "sheets": out}


def csv_preview(text, clock):
    import csv
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    cells, more = {}, False
    for r, row in enumerate(csv.reader(io.StringIO(text), dialect)):
        if r >= SHEET_ROWS:
            more = True
            break
        if len(row) > SHEET_COLS:
            more = True
        for c, value in enumerate(row[:SHEET_COLS]):
            if value.strip():
                cells[(r, c)] = value.strip()
    return {"kind": "sheets", "sheets": [sheet("", cells, more)]}


# Presentations

def shape_kind(sp):
    ph = sp.find(f".//{P}nvPr/{P}ph")
    return ph.get("type", "body") if ph is not None else ""


def shape_lines(sp):
    return ["".join(t.text or "" for t in p.iter(A + "t")) for p in sp.iter(A + "p")]


def preview_pptx(a, clock):
    names = []
    if a.has("ppt/presentation.xml"):
        rels = a.rels("ppt/presentation.xml")
        for s in a.tree("ppt/presentation.xml").iter(P + "sldId"):
            target = rels.get(s.get(R + "id"))
            if target and a.has(target):
                names.append(target)
    if not names:
        found = [n for n in a.names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        names = sorted(found, key=lambda n: int(re.findall(r"\d+", n)[-1]))
    slides, more = [], len(names) > MAX_SLIDES
    for name in names[:MAX_SLIDES]:
        clock.check()
        title, body = "", []
        for sp in a.tree(name).iter(P + "sp"):
            lines = [line for line in shape_lines(sp) if line.strip()]
            if shape_kind(sp) in ("title", "ctrTitle") and not title:
                title = " ".join(lines)
            elif shape_kind(sp) not in ("sldNum", "dt", "ftr"):
                body.extend(lines)
        notes = ""
        for target in a.rels(name).values():
            if "notesSlide" in target and a.has(target):
                notes = "\n".join(line for sp in a.tree(target).iter(P + "sp") if shape_kind(sp) == "body"
                                  for line in shape_lines(sp) if line.strip())
                break
        slides.append({"title": title, "body": body, "notes": notes})
    return {"kind": "slides", "slides": slides,
            "note": f"Preview shows the first {MAX_SLIDES} slides." if more else ""}


PRESENTATION = "{urn:oasis:names:tc:opendocument:xmlns:presentation:1.0}"


def preview_odp(a, clock):
    slides = []
    for page in a.iterparse(odf_body(a), {ODF_DRAW + "page"}):
        if len(slides) >= MAX_SLIDES:
            break
        title, body, notes = "", [], ""
        for frame in page:
            if frame.tag == PRESENTATION + "notes":
                notes = "\n".join(t for t in (odf_text(p) for p in frame.iter(ODF_TEXT + "p")) if t.strip())
                continue
            lines = [odf_text(p) for p in frame.iter() if p.tag in (ODF_TEXT + "p", ODF_TEXT + "h")]
            lines = [line for line in lines if line.strip()]
            if frame.get(PRESENTATION + "class") == "title" and not title:
                title = " ".join(lines)
            else:
                body.extend(lines)
        slides.append({"title": title, "body": body, "notes": notes})
    return {"kind": "slides", "slides": slides}


PREVIEWS = {"docx": preview_docx, "xlsx": preview_xlsx, "pptx": preview_pptx,
            "odt": preview_odt, "ods": preview_ods, "odp": preview_odp, "epub": preview_epub}
