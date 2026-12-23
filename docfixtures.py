"""Synthetic documents for tests and benchmarks: one small file of every searchable type, plus broken and
hostile ones. Everything is generated here, so no real document is ever needed or committed."""
import secrets
import zipfile
from pathlib import Path

WORD = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
SHEET = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
REL = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
PKG = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
DRAW = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
PRES = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
ODF = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
       'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
       'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"')


def zipped(path, members):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in members.items():
            z.writestr(name, text.encode("utf8") if isinstance(text, str) else text)


def rels(*items):
    body = "".join(f'<Relationship Id="{i}" Type="http://x/{kind}" Target="{t}"/>' for i, kind, t in items)
    return f'<?xml version="1.0"?><Relationships {PKG}>{body}</Relationships>'


def docx(path, paragraphs=("Quarterly report", "The café budget grew by twelve percent."), table=("Alpha", "Beta")):
    body = '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>' + paragraphs[0] + '</w:t></w:r></w:p>'
    body += "".join(f'<w:p><w:r><w:t xml:space="preserve">{p}</w:t></w:r></w:p>' for p in paragraphs[1:])
    # A heading whose style id is in another language: styles.xml names it "heading 2".
    body += '<w:p><w:pPr><w:pStyle w:val="Berschrift2"/></w:pPr><w:r><w:t>Outlook nightjar</w:t></w:r></w:p>'
    body += "<w:tbl><w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in table) + "</w:tr></w:tbl>"
    zipped(path, {"[Content_Types].xml": "<Types/>",
                  "word/document.xml": f'<?xml version="1.0"?><w:document {WORD}><w:body>{body}</w:body></w:document>',
                  "word/styles.xml": f'<w:styles {WORD}><w:style w:styleId="Berschrift2"><w:name w:val="heading 2"/></w:style></w:styles>',
                  "word/footnotes.xml": f'<w:footnotes {WORD}><w:footnote><w:p><w:r><w:t>Footnote marmalade</w:t></w:r></w:p></w:footnote></w:footnotes>'})


def xlsx(path):
    strings = ["Region", "Revenue", "Northwind", "Southgate"]
    sst = "".join(f"<si><t>{s}</t></si>" for s in strings)
    def row(n, *cells):
        out = ""
        for col, (kind, v) in zip("ABC", cells):
            if kind == "s":
                out += f'<c r="{col}{n}" t="s"><v>{v}</v></c>'
            elif kind == "i":
                out += f'<c r="{col}{n}" t="inlineStr"><is><t>{v}</t></is></c>'
            else:
                out += f'<c r="{col}{n}"><f>SUM(1,2)</f><v>{v}</v></c>'
        return f'<row r="{n}">{out}</row>'
    budget = f'<worksheet {SHEET}><sheetData>{row(1, ("s", 0), ("s", 1))}{row(2, ("s", 2), ("n", 4200))}</sheetData></worksheet>'
    # A date in C4, after an empty row and two empty columns; style 1 is date format 14.
    budget = budget.replace("</sheetData>", '<row r="4"><c r="C4" s="1"><v>46023</v></c></row></sheetData>')
    notes = f'<worksheet {SHEET}><sheetData>{row(1, ("i", "Inline zucchini"), ("s", 3))}</sheetData></worksheet>'
    zipped(path, {"[Content_Types].xml": "<Types/>",
                  "xl/workbook.xml": f'<workbook {SHEET} {REL}><sheets><sheet name="Budget" sheetId="1" r:id="rId1"/>'
                                     f'<sheet name="Notes" sheetId="2" r:id="rId2"/></sheets></workbook>',
                  "xl/_rels/workbook.xml.rels": rels(("rId1", "worksheet", "worksheets/sheet2.xml"),
                                                     ("rId2", "worksheet", "worksheets/sheet1.xml")),
                  "xl/worksheets/sheet2.xml": budget, "xl/worksheets/sheet1.xml": notes,
                  "xl/styles.xml": f'<styleSheet {SHEET}><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>',
                  "xl/sharedStrings.xml": f"<sst {SHEET}>{sst}</sst>"})


