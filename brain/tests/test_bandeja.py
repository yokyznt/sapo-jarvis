import json
import subprocess
import zipfile
from types import SimpleNamespace

import pytest
from PIL import Image

from sapo import bandeja
from sapo.bandeja import TrayError, convert, formats, order, read_text, relevant, take
from sapo.protocol import ProtocolError, decode

from .conftest import FakeLLM


def all_tools(_):
    return True


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / "tarea.pdf"
    pages = [Image.new("RGB", (300, 400), c) for c in ("white", "gray")]
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def tray_of(path, private=False):
    t = take([str(path)], (), "a1", 0.0)
    t.private = private
    return t


@pytest.mark.parametrize("to", ["jpg", "webp", "pdf", "avif", "gif", "bmp", "tiff", "ico"])
def test_images_convert_and_keep_the_original(tmp_path, to):
    src = tmp_path / "foto.png"
    Image.new("RGBA", (80, 60), (200, 30, 40, 120)).save(src)
    before = src.read_bytes()
    made = convert([src], to)[0]
    assert made == tmp_path / f"foto.{to}" and made.stat().st_size > 0
    assert src.read_bytes() == before
    if to != "pdf":
        with Image.open(made) as img:
            img.load()
    assert convert([src], to)[0].name == f"foto (2).{to}"
    assert not list(tmp_path.glob(".sapo-*"))


def test_heic_opens(tmp_path):
    import pillow_heif

    src = tmp_path / "iphone.heic"
    pillow_heif.from_pillow(Image.new("RGB", (64, 64), "green")).save(src)
    with Image.open(convert([src], "jpg")[0]) as img:
        assert img.format == "JPEG" and img.size == (64, 64)


def test_pdf_becomes_one_image_per_page(pdf):
    made = convert([pdf], "png")[0]
    assert made.is_dir() and sorted(p.name for p in made.iterdir()) == ["tarea 1.png", "tarea 2.png"]


def test_scanned_pdf_has_no_text_but_can_be_looked_at(pdf):
    assert read_text(pdf).strip() == ""
    assert [mime for mime, _ in bandeja.looks(pdf)] == ["image/jpeg", "image/jpeg"]
    with pytest.raises(TrayError):
        convert([pdf], "txt")


def test_zip_and_unzip(tmp_path):
    a, b = tmp_path / "uno.txt", tmp_path / "dos.txt"
    a.write_text("hola", encoding="utf-8")
    b.write_text("adiós", encoding="utf-8")
    packed = convert([a, b], "zip")[0]
    out = convert([packed], "carpeta")[0]
    assert {p.name: p.read_text("utf-8") for p in out.iterdir()} == {"uno.txt": "hola", "dos.txt": "adiós"}
    assert "uno.txt" in read_text(packed)


def test_unzip_never_leaves_its_folder(tmp_path):
    evil = tmp_path / "malo.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../../fuera.txt", "x")
        z.writestr("ok.txt", "x")
    out = convert([evil], "carpeta")[0]
    assert not (tmp_path / "fuera.txt").exists() and not (tmp_path.parent / "fuera.txt").exists()
    assert (out / "ok.txt").exists()


def test_tables_go_both_ways(tmp_path):
    src = tmp_path / "gastos.csv"
    src.write_text("día;monto\nlunes;20\nmartes;35\n", encoding="utf-8")
    made = convert([src], "json")[0]
    assert json.loads(made.read_text("utf-8")) == [{"día": "lunes", "monto": "20"}, {"día": "martes", "monto": "35"}]
    assert convert([made], "csv")[0].read_text("utf-8-sig").splitlines() == ["día,monto", "lunes,20", "martes,35"]


def test_broken_file_leaves_nothing(tmp_path):
    src = tmp_path / "rota.png"
    src.write_bytes(b"no soy una imagen")
    with pytest.raises(TrayError):
        convert([src], "jpg")
    assert [p.name for p in tmp_path.iterdir()] == ["rota.png"]


