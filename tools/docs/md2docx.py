"""Minimal Markdown -> DOCX using the styles/numbering of an existing .docx template.

Usage: python3 -I tools/docs/md2docx.py <template.docx> docs/ROADMAP.md <output.docx>
Obsługuje: nagłówki #-####, akapity, listy (-, 1., - [ ]), bloki ```, cytaty >, tabele |, **bold**, `code`.
Szablon musi mieć style Heading1-4, Code, CodeChar, Quote, ListParagraph, TableGrid
oraz numbering z numId=1 (punktory) i abstractNumId=1 (numeracja).
"""

import re
import sys
import zipfile
from xml.sax.saxutils import escape

tpl, src, out = sys.argv[1:4]
lines = open(src, encoding="utf8").read().splitlines()

W_NS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)
body = []
new_nums = []  # numIds for restarted decimal lists
NEXT_NUM = [1000]


def runs(text):
    """Inline **bold** and `code`."""
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    xml = []
    for p in parts:
        if not p:
            continue
        rpr = ""
        if p.startswith("**") and p.endswith("**"):
            p, rpr = p[2:-2], "<w:rPr><w:b/><w:bCs/></w:rPr>"
        elif p.startswith("`") and p.endswith("`") and len(p) > 1:
            p, rpr = p[1:-1], '<w:rPr><w:rStyle w:val="CodeChar"/></w:rPr>'
        xml.append(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(p)}</w:t></w:r>')
    return "".join(xml)


def para(text, style=None, numid=None, ilvl=0, ind=None):
    ppr = ""
    if style:
        ppr += f'<w:pStyle w:val="{style}"/>'
    if numid is not None:
        ppr += f'<w:numPr><w:ilvl w:val="{ilvl}"/><w:numId w:val="{numid}"/></w:numPr>'
    if ind:
        ppr += f'<w:ind w:left="{ind}"/>'
    body.append(f"<w:p><w:pPr>{ppr}</w:pPr>{runs(text)}</w:p>")


def code_block(block):
    rs = []
    for i, ln in enumerate(block):
        if i:
            rs.append("<w:br/>")
        rs.append(f'<w:t xml:space="preserve">{escape(ln)}</w:t>')
    body.append(
        '<w:p><w:pPr><w:pStyle w:val="Code"/><w:ind w:left="360"/></w:pPr>'
        f"<w:r>{''.join(rs)}</w:r></w:p>"
    )


def table(rows):
    ncol = max(len(r) for r in rows)
    width = 9360 // ncol
    grid = "".join(f'<w:gridCol w:w="{width}"/>' for _ in range(ncol))
    xml = [
        '<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="5000" w:type="pct"/>'
        '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="0" '
        f'w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr><w:tblGrid>{grid}</w:tblGrid>'
    ]
    for ri, r in enumerate(rows):
        r = r + [""] * (ncol - len(r))
        trpr = "<w:trPr><w:tblHeader/></w:trPr>" if ri == 0 else ""
        cells = []
        for c in r:
            shd = '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>' if ri == 0 else ""
            txt = f"**{c}**" if ri == 0 and c else c
            cells.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shd}</w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:before="20" w:after="20"/></w:pPr>{runs(txt)}</w:p></w:tc>'
            )
        xml.append(f"<w:tr>{trpr}{''.join(cells)}</w:tr>")
    xml.append("</w:tbl>")
    body.append("".join(xml))
    body.append("<w:p/>")


i = 0
cur_num = None
while i < len(lines):
    ln = lines[i]
    s = ln.strip()
    if s.startswith("```"):
        block = []
        i += 1
        while i < len(lines) and not lines[i].strip().startswith("```"):
            block.append(lines[i])
            i += 1
        code_block(block)
        i += 1
        cur_num = None
        continue
    if s.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                rows.append(cells)
            i += 1
        table(rows)
        cur_num = None
        continue
    m = re.match(r"^(#{1,4})\s+(.*)", ln)
    if m:
        para(m.group(2), f"Heading{len(m.group(1))}")
        cur_num = None
    elif re.match(r"^\s*- \[ \] ", ln):
        para("☐ " + re.sub(r"^\s*- \[ \] ", "", ln), "ListParagraph", ind=360)
    elif re.match(r"^\s*- ", ln):
        lvl = 1 if ln.startswith("  ") else 0
        para(re.sub(r"^\s*- ", "", ln), "ListParagraph", numid=1, ilvl=lvl)
    elif re.match(r"^\s*\d+\. ", ln):
        if cur_num is None:
            cur_num = NEXT_NUM[0]
            NEXT_NUM[0] += 1
            new_nums.append(cur_num)
        para(re.sub(r"^\s*\d+\. ", "", ln), "ListParagraph", numid=cur_num)
        i += 1
        continue
    elif s.startswith("> "):
        para(s[2:], "Quote")
    elif s == "":
        pass
    else:
        para(s)
    if not re.match(r"^\s*\d+\. ", ln):
        cur_num = None
    i += 1

sect = (
    '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" '
    'w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
)
doc = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f"<w:document {W_NS}><w:body>{''.join(body)}{sect}</w:body></w:document>"
)

zin = zipfile.ZipFile(tpl)
zout = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    if item.filename == "word/document.xml":
        data = doc.encode("utf8")
    elif item.filename == "word/numbering.xml":
        s = data.decode("utf8")
        extra = "".join(
            f'<w:num w:numId="{n}"><w:abstractNumId w:val="1"/>'
            '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>'
            for n in new_nums
        )
        s = s.replace("</w:numbering>", extra + "</w:numbering>")
        data = s.encode("utf8")
    zout.writestr(item, data)
zout.close()
print(f"wrote {out}: {len(body)} blocks, {len(new_nums)} numbered lists")
