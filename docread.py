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