def test_reads_docx_xlsx_and_pptx(tmp_path):
    word, sheet, slides = tmp_path / "a.docx", tmp_path / "b.xlsx", tmp_path / "c.pptx"
    with zipfile.ZipFile(word, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="w"><w:p><w:r><w:t>Hola</w:t></w:r><w:r><w:t xml:space="preserve"> mundo</w:t></w:r></w:p><w:p><w:t>Dos</w:t></w:p></w:document>')
    with zipfile.ZipFile(sheet, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Notas" sheetId="1"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", '<s:sst xmlns:s="s"><s:si><s:t>Ana</s:t></s:si></s:sst>')
        z.writestr("xl/worksheets/sheet1.xml", '<s:worksheet xmlns:s="s"><s:sheetData><s:row><s:c t="s"><s:v>0</s:v></s:c><s:c><s:v>9.5</s:v></s:c></s:row></s:sheetData></s:worksheet>')
    with zipfile.ZipFile(slides, "w") as z:
        z.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="p" xmlns:a="a"><a:p><a:r><a:t>Portada</a:t></a:r></a:p></p:sld>')
    assert read_text(word) == "Hola mundo\nDos\n"
    assert "Notas" in read_text(sheet) and "Ana\t9.5" in read_text(sheet)
    assert "Portada" in read_text(slides)


def test_writes_excel_word_and_pdf_without_office(tmp_path, monkeypatch):
    monkeypatch.setattr(bandeja, "with_office", None)
    table, note = tmp_path / "gastos.csv", tmp_path / "nota.txt"
    table.write_text("día,monto,clave\nlunes,20.5,007\nmartes,,<b>&\n", encoding="utf-8")
    note.write_text("Ñandú y pingüino\n" + "palabra " * 60 + "\n" + "línea\n" * 150, encoding="utf-8")
    sheet = convert([table], "xlsx")[0]
    assert bandeja.book_of(sheet) == [("Hoja1", [["día", "monto", "clave"], ["lunes", "20.5", "007"], ["martes", "", "<b>&"]])]
    assert convert([sheet], "csv")[0].read_text("utf-8-sig").splitlines()[1] == "lunes,20.5,007"
    assert read_text(convert([note], "docx")[0]).startswith("Ñandú y pingüino\npalabra")
    page = convert([note], "pdf")[0]
    said = read_text(page)
    assert "Ñandú y pingüino" in said and said.count("línea") == 150 and "[Página 3]" in said
    assert "lunes" in read_text(convert([table], "pdf")[0])


def test_excel_dates_and_gaps_survive(tmp_path):
    src = tmp_path / "fechas.xlsx"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="A/B" sheetId="1"/><sheet name="Dos" sheetId="2"/></sheets></workbook>')
        z.writestr("xl/styles.xml", '<styleSheet><numFmts><numFmt numFmtId="170" formatCode="dd/mm/yyyy"/><numFmt numFmtId="171" formatCode="[Red]0.00"/></numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="170"/><xf numFmtId="171"/></cellXfs></styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1"><c r="A1" s="1"><v>46384</v></c><c r="C1" s="2"><v>46384</v></c></row></sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", '<worksheet><sheetData><row r="2"><c r="B2"><v>5</v></c></row></sheetData></worksheet>')
    assert bandeja.book_of(src) == [("A/B", [["2026-12-28", "", "46384"]]), ("Dos", [[], ["", "5"]])]
    made = convert([src], "csv")[0]
    assert sorted(p.name for p in made.iterdir()) == ["A_B.csv", "Dos.csv"]


def test_office_is_never_opened_without_a_license(monkeypatch):
    monkeypatch.setattr(bandeja.escribe, "licensed", lambda: False)
    assert not any(bandeja.office(kind) for kind in bandeja.OFFICE)


def test_big_text_is_read_and_searched(tmp_path):
    big = tmp_path / "enorme.txt"
    big.write_text("relleno normal\n" * 200_000 + "la clave del salon es jirafa\n" + "relleno normal\n" * 100_000, encoding="utf-8")
    assert big.stat().st_size > 2 * 1024 * 1024
    text = "a " * 60_000 + "el salon azul abre a las nueve " + "b " * 60_000
    short = relevant(text, "¿a qué hora abre el salon azul?")
    assert len(short) < 14_000 and "abre a las nueve" in short
    found = bandeja.excerpt(read_text(big), "¿cuál es la clave del salon?")
    assert "jirafa" in found and found.startswith("[Son fragmentos")
    assert bandeja.excerpt("corto", "¿qué dice?") == "corto"


def test_formats_only_offers_what_this_pc_can_do(tmp_path):
    word = tmp_path / "a.docx"
    word.write_bytes(b"PK")
    assert formats([word], all_tools) == ["pdf", "txt", "html", "odt", "rtf", "zip"]
    assert formats([word], lambda _: False) == ["zip"]
    song = tmp_path / "a.mp3"
    song.write_bytes(b"x")
    assert formats([song], lambda _: False) == ["zip"]


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("conviértelo a jpg", ("convert", "jpg", "")),
        ("sapo pasalo a pdf porfa", ("convert", "pdf", "")),
        ("puedes convertir este archivo a webp", ("convert", "webp", "")),
        ("conviertelo a jpeg", ("convert", "jpg", "")),
        ("comprímelo", ("convert", "zip", "")),
        ("mándaselo a ana", ("send", "ana", "whatsapp")),
        ("mandale el archivo a los compas por discord", None),
        ("mandaselo a ana por telegram", ("send", "ana", "telegram")),
        ("mándalo por discord", ("share", "", "discord")),
        ("q hay dentro", ("ask", "q hay dentro", "")),
        ("de qué trata el documento", ("ask", "de qué trata el documento", "")),
        ("conviertelo a docx", ("cant", "docx", "")),
        ("suelta el archivo", ("close", "", "")),
        ("pon música", None),
        ("qué hora es", None),
        ("cierra discord", None),
        ("mándale un saludo a ana", None),
        ("convierte 5 dolares a pesos", None),
        ("cómo está el clima", None),
    ],
)
def test_orders(tmp_path, said, want):
    src = tmp_path / "foto.png"
    Image.new("RGB", (8, 8)).save(src)
    got = order(said, tray_of(src))
    if want is None and said.startswith("mandale el archivo"):
        assert got is None or got[0] == "send"
    else:
        assert got == want


