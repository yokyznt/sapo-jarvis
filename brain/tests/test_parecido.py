import numpy as np
import pytest

from sapo.voice.client import Listener
from sapo.voice.engine import WakeMatcher


class Ear:
    def feed(self, samples):
        return [samples]

    def speaking(self):
        return False

    def reset(self):
        pass


class Says:
    def __init__(self, text):
        self.text = text

    def transcribe(self, samples):
        return self.text


def hear(quick, exact="", sense=60, wake="sapo"):
    lis = Listener(Ear(), Says(quick), WakeMatcher(wake), precise=lambda s: exact, sense=lambda: sense)
    out = lis.feed(np.zeros(16000, np.float32))
    return any(m["type"] == "chat" or (m["type"] == "listening" and m["on"]) for m in out), out


@pytest.mark.parametrize("wake", ["sapo", "oye sapo"])
@pytest.mark.parametrize("quick,exact", [
    ("Oyer, zapu. cuéntame un chiste", "Oye, Zapu, cuéntame un chiste."),
    ("Oye. Sapud. Cuéntame un chiste", "Oye, Sapú, cuéntame un chiste."),
    ("Oye Sepu cuéntame un chiste", "Oye, Chapot, cuéntame un chiste."),
    ("oye Sapu", "Oh yes, Apple."),
    ("Sapu abre discord", "Sable, abre Discord."),
    ("oye zapu", ""),
])
def test_wakes_when_the_name_only_resembles(quick, exact, wake):
    assert hear(quick, exact, wake=wake)[0]


@pytest.mark.parametrize("sense", [60, 100])
@pytest.mark.parametrize("quick,exact", [
    ("Oye, Pablo, ven tantito", "Oye, Pablo, ven tantito."),
    ("Oyer. ¿Sbes qué hora es", "Oye, ¿sabes qué hora es?"),
    ("Oye, saca eso de ahí", "Oye, saca eso de ahí."),
    ("oye, chavo. ven", "Oh yeah, Chabu. Ben"),
    ("Oye, chavo, vela.", "Oye, Chabu, Ben."),
    ("Oye, pasame el agua", "Oye, pásame el agua."),
    ("Oye. Capaz que llueve", "Oye, capaz que llueve."),
    ("Me compré unos zapatos", "Me compré unos zapatos."),
    ("El sapo estaba en el charco", "El sapo estaba en el charco."),
    ("Vi un sapo enorme ayer", "Vi un sapo enorme ayer."),
    ("Sí, pues. Ahorita vemos", "Sí, pues, ahorita vemos."),
    ("sepu do hacer", "Se pudo hacer."),
])
def test_ordinary_talk_does_not_wake(quick, exact, sense):
    assert not hear(quick, exact, sense)[0]


class Slow(Ear):
    quick = 0.45
    pos = loud = 0

    def __init__(self):
        self.now = None
        self.done = []

    def feed(self, samples):
        out, self.done = self.done, []
        return out

    def ongoing(self):
        return self.now


class Parts:
    def __init__(self, early, whole):
        self.early, self.whole = early, whole

    def transcribe(self, samples):
        return self.early if samples.size < 16000 else self.whole


def story(early, whole, exact, sense=60):
    ear = Slow()
    lis = Listener(ear, Parts(early, whole), WakeMatcher("sapo"), precise=lambda s: exact, sense=lambda: sense)
    chunk = np.zeros(512, np.float32)
    ear.now = (0, np.zeros(15000, np.float32))
    out = lis.feed(chunk)
    lis.early[2].result()
    out += lis.feed(chunk)
    ear.now, ear.done = None, [np.zeros(32000, np.float32)]
    out += lis.feed(chunk)
    return [m["text"].lower().strip(" .") for m in out if m["type"] == "chat"], lis.armed


@pytest.mark.parametrize("early,whole,exact,order", [
    ("Sapo", "abre discord", "Abre Discord.", "abre discord"),
    ("Sapu", "bre discor", "Sabur, abre Discord.", "abre discord"),
    ("oye sapu", "cuéntame un chiste", "Cuéntame un chiste.", "cuéntame un chiste"),
])
def test_a_name_heard_early_is_not_lost(early, whole, exact, order):
    assert story(early, whole, exact)[0] == [order]


def test_a_name_heard_early_without_an_order_opens_the_ear():
    assert story("hoyye es sapo", "hoy po", "Oh yeah, yeah.") == ([], True)


@pytest.mark.parametrize("early,whole,exact", [
    ("Sapo", "Sapos hay en el río", "Sapos hay en el río."),
    ("oye sab", "Oyer sbes qué hora es", "Oye, ¿sabes qué hora es?"),
    ("oye sap", "Oye, saca eso de ahí", "Oye, saca eso de ahí."),
    ("un sapo", "abre discord", "Abre Discord."),
    ("oye chapo", "oye, chavo. ven", "Oye, chavo, ven."),
    ("oye sapo", "oye, chavo. ven", "Oye, chavo, ven."),
    ("oye sapo", "oye, pablo, abre la puerta", "Oye, Pablo, abre la puerta."),
])
def test_an_early_hint_does_not_wake_with_ordinary_talk(early, whole, exact):
    assert story(early, whole, exact) == ([], False)


def test_zero_sense_only_takes_the_exact_name():
    assert not hear("Oye Sepu cuéntame un chiste", "Oye, Zapu, cuéntame un chiste.", 0)[0]
    assert hear("oye sapo", "", 0)[0]


def test_more_sense_accepts_a_farther_name():
    heard = [hear("Oye chapud, cuéntame un chiste", "", s)[0] for s in (0, 20, 60, 100)]
    assert heard == sorted(heard) and not heard[0] and heard[-1]


def test_the_name_is_not_sent_as_part_of_the_order():
    _, out = hear("Oye Sapu abre discord", "Oye, Zapu, abre Discord.")
    assert [m["text"].lower().strip(" .") for m in out if m["type"] == "chat"] == ["abre discord"]


def test_sense_changes_without_restarting():
    now = [0]
    lis = Listener(Ear(), Says("oye sepu"), WakeMatcher("sapo"), sense=lambda: now[0])
    lis.feed(np.zeros(16000, np.float32))
    assert not lis.armed
    now[0] = 80
    lis.feed(np.zeros(16000, np.float32))
    assert lis.armed


def test_other_names_keep_their_exact_match():
    assert not hear("oye sapu", "", 100, "jarvis")[0]
    assert hear("jarvis", "", 100, "jarvis")[0]


@pytest.mark.parametrize("said", ["Noyes apo. Cuéntame un chiste", "Noye es apo, cuéntame un chiste", "oyes ap, cuéntame un chiste", "Noye es Aple. cuéntame un chiste"])
def test_a_name_cut_in_the_wrong_place_still_counts(said):
    hit = WakeMatcher("sapo", 60).match(said)
    assert hit.kind == "parece" and hit.rest.lower().endswith("cuéntame un chiste") and not WakeMatcher("sapo", 60).denied(said)


@pytest.mark.parametrize("said", ["hoy es apto para todos", "oyes, a poco sí vino", "no oyes a Pablo cuando grita", "hoy es a pocas cuadras", "oye, es apenas martes"])
def test_common_talk_with_the_same_cut_is_not_his_name(said):
    hit = WakeMatcher("sapo", 60).match(said)
    assert not hit.found and hit.kind != "parece"
