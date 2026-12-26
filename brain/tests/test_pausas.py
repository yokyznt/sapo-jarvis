import numpy as np
import pytest

from sapo.despacho import llamada
from sapo.ordenes import route
from sapo.pc import Window
from sapo.tools import Toolbox, find_window
from sapo.voice.client import Listener
from sapo.voice.engine import RATE, WakeMatcher
from sapo.voice.fin import completes, hold, mend, site, strange
from tests.test_tools import FakePC


class Closed:
    closed = (3 * RATE, 4 * RATE)


def listener(joined=""):
    heard = []

    def precise(samples):
        heard.append(samples.size)
        return joined

    out = Listener(Closed(), None, WakeMatcher("sapo"), precise=precise)
    out.fired, out.heard, out.half = 2 * RATE, "abre YouTube", np.zeros(RATE, np.float32)
    return out, heard


@pytest.mark.parametrize("text", ["abre YouTube en Chrome", "abre YouTube, en Chome", "abre YouTube entrome", "abre YouTube. En Tromet", "abre YouTube en el navegador de Google Chrome"])
def test_site_opens_in_the_browser_you_name(text):
    assert (site(text), site(text, True)) == ("youtube.com", "chrome")


@pytest.mark.parametrize("text", ["abre YouTube", "abre Chrome", "abre YouTube en crema", "abre YouTube en la tele"])
def test_no_browser_is_made_up(text):
    assert site(text, True) == ""


def test_search_keeps_the_browser_apart():
    assert route("busca gatos en Chrome").pasos[0]["args"] == {"consulta": "gatos", "navegador": "chrome"}
    assert route("busca cuánto mide un edge").pasos[0]["args"] == {"consulta": "cuánto mide un edge"}


@pytest.mark.parametrize("late, whole", [("en Chrome", "abre YouTube en Chrome"), ("enchrome", "abre YouTube enchrome"), ("entonces", ""), ("en la tarde", "")])
def test_late_browser_joins_the_site(late, whole):
    assert completes("abre YouTube", late) == whole


def test_unclear_tail_is_heard_again_with_its_order():
    out, heard = listener("Sapo, abre YouTube en Chrome.")
    assert site(out.follows(np.zeros(RATE, np.float32), "en Smez."), True) == "chrome"
    assert heard == [2 * RATE]


@pytest.mark.parametrize("joined, text", [("Sapo, abre YouTube en la noche", "en la noche"), ("Sapo, abre Gmail en Chrome", "en eso"), ("Sapo, abre YouTube en Chrome", "qué calor")])
def test_other_talk_does_not_open_it_twice(joined, text):
    out, _ = listener(joined)
    assert out.follows(np.zeros(RATE, np.float32), text) == ""


def test_a_name_that_makes_no_sense_is_heard_again():
    out, heard = listener("Sapo, cierra Spotify")
    out.prefix = "cierra"
    assert out.rejoin(np.zeros(RATE, np.float32), "fe") == "cierra Spotify"
    assert out.prefix == "" and heard == [2 * RATE]


def test_a_clear_name_is_not_heard_twice():
    out, heard = listener("no")
    out.prefix = "cierra"
    assert out.rejoin(np.zeros(RATE, np.float32), "Spotify") == "Spotify"
    assert heard == []


def test_verbs_alone_wait_for_the_name():
    assert hold("cierra") > hold("sube") and hold("abre") > hold("cierra")
    assert mend("Sabadek Discord") == "abre Discord"
    assert strange("cierra fe") and not strange("cierra S potife")


def test_misheard_name_does_not_stick_to_the_verb():
    assert mend("Sab, sube") == "sube" and mend("Zapo, sube el volumen") == "sube el volumen"
    assert mend("Sab, qué calor") == "Sab, qué calor"
    assert mend("abre, abre YouTube") == "abre YouTube"
    assert mend("Sabre abre YouTube en Chrome") == "abre YouTube en Chrome"


class Browsers(FakePC):
    def open_url(self, url, browser=""):
        if browser == "firefox":
            raise LookupError(browser)
        self.calls.append(("open_url", url, browser))


async def test_named_browser_reaches_the_pc(tmp_path):
    pc = Browsers(tmp_path)
    box = Toolbox(pc)
    name, args = llamada("web.abrir", {"url": "youtube.com", "navegador": "chrome"})
    assert (await box.run(name, args)).ok
    assert pc.calls[-1] == ("open_url", "https://youtube.com", "chrome")
    told = await box.run("open_url", {"url": "youtube.com", "browser": "firefox"})
    assert told.ok and "no encontré firefox" in told.text
    assert pc.calls[-1] == ("open_url", "https://youtube.com", "")


def test_half_heard_window_name_still_closes():
    wins = [Window(7, "Bad Bunny - MONACO", "Spotify.exe"), Window(8, "Inicio", "chrome.exe")]
    assert find_window(wins, "S potife").hwnd == 7
    assert find_window(wins, "calendario") is None