def msg(do, **more):
    return decode(json.dumps({"type": "file", "do": do, **more}))


def test_protocol_checks_files():
    assert msg("open", paths=[" C:/a.txt "])["paths"] == ["C:/a.txt"]
    for bad in ({"do": "borrar"}, {"do": "open", "paths": []}, {"do": "open", "paths": "a"}, {"do": "open", "paths": ["a\x00b"]}):
        with pytest.raises(ProtocolError):
            decode(json.dumps({"type": "file", **bad}))


class FakeWa:
    linked = True

    def __init__(self):
        self.sent = []
        self.store = self

    def recent(self, n):
        return [{"jid": "1@s.whatsapp.net", "name": "Ana"}]

    def pick(self, who):
        return "1@s.whatsapp.net", "Ana"

    async def send_file(self, jid, path):
        self.sent.append((jid, path.name))


async def opened(make_brain, path, llm=None):
    brain = make_brain(llm or FakeLLM())
    brain.tools = SimpleNamespace(whatsapp=FakeWa())
    await brain.handle(msg("open", paths=[str(path)]))
    return brain


async def test_drop_only_asks_what_to_do(make_brain, outbox, tmp_path):
    src = tmp_path / "notas.txt"
    src.write_text("hola", encoding="utf-8")
    llm = FakeLLM()
    await opened(make_brain, src, llm)
    card = outbox[-1]
    assert card["type"] == "notch_file" and card["state"] == "ready" and card["name"] == "notas.txt"
    assert card["chats"] == [{"id": "1@s.whatsapp.net", "name": "Ana"}] and "zip" in card["formats"]
    assert str(tmp_path) not in json.dumps(card) and llm.calls == []


