import pytest

from sapo.letras import KEEP, Letras, fits, lead, pack, parse, searchable, tidy

SONG = {"title": "De Música Ligera", "artist": "Soda Stereo", "len": 213.0, "app": "Spotify", "playing": True, "pos": 0.0, "cover": ""}


def row(title="De Música Ligera", artist="Soda Stereo", duration=213.0, synced="[00:01.00] Ella durmió\n[00:05.50] Y yo desperté"):
    return {"trackName": title, "artistName": artist, "duration": duration, "syncedLyrics": synced}


def source(get=None, search=None):
    asked = []

    async def fake(path, params):
        asked.append((path, params))
        return get if path == "get" else search

    s = Letras(fake)
    s.asked = asked
    return s


def test_parse_orders_repeats_and_keeps_pauses():
    assert parse("[ar:Alguien]\n[00:10.50][00:02.00] coro \n[00:05.00]\nsin tiempo\n[01:00.25] fin") == [[2.0, "coro"], [5.0, ""], [10.5, "coro"], [60.25, "fin"]]


@pytest.mark.parametrize(("raw", "clean"), [
    ("Ella Baila Sola (Official Video)", "Ella Baila Sola"),
    ("De Música Ligera - Remasterizado 2007", "De Música Ligera"),
    ("Persiana Americana - 2007 Remaster", "Persiana Americana"),
    ("Título (feat. Otro)", "Título"),
    ("Corazón (Partío)", "Corazón (Partío)"),
    ("Uno - Dos", "Uno - Dos"),
])
def test_tidy(raw, clean):
    assert tidy(raw) == clean


def test_lead():
    assert lead("Eslabon Armado, Peso Pluma") == "Eslabon Armado"
    assert lead("Soda Stereo") == "Soda Stereo"


def test_only_music_apps_are_looked_up():
    assert searchable(SONG)
    for bad in (None, {**SONG, "app": "Chrome"}, {**SONG, "app": "YouTube"}, {**SONG, "artist": ""}, {**SONG, "len": 0.0}):
        assert not searchable(bad)


def test_another_song_or_version_does_not_fit():
    args = "De Música Ligera", "Soda Stereo", 213.0
    assert fits(row(), *args)
    for bad in (None, row(title="Otra"), row(artist="Otro Grupo"), row(duration=230.0), row(synced=None), row(title="")):
        assert not fits(bad, *args)


async def test_find_uses_the_closest_and_remembers():
    s = source(None, [row(duration=215.0, synced="[00:01.00] lejos"), row(duration=213.4, synced="[00:01.00] cerca"), row(title="Otra")])
    assert await s.find(SONG) == [[1.0, "cerca"]]
    assert await s.find({**SONG, "pos": 90.0}) == [[1.0, "cerca"]]
    assert [p for p, _ in s.asked] == ["get", "search"]


async def test_missing_lyrics_are_not_asked_again_and_memory_is_short():
    s = source(None, [])
    assert await s.find(SONG) == [] and await s.find(SONG) == []
    assert len(s.asked) == 2
    for i in range(KEEP + 5):
        await s.find({**SONG, "title": f"Canción {i}"})
    assert len(s.kept) == KEEP


async def test_pack():
    assert await pack(source(row()), SONG) == {"song": "De Música Ligera|Soda Stereo", "lines": [[1.0, "Ella durmió"], [5.5, "Y yo desperté"]]}
