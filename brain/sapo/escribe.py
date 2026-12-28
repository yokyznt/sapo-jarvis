import ctypes
import os
import re
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LICENSE = "Get-CimInstance -Query \"SELECT LicenseStatus FROM SoftwareLicensingProduct WHERE ApplicationID='0ff1ce15-a989-479d-af46-f275c6370663' AND PartialProductKey IS NOT NULL\" | ForEach-Object { $_.LicenseStatus }"
REST = 600.0
PAPER = (595.0, 842.0)
MARGIN = 48.0
DATES = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}
NUMBER = re.compile(r"-?(?:0|[1-9]\d{0,14})(?:\.\d{1,12})?")
BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
OPEN = "http://schemas.openxmlformats.org"
_license: list[tuple[float, bool]] = []


def licensed() -> bool:
    if sys.platform != "win32":
        return False
    if _license and time.monotonic() - _license[0][0] < REST:
        return _license[0][1]
    ok = False
    folder = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Office/Licenses"
    if folder.is_dir() and any(p.is_file() for p in folder.rglob("*")):
        ok = True
    else:
        exe = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            done = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", LICENSE], stdin=subprocess.DEVNULL, capture_output=True, timeout=10, creationflags=HIDDEN)
            ok = b"1" in done.stdout.split()
        except (OSError, subprocess.TimeoutExpired):
            ok = False
    _license[:] = [(time.monotonic(), ok)]
    return ok