@pytest.mark.parametrize("yes", [True, False])
async def test_send_always_asks_first(make_brain, outbox, tmp_path, yes):
    src = tmp_path / "notas.txt"
    src.write_text("hola", encoding="utf-8")
    brain = await opened(make_brain, src)
    asked = []

    async def ask(question, spoken=""):
        asked.append((question, spoken))
        return yes

    brain.ask = ask
    await brain.handle(msg("send", id=brain.drops.tray.id, to="1@s.whatsapp.net", net="whatsapp"))
    assert len(asked) == 1 and "notas.txt" in asked[0][0] and "Ana" in asked[0][0] and "notas" not in asked[0][1]
    assert brain.tools.whatsapp.sent == ([("1@s.whatsapp.net", "notas.txt")] if yes else [])


async def test_old_card_cannot_act(make_brain, outbox, tmp_path):
    src = tmp_path / "notas.txt"
    src.write_text("hola", encoding="utf-8")
    brain = await opened(make_brain, src)
    await brain.handle(msg("convert", id="otro", to="zip"))
    assert outbox[-1]["state"] == "closed" and [p.name for p in tmp_path.iterdir()] == ["notas.txt"]


async def test_convert_by_chat_then_uses_the_new_file(make_brain, outbox, tmp_path):
    src = tmp_path / "foto.png"
    Image.new("RGB", (20, 20), "red").save(src)
    llm = FakeLLM()
    brain = await opened(make_brain, src, llm)
    await brain.handle(decode(json.dumps({"type": "chat", "text": "conviertelo a jpg"})))
    assert (tmp_path / "foto.jpg").exists() and brain.drops.tray.name == "foto.jpg"
    assert any(m.get("state") == "done" for m in outbox) and llm.calls == []


async def test_other_apps_copy_and_open_without_sending(make_brain, outbox, tmp_path):
    src = tmp_path / "notas.txt"
    src.write_text("hola", encoding="utf-8")
    brain = await opened(make_brain, src)
    copied, went = [], []
    brain.drops.copy, brain.drops.launch = copied.extend, went.append
    await brain.handle(msg("share", id=brain.drops.tray.id, net="telegram"))
    assert [p.name for p in copied] == ["notas.txt"] and went == ["https://web.telegram.org/"]
    assert brain.tools.whatsapp.sent == []


async def test_private_file_never_reaches_the_model(make_brain, outbox, tmp_path):
    src = tmp_path / "contraseñas.txt"
    src.write_text("hunter2", encoding="utf-8")
    llm = FakeLLM()
    brain = await opened(make_brain, src, llm)
    await brain.handle(msg("ask", id=brain.drops.tray.id))
    assert llm.calls == [] and "hunter2" not in json.dumps(outbox)


async def test_question_about_the_file_reaches_the_model(make_brain, outbox, tmp_path):
    src = tmp_path / "menu.txt"
    src.write_text("El pozole cuesta ochenta pesos.", encoding="utf-8")
    llm = FakeLLM([json.dumps({"say": "Cuesta ochenta pesos.", "mood": "happy"})])
    brain = await opened(make_brain, src, llm)
    await brain.handle(decode(json.dumps({"type": "chat", "text": "¿cuánto cuesta el pozole del archivo?"})))
    prompt = llm.calls[0][-1]["content"]
    assert "ochenta pesos" in prompt and "cuánto cuesta" in prompt
    assert any("ochenta" in m.get("text", "") for m in outbox)


def test_hidden_windows(monkeypatch):
    seen = {}

    def fake(cmd, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(bandeja.subprocess, "run", fake)
    bandeja.run(["x"], 1)
    assert seen["creationflags"] == bandeja.HIDDEN and seen["stdin"] == subprocess.DEVNULL