def pptx(path, titles=("Welcome aboard", "Roadmap pelican", "Questions")):
    def slide(text, kind="title"):
        ph = f'<p:nvSpPr><p:nvPr><p:ph type="{kind}"/></p:nvPr></p:nvSpPr>'
        return f'<p:sld {PRES} {DRAW}><p:cSld><p:spTree><p:sp>{ph}<p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    # Slide files are numbered against display order, to prove presentation.xml decides the order.
    members = {"[Content_Types].xml": "<Types/>",
               "ppt/presentation.xml": f'<p:presentation {PRES} {REL}><p:sldIdLst>'
                                       + "".join(f'<p:sldId id="{256 + i}" r:id="rId{i}"/>' for i in range(1, 4))
                                       + "</p:sldIdLst></p:presentation>",
               "ppt/_rels/presentation.xml.rels": rels(*((f"rId{i}", "slide", f"slides/slide{4 - i}.xml") for i in range(1, 4)))}
    for i, title in enumerate(titles, 1):
        members[f"ppt/slides/slide{4 - i}.xml"] = slide(title)
    members["ppt/slides/_rels/slide2.xml.rels"] = rels(("rId9", "notesSlide", "../notesSlides/notesSlide1.xml"))
    members["ppt/notesSlides/notesSlide1.xml"] = slide("Speaker reminder tangerine", "body")
    zipped(path, members)


def odf(path, mime, body):
    zipped(path, {"mimetype": mime,
                  "content.xml": f'<?xml version="1.0"?><office:document-content {ODF}><office:body>{body}</office:body></office:document-content>'})


def odt(path):
    odf(path, "application/vnd.oasis.opendocument.text",
        '<office:text><text:h>Garden plan</text:h><text:p>Plant<text:s/>basil<text:tab/>and'
        '<text:line-break/>thyme near the shed.</text:p></office:text>')


def ods(path):
    odf(path, "application/vnd.oasis.opendocument.spreadsheet",
        '<office:spreadsheet><table:table table:name="Stock"><table:table-row>'
        '<table:table-cell><text:p>Walnut</text:p></table:table-cell>'
        '<table:table-cell table:number-columns-repeated="16000"/>'
        '<table:table-cell><text:p>17</text:p></table:table-cell></table:table-row>'
        '<table:table-row table:number-rows-repeated="1048000"><table:table-cell/></table:table-row>'
        '</table:table></office:spreadsheet>')


def odp(path):
    odf(path, "application/vnd.oasis.opendocument.presentation",
        '<office:presentation><draw:page draw:name="a"><draw:frame><draw:text-box><text:p>Opening lighthouse</text:p>'
        '</draw:text-box></draw:frame></draw:page><draw:page draw:name="b"><draw:frame><draw:text-box>'
        '<text:p>Closing harbor</text:p></draw:text-box></draw:frame>'
        '<presentation:notes><draw:frame><draw:text-box><text:p>Remember the ferry</text:p></draw:text-box></draw:frame>'
        '</presentation:notes></draw:page></office:presentation>')


def rtf(path):
    data = (rb"{\rtf1\ansi\ansicpg1252\deff0{\fonttbl{\f0 Arial;}}{\colortbl;\red255\green0\blue0;}"
            rb"{\*\generator Hidden writer;}{\info{\title Secret title}}"
            rb"\pard Caf\'e9 menu\par \uc1\u8364? prices in euro\par Na\u239?ve owl \{braces\}\par"
            rb"{\field{\*\fldinst HYPERLINK \"http://example.invalid\"}{\fldrslt visible link}}\par"
            rb"{\pict\pngblip 89504e470d0a1a0a}}")
    Path(path).write_bytes(data)


def epub(path):
    xhtml = ('<?xml version="1.0"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml"><head><title>T</title>'
             '<style>p{color:red}</style></head><body><h1>{h}</h1><p>{p}</p><script>hidden()</script></body></html>')
    zipped(path, {"mimetype": "application/epub+zip",
                  "META-INF/container.xml": '<container><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>',
                  "OEBPS/book.opf": '<package xmlns="http://www.idpf.org/2007/opf"><manifest>'
                                    '<item id="c2" href="two.xhtml"/><item id="c1" href="one.xhtml"/></manifest>'
                                    '<spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>',
                  "OEBPS/one.xhtml": xhtml.replace("{h}", "Chapter one").replace("{p}", "The fox &amp; the hedgehog."),
                  "OEBPS/two.xhtml": xhtml.replace("{h}", "Chapter two").replace("{p}", "A quiet albatross.")})


