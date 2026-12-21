import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import grabar_banco as g


def test_nombres():
    assert g.nombre_positivo("0.5m", "oye_sapo", 3) == "0.5m_oye_sapo_3.wav"
    assert g.nombre_negativo("juego", 7) == "juego_7.wav"


def test_plan_proporcion():
    p = g.plan_frases(50, 1)
    assert len(p) == 50
    assert p.count("oye_sapo") == 30
    assert p.count("sapo") == 12 or p.count("sapo") == 13
    assert p.count("oye_sapito") in (7, 8)
    for n in (1, 7, 33, 101):
        assert len(g.plan_frases(n)) == n


def test_guardar_y_leer(tmp_path):
    x = (np.sin(np.linspace(0, 100, 40000)) * 10000).astype(np.int16)
    r = g.guardar_wav(tmp_path / "a" / "x.wav", x)
    d, sr = g.leer_wav(r)
    assert sr == 16000 and np.array_equal(d, x)


def test_float_a_int16(tmp_path):
    r = g.guardar_wav(tmp_path / "f.wav", np.array([0.0, 1.0, -1.0], np.float32))
    d, _ = g.leer_wav(r)
    assert d.tolist() == [0, 32767, -32767]


def test_dividir_clips():
    clips, resto = g.dividir_clips(np.zeros(16000 * 25, np.int16))
    assert len(clips) == 2 and all(len(c) == 160000 for c in clips)
    assert len(resto) == 16000 * 5


def test_siguiente_indice(tmp_path):
    assert g.siguiente_indice(tmp_path, "1m_sapo_") == 1
    for n in (1, 2, 5):
        (tmp_path / f"1m_sapo_{n}.wav").write_bytes(b"")
    (tmp_path / "1m_sapo_x.wav").write_bytes(b"")
    assert g.siguiente_indice(tmp_path, "1m_sapo_") == 6
    assert g.contar(tmp_path) == 4


def test_nivel():
    assert g.nivel(np.zeros(100, np.int16)) == 0.0
    assert 0.5 < g.nivel(np.full(100, 20000, np.int16)) <= 1.0