def package(out: Path, kind: str, main: str, parts: dict[str, str], links: str = "") -> None:
    types = "".join(f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.{what}+xml"/>' for name in parts if (what := TYPES.get(re.sub(r"\d+", "", name))))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{HEAD}<Types xmlns="{OPEN}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>{types}</Types>')
        z.writestr("_rels/.rels", f'{HEAD}<Relationships xmlns="{OPEN}/package/2006/relationships"><Relationship Id="rId1" Type="{OPEN}/officeDocument/2006/relationships/officeDocument" Target="{main}"/></Relationships>')
        if links:
            z.writestr(f"{kind}/_rels/{Path(main).name}.rels", f'{HEAD}<Relationships xmlns="{OPEN}/package/2006/relationships">{links}</Relationships>')
        for name, body in parts.items():
            z.writestr(name, HEAD + body)


TYPES = {"word/document.xml": "wordprocessingml.document.main", "xl/workbook.xml": "spreadsheetml.sheet.main", "xl/worksheets/sheet.xml": "spreadsheetml.worksheet"}


def clean(text: str) -> str:
    return escape(BAD.sub("", text))


def docx(text: str, out: Path) -> None:
    lines = "".join(f'<w:p><w:r><w:t xml:space="preserve">{clean(line)}</w:t></w:r></w:p>' for line in text.replace("\t", "    ").splitlines())
    package(out, "word", "word/document.xml", {"word/document.xml": f'<w:document xmlns:w="{OPEN}/wordprocessingml/2006/main"><w:body>{lines}<w:sectPr/></w:body></w:document>'})


def column(n: int) -> str:
    name = ""
    while n >= 0:
        name, n = chr(65 + n % 26) + name, n // 26 - 1
    return name


def xlsx(rows: list[list[str]], out: Path) -> None:
    body = []
    for y, row in enumerate(rows, 1):
        cells = []
        for x, value in enumerate(row):
            at = f"{column(x)}{y}"
            if NUMBER.fullmatch(value) and len(re.sub(r"\D", "", value)) <= 15:
                cells.append(f'<c r="{at}"><v>{value}</v></c>')
            elif value:
                cells.append(f'<c r="{at}" t="inlineStr"><is><t xml:space="preserve">{clean(value[:32767])}</t></is></c>')
        body.append(f'<row r="{y}">{"".join(cells)}</row>')
    main = f"{OPEN}/spreadsheetml/2006/main"
    rel = f"{OPEN}/officeDocument/2006/relationships"
    package(
        out, "xl", "xl/workbook.xml",
        {
            "xl/workbook.xml": f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="Hoja1" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{main}"><sheetData>{"".join(body)}</sheetData></worksheet>',
        },
        f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>',
    )


def local(el) -> str:
    return el.tag.rsplit("}", 1)[-1]


def stamp(value: str, old: bool) -> str:
    try:
        when = datetime(1904, 1, 1) if old else datetime(1899, 12, 30)
        when += timedelta(seconds=round(float(value) * 86400))
    except (ValueError, OverflowError):
        return value
    if float(value) < 1:
        return when.strftime("%H:%M:%S")
    return when.strftime("%Y-%m-%d" if when.hour == when.minute == when.second == 0 else "%Y-%m-%d %H:%M:%S")


def sheets(z: zipfile.ZipFile, read, limit: int) -> list[tuple[str, list[list[str]]]]:
    names = set(z.namelist())
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        for si in ElementTree.fromstring(read(z, "xl/sharedStrings.xml")):
            shared.append("".join(t.text or "" for r in si if local(r) != "rPh" for t in r.iter() if local(t) == "t"))
    dated: set[int] = set()
    if "xl/styles.xml" in names:
        styles = ElementTree.fromstring(read(z, "xl/styles.xml"))
        custom = {int(f.get("numFmtId", 0)) for f in styles.iter() if local(f) == "numFmt" and re.search(r"[dyh]", re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", f.get("formatCode", "")).lower())}
        for group in styles:
            if local(group) == "cellXfs":
                dated = {i for i, xf in enumerate(group) if int(xf.get("numFmtId", 0)) in DATES | custom}
    book = ElementTree.fromstring(read(z, "xl/workbook.xml"))
    old = any(local(e) == "workbookPr" and e.get("date1904") in ("1", "true") for e in book.iter())
    targets = {}
    if "xl/_rels/workbook.xml.rels" in names:
        targets = {r.get("Id"): r.get("Target", "") for r in ElementTree.fromstring(read(z, "xl/_rels/workbook.xml.rels"))}
    out, size = [], 0
    for i, sheet in enumerate([e for e in book.iter() if local(e) == "sheet"], 1):
        link = next((v for k, v in sheet.attrib.items() if k.endswith("}id")), "")
        target = targets.get(link, f"worksheets/sheet{i}.xml")
        part = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
        if part not in names or "worksheet" not in part:
            continue
        rows: list[list[str]] = []
        for row in ElementTree.fromstring(read(z, part)).iter():
            if local(row) != "row":
                continue
            line: list[str] = []
            for c in row:
                value = "".join(v.text or "" for v in c.iter() if local(v) in ("v", "t"))
                kind = c.get("t", "n")
                if kind == "s" and value.isdigit() and int(value) < len(shared):
                    value = shared[int(value)]
                elif kind == "b":
                    value = "VERDADERO" if value == "1" else "FALSO"
                elif kind == "n" and value and int(c.get("s", 0)) in dated:
                    value = stamp(value, old)
                letters = re.match(r"[A-Z]+", c.get("r", ""))
                if letters:
                    at = 0
                    for ch in letters[0]:
                        at = at * 26 + ord(ch) - 64
                    line += [""] * (at - 1 - len(line))
                line.append(value)
                size += len(value) + 1
            while int(row.get("r", 0) or 0) - 1 > len(rows) and len(rows) < 100_000:
                rows.append([])
            rows.append(line)
            if size > limit:
                break
        out.append((sheet.get("name", f"Hoja {i}"), rows))
        if size > limit:
            break
    return out


def grid(rows: list[list[str]], wide: int) -> str:
    count = max((len(r) for r in rows), default=0)
    if not count:
        return ""
    room = max(6, (wide - 3 * (count - 1)) // count)
    size = [min(max((len(r[i]) for r in rows if i < len(r)), default=1), max(room, wide - 9 * (count - 1) if count == 1 else room)) for i in range(count)]
    out = []
    for n, row in enumerate(rows):
        cells = [[(row[i] if i < len(row) else "").replace("\n", " ")[k : k + size[i]] for k in range(0, max(1, len(row[i]) if i < len(row) else 1), max(1, size[i]))] for i in range(count)]
        for k in range(max(map(len, cells))):
            out.append("   ".join((c[k] if k < len(c) else "").ljust(size[i]) for i, c in enumerate(cells)).rstrip())
        if n == 0:
            out.append("   ".join("-" * s for s in size))
    return "\n".join(out)


def pdf(text: str, out: Path, wide: bool = False) -> None:
    import pypdfium2
    import pypdfium2.raw as raw

    fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
    data = (fonts / "consola.ttf").read_bytes()
    size = 8.0 if wide else 10.0
    paper = PAPER[::-1] if wide else PAPER
    across, down = width(wide), int((paper[1] - 2 * MARGIN) / (size * 1.4))
    lines: list[str] = []
    for line in BAD.sub("", text).expandtabs(4).splitlines():
        while len(line) > across:
            cut = line.rfind(" ", across // 2, across + 1)
            cut = cut if cut > 0 else across
            lines.append(line[:cut])
            line = line[cut:].lstrip(" ")
        lines.append(line)
    doc = pypdfium2.PdfDocument.new()
    buf = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
    font = raw.FPDFText_LoadFont(doc.raw, buf, len(data), raw.FPDF_FONT_TRUETYPE, 1)
    try:
        for start in range(0, max(1, len(lines)), down):
            page = doc.new_page(*paper)
            for i, line in enumerate(lines[start : start + down]):
                if not line.strip():
                    continue
                obj = raw.FPDFPageObj_CreateTextObj(doc.raw, font, size)
                words = ctypes.create_string_buffer(line.encode("utf-16-le") + b"\x00\x00")
                raw.FPDFText_SetText(obj, ctypes.cast(words, ctypes.POINTER(ctypes.c_ushort)))
                raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, MARGIN, paper[1] - MARGIN - size - i * size * 1.4)
                raw.FPDFPage_InsertObject(page.raw, obj)
            page.gen_content()
            page.close()
        doc.save(str(out))
    finally:
        raw.FPDFFont_Close(font)
        doc.close()


def width(wide: bool = False) -> int:
    size = 8.0 if wide else 10.0
    return int(((PAPER[1] if wide else PAPER[0]) - 2 * MARGIN) / (size * 0.55))