def pdf(path, pages=("First page aardvark", "Second page café", "Third page zebra"), outline=True):
    """Text in the standard Helvetica font, so no installed font is needed. With outline, the PDF has a
    bookmark per page ("Part 1" ...), for viewer tests."""
    n = len(pages)
    page_ids = [4 + 2 * i for i in range(n)]
    objects = ["<< /Type /Catalog /Pages 2 0 R" + (" /Outlines %d 0 R" % (4 + 2 * n) if outline else "") + " >>",
               "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{i} 0 R" for i in page_ids), n),
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for i, text in enumerate(pages):
        line = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 18 Tf 72 700 Td ({line}) Tj ET"
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
                       f"/Contents {page_ids[i] + 1} 0 R >>")
        objects.append(f"<< /Length {len(stream.encode('cp1252'))} >>\nstream\n{stream}\nendstream")
    if outline:
        first = 5 + 2 * n
        objects.append(f"<< /Type /Outlines /First {first} 0 R /Last {first + n - 1} 0 R /Count {n} >>")
        for i in range(n):
            links = (f" /Prev {first + i - 1} 0 R" if i else "") + (f" /Next {first + i + 1} 0 R" if i < n - 1 else "")
            objects.append(f"<< /Title (Part {i + 1}) /Parent {4 + 2 * n} 0 R /Dest [{page_ids[i]} 0 R /Fit]{links} >>")
    raw_pdf(path, objects)


def raw_pdf(path, objects, trailer=""):
    """A hand-written PDF with a correct cross-reference table."""
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode("cp1252")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R {trailer} >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))


def locked_pdf(path):
    """Encrypted with an unknown user password: the reader must report it as unreadable, not hang or crash."""
    hexa = lambda: secrets.token_hex(32)
    raw_pdf(path, ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                   "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
                   f"<< /Filter /Standard /V 1 /R 2 /O <{hexa()}> /U <{hexa()}> /P -4 >>"],
            f"/Encrypt 4 0 R /ID [<{secrets.token_hex(16)}> <{secrets.token_hex(16)}>]")


def old_doc(path):
    """Imitates an old binary .doc: UTF-16 text between binary noise."""
    noise = bytes(range(256)) * 4
    Path(path).write_bytes(noise + "Legacy minutes about the orchard".encode("utf-16-le") + noise
                           + b"\x00\x00Eight bit budget memo\x00\x00" + noise)


def zip_bomb(path):
    zipped(path, {"word/document.xml": f'<w:document {WORD}><w:body>' + " " * 30_000_000 + "</w:body></w:document>"})


def doctype_xlsx(path):
    zipped(path, {"xl/workbook.xml": '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><workbook/>',
                  "xl/worksheets/sheet1.xml": "<worksheet/>"})


def make_all(folder):
    """Write every fixture into folder; returns {name: path}."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    files = {}
    def put(name, writer):
        files[name] = folder / name
        writer(files[name])
    put("notes.txt", lambda p: p.write_text("Plain note about a café and a résumé\n", encoding="utf8"))
    put("wide.txt", lambda p: p.write_bytes(b"\xff\xfe" + "Wide text periwinkle".encode("utf-16-le")))
    put("legacy.txt", lambda p: p.write_bytes("Old crème brûlée recipe".encode("cp1252")))
    put("readme.md", lambda p: p.write_text("# Heading\n\nMarkdown mongoose\n", encoding="utf8"))
    put("table.csv", lambda p: p.write_text("name,amount\nkumquat,3\n", encoding="utf8"))
    put("long.txt", lambda p: p.write_text(("filler words here\n" * 1200) + "needle at the end\n", encoding="utf8"))
    put("report.docx", docx)
    put("budget.xlsx", xlsx)
    put("deck.pptx", pptx)
    put("garden.odt", odt)
    put("stock.ods", ods)
    put("talk.odp", odp)
    put("menu.rtf", rtf)
    put("book.epub", epub)
    put("three.pdf", pdf)
    put("locked.pdf", locked_pdf)
    put("minutes.doc", old_doc)
    put("random.docx", lambda p: p.write_bytes(secrets.token_bytes(4096)))
    put("bomb.docx", zip_bomb)
    put("entity.xlsx", doctype_xlsx)
    put("empty.txt", lambda p: p.write_bytes(b""))
    put("huge.txt", lambda p: open(p, "wb").truncate(60_000_000))      # sparse: instant, uses no disk
    put("script.js", lambda p: p.write_text("alert('never indexed')", encoding="utf8"))
    return files
