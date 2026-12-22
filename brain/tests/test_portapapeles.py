import pytest

from sapo.attention import Foreground
from sapo.portapapeles import CTRL, INSERT, KEEP, SHIFT, ClipError, Clips, Order, understand
from sapo.tools import Toolbox
from tests.conftest import FakeLLM
from tests.test_tools import FakePC


class Board(FakePC):
    def __init__(self, root):
        super().__init__(root)
        self.selected = "lo seleccionado"
        self.secret = self.pressed = False
        self.combos = []
        self.pasted = []

    def clipboard_seq(self):
        return self.seq

    def clipboard_private(self):
        return self.secret

    def clipboard_any(self):
        return bool(self.clip)

    def held(self):
        return self.pressed

    def set_clipboard(self, text):
        self.clip = text
        self.seq += 1

    def clear_clipboard(self):
        self.set_clipboard("")

    def combo(self, *vks):
        self.combos.append(vks)
        if vks in ((CTRL, 0x43), (CTRL, INSERT)) and self.selected:
            self.set_clipboard(self.selected)
        if vks in ((CTRL, 0x56), (SHIFT, INSERT)):
            self.pasted.append(self.clip)


class Desk:
    def __init__(self, tmp_path):
        self.pc = Board(tmp_path)
        self.fg = Foreground("notepad.exe", "Sin título")
        self.keep = True
        self.now = 1000.0
        self.clips = Clips(self.pc, lambda: self.fg, lambda: ("bbva",), lambda: self.keep, lambda: self.now, lambda s: None)

    def user_copies(self, text):
        self.pc.set_clipboard(text)
        self.clips.sync()


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path)


@pytest.mark.parametrize(
    "text, order",
    [
        ("copia esto", Order("copy")),
        ("Sapo, cópialo.", Order("copy")),
        ("copia todo", Order("copy_all")),
        ("pega", Order("paste")),
        ("pégalo aquí", Order("paste")),
        ("pega lo que copié", Order("paste")),
        ("pega lo que copié antes", Order("paste_nth", nth=2)),
        ("pega lo segundo que copié", Order("paste_nth", nth=2)),
        ("pega el tercero", Order("paste_nth", nth=3)),
        ("pega lo que copié de Zoom", Order("paste_match", "Zoom")),
        ("copia y pega Buenos días, Ángel", Order("paste_text", "Buenos días, Ángel")),
        ("pega: Año nuevo", Order("paste_text", "Año nuevo")),
        ("copia el texto Hola", Order("copy_text", "Hola")),
        ("¿qué copié?", Order("show")),
        ("qué he copiado", Order("list")),
        ("borra el historial del portapapeles", Order("clear")),
    ],
)
def test_orders(text, order):
    assert understand(text) == order


@pytest.mark.parametrize("text", ["copia el archivo tarea a documentos", "traduce lo que copié", "pega un grito", "pégale al balón", "copia la carpeta fotos", "borra la nota"])
def test_other_phrases_stay_out(text):
    assert understand(text) is None


def test_copy_and_paste(desk):
    assert desk.clips.run(Order("copy")) == "Copiado." and desk.pc.clip == "lo seleccionado"
    desk.clips.run(Order("paste"))
    desk.clips.run(Order("paste_text", "hola"))
    assert desk.pc.pasted == ["lo seleccionado", "hola"]
    desk.pc.selected = ""
    with pytest.raises(ClipError):
        desk.clips.run(Order("copy"))


@pytest.mark.parametrize("fg", [None, Foreground("Godot_v4.exe", "Sapo"), Foreground("juego.exe", "Juego", True)])
def test_never_types_where_it_should_not(desk, fg):
    desk.fg = fg
    for op in ("copy", "paste", "copy_all"):
        with pytest.raises(ClipError):
            desk.clips.run(Order(op))
    assert not desk.pc.combos


def test_waits_for_the_users_hands(desk):
    desk.pc.pressed = True
    with pytest.raises(ClipError):
        desk.clips.run(Order("paste"))
    assert not desk.pc.combos


def test_terminal_never_gets_ctrl_c_or_many_lines(desk):
    desk.fg = Foreground("WindowsTerminal.exe", "bash")
    desk.clips.run(Order("copy"))
    assert desk.pc.combos == [(CTRL, INSERT)]
    with pytest.raises(ClipError):
        desk.clips.run(Order("paste_text", "uno\ndos"))
    assert desk.pc.clip == "lo seleccionado" and not desk.pc.pasted


def test_history(desk):
    for text in ("uno", "la liga de Zoom", "tres"):
        desk.user_copies(text)
    desk.clips.run(Order("paste_nth", nth=2))
    assert desk.pc.pasted == ["la liga de Zoom"]
    desk.clips.run(Order("paste_match", "uno"))
    assert desk.pc.pasted[-1] == "uno" and [c.text for c in desk.clips.clips] == ["uno", "la liga de Zoom", "tres"]
    for i in range(KEEP + 5):
        desk.user_copies(f"texto {i}")
    assert len(desk.clips.clips) == KEEP
    desk.now += 4000
    desk.clips.sync()
    assert not desk.clips.clips
    desk.user_copies("otro")
    desk.clips.run(Order("clear"))
    assert not desk.clips.clips and not desk.pc.clip


def test_private_things_never_enter(desk):
    desk.pc.secret = True
    desk.user_copies("clave del gestor")
    desk.pc.secret = False
    desk.fg = Foreground("chrome.exe", "BBVA México")
    desk.user_copies("saldo")
    desk.fg = Foreground("notepad.exe", "x")
    desk.user_copies("ghp_" + "a" * 36)
    assert not desk.clips.clips
    with pytest.raises(ClipError):
        desk.clips.run(Order("show"))
    desk.user_copies("normal")
    desk.keep = False
    desk.clips.sync()
    assert not desk.clips.clips


async def test_model_cannot_read_private_clipboard(desk):
    box = Toolbox(desk.pc)
    box.attach_clips(desk.clips)
    desk.pc.secret = True
    desk.user_copies("hunter2")
    result = await box.run("clipboard_read", {})
    assert not result.ok and "hunter2" not in result.text
    assert (await box.run("paste", {}, game=True)).blocked and not desk.pc.pasted


async def test_brain_answers_without_the_model(make_brain, outbox, desk):
    llm = FakeLLM()
    brain = make_brain(llm)
    brain.clips = desk.clips
    desk.user_copies("mi texto")
    await brain.handle({"type": "chat", "text": "qué copié"})
    said = [m for m in outbox if m["type"] == "say"][-1]
    assert "mi texto" in said["text"] and said["private"]
    brain.game = True
    await brain.handle({"type": "chat", "text": "pega"})
    assert not desk.pc.pasted and not llm.calls
