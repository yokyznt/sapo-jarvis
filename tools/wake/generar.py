import csv
import json
import math
import random
import re
import subprocess
import sys
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from huggingface_hub import hf_hub_download
from piper_tts import PiperVoice, SynthesisConfig
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

SR = 16000
AQUI = Path(__file__).resolve().parent
DESTINO = AQUI.parent.parent / "brain" / "tests" / "audio" / "sint"
VOCES_DIR = AQUI / "voces"
MUSICA = Path("C:/Users/yokis/Music")
NOWIN = 0x08000000

VOCES = [
    "es/es_ES/carlfm/x_low/es_ES-carlfm-x_low",
    "es/es_ES/davefx/medium/es_ES-davefx-medium",
    "es/es_ES/sharvard/medium/es_ES-sharvard-medium",
    "es/es_MX/ald/medium/es_MX-ald-medium",
    "es/es_MX/ald/x_low/es_MX-ald-x_low",
    "es/es_MX/claude/high/es_MX-claude-high",
]

POS = {
    "oye sapo": (0.5, ["oye sapo", "oye, sapo", "oye sapo.", "¡oye sapo!", "oye sapo...", "¡oye, sapo!"]),
    "sapo": (0.3, ["sapo", "sapo.", "¡sapo!", "sapo...", "¿sapo?"]),
    "oye sapito": (0.2, ["oye sapito", "oye, sapito", "oye sapito.", "¡oye sapito!", "¿oye sapito?"]),
}
N_POS = 600

FRASES = [
    "hoy hace mucho calor en la ciudad y no tengo ganas de salir",
    "necesito comprar leche, huevos y un poco de pan para la cena",
    "el partido de ayer estuvo muy emocionante hasta el último minuto",
    "puedes subir el volumen de la música por favor",
    "mañana tengo que levantarme temprano para ir al trabajo",
    "la reunión empieza a las tres de la tarde en la sala grande",
    "estoy jugando una partida nueva y creo que voy a ganar",
    "dónde dejé las llaves del coche, las busqué por toda la casa",
    "me gusta mucho caminar por el parque cuando no hay gente",
    "el perro del vecino ladró toda la noche y no pude dormir",
    "vamos a pedir una pizza grande con queso y champiñones",
    "no se te olvide apagar la luz antes de salir",
    "el tren llegó con diez minutos de retraso otra vez",
    "ya terminé la tarea de matemáticas y la de historia",
    "qué buena película, la quiero volver a ver con mi hermano",
    "tengo un problema con el internet, se cae cada rato",
    "voy a cambiar la configuración del juego para que corra mejor",
    "la abuela preparó unos tamales deliciosos para la fiesta",
    "pásame el control, que me toca jugar a mí",
    "el clima dice que va a llover durante todo el fin de semana",
    "acabo de ver un video muy gracioso de un gato",
    "tienes que doblar a la derecha y seguir derecho dos cuadras",
    "mi computadora hace un ruido raro cuando abro el navegador",
    "quiero aprender a tocar la guitarra este año",
    "el café está muy caliente, espera un momento",
    "compré unos zapatos nuevos pero me quedan un poco chicos",
    "la tienda cierra a las nueve y todavía tenemos tiempo",
    "esa canción me recuerda a las vacaciones del verano pasado",
    "dime qué hora es porque se me descompuso el reloj",
    "los niños están haciendo mucho ruido en el patio",
    "vamos a la playa el sábado si no hay tanto tráfico",
    "el servidor se reinició solo y perdí mi progreso",
    "me duele un poco la cabeza, creo que dormí mal",
    "en la ensalada le puse tomate, cebolla y aguacate",
    "oye papá, ¿me prestas el coche esta noche?",
    "oye papá, ven a ver lo que encontré",
    "oye Pablo, ¿ya llegaste a la oficina?",
    "oye Sara, no encuentro mi cargador",
    "la sopa está muy buena, ¿le pusiste mucha sal?",
    "me puse a cocinar una sopa de fideos para la comida",
    "el saco de papas pesa más de veinte kilos",
    "me compré un saco nuevo para la boda de mi prima",
    "los zapatos están junto a la puerta de la entrada",
    "voy a comprar un sapote en el mercado de la esquina",
    "el zapato derecho me aprieta en el talón",
    "la sopa de tortilla es mi favorita en invierno",
    "el soporte de la pantalla se rompió ayer",
    "la tarea de ciencias es sobre los animales del bosque",
    "la rana saltó al estanque cuando pasamos por ahí",
    "hay que sacar la basura antes de que pase el camión",
    "saca la cuenta de lo que debemos y lo dividimos",
    "esta noche cenamos en casa de mis tíos",
    "alguien tocó el timbre, voy a ver quién es",
    "el árbol de mango del jardín ya tiene frutos",
    "no entiendo por qué se cierra la aplicación sola",
    "cuéntame cómo te fue en el examen de ayer",
    "las vacaciones de invierno empiezan la próxima semana",
    "me encanta el olor de la lluvia sobre la tierra",
    "ponme una alarma para las siete de la mañana",
    "ese jefe del juego es muy difícil, llevo veinte intentos",
    "el stream de anoche estuvo genial, gracias a todos por venir",
]

DIFICILES = [
    "oye papá", "oye papa", "oye Pepe", "oye Pablo", "oye Sara", "oye Paco",
    "oye mamá", "oye chato", "oye pato", "oye gato", "oye sapa", "oye zapo",
    "sopa", "la sopa", "zapato", "los zapatos", "saco", "el saco", "sapote",
    "sepo", "sipo", "sapa", "sabo", "capo", "papo", "sacó", "sopapo", "soplo",
    "oye sopa", "oye saco", "oye zapato", "oye sapote", "oye soplo", "oye paco",
    "hoy sopa", "oye, ¿qué pasó?", "oye, espera", "oye, mira", "oye amigo",
    "sapiencia", "sapiente", "zapatero", "sacapuntas", "sopa de pollo",
]

PROHIBIDA = re.compile(r"\bsapos?\b|\bsapitos?\b", re.I)


def descargar():
    VOCES_DIR.mkdir(exist_ok=True)
    rutas = []
    for v in VOCES:
        for ext in (".onnx", ".onnx.json"):
            p = hf_hub_download("rhasspy/piper-voices", v + ext, local_dir=str(VOCES_DIR))
        rutas.append(Path(VOCES_DIR / (v + ".onnx")))
    return rutas


class Banco:
    def __init__(self, rutas):
        self.voces = []
        for r in rutas:
            voz = PiperVoice.load(str(r))
            ns = voz.config.num_speakers
            nombre = r.stem
            for s in range(max(ns, 1)):
                self.voces.append((nombre, s if ns > 1 else None, voz))

    def sintetizar(self, idx, texto, length, ns, nw):
        nombre, spk, voz = self.voces[idx]
        cfg = SynthesisConfig(speaker_id=spk, length_scale=length, noise_scale=ns, noise_w_scale=nw)
        partes = [c.audio_float_array for c in voz.synthesize(texto, cfg)]
        sr = voz.config.sample_rate
        x = np.concatenate(partes).astype(np.float32)
        if sr != SR:
            g = gcd(sr, SR)
            x = resample_poly(x, SR // g, sr // g).astype(np.float32)
        return x


def recortar(x, db=-40.0, margen=0.02):
    pico = np.max(np.abs(x)) + 1e-9
    umbral = pico * 10 ** (db / 20)
    idx = np.where(np.abs(x) > umbral)[0]
    if len(idx) == 0:
        return x
    m = int(margen * SR)
    return x[max(idx[0] - m, 0): idx[-1] + m]


def rms(x):
    return float(np.sqrt(np.mean(x ** 2) + 1e-12))


def guardar(ruta, x):
    x = np.clip(x, -1.0, 1.0)
    sf.write(str(ruta), (x * 32767).astype(np.int16), SR, subtype="PCM_16")


def normalizar(x, pico=0.7):
    return x / (np.max(np.abs(x)) + 1e-9) * pico


def ajustar(x, n):
    if len(x) >= n:
        return x[:n]
    return np.pad(x, (0, n - len(x)))


def ruido_color(n, beta, rng):
    b = rng.standard_normal(n)
    f = np.fft.rfft(b)
    k = np.arange(len(f), dtype=np.float64)
    k[0] = 1
    f = f / (k ** (beta / 2))
    y = np.fft.irfft(f, n)
    return normalizar(y, 0.5).astype(np.float32)


def poner(y, s, p):
    p = int(p)
    m = min(len(s), len(y) - p)
    if m > 0:
        y[p:p + m] += s[:m]


def adsr(n, a=0.01, d=0.1, s=0.6, r=0.2):
    na, nd, nr = int(a * SR), int(d * SR), int(r * SR)
    ns = max(n - na - nd - nr, 0)
    env = np.concatenate([
        np.linspace(0, 1, na, endpoint=False),
        np.linspace(1, s, nd, endpoint=False),
        np.full(ns, s),
        np.linspace(s, 0, nr),
    ])
    return ajustar(env, n)


def nota(f, dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    arm = rng.uniform(0.2, 0.6)
    y = np.sin(2 * math.pi * f * t) + arm * np.sin(2 * math.pi * 2 * f * t) + arm * 0.5 * np.sin(2 * math.pi * 3 * f * t)
    return y * adsr(n)


def bombo(rng):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f = 50 + 100 * np.exp(-t * 30)
    return np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 14)


def hat(rng):
    n = int(0.06 * SR)
    t = np.arange(n) / SR
    sos = butter(4, 6000, "hp", fs=SR, output="sos")
    return sosfilt(sos, rng.standard_normal(n)) * np.exp(-t * 60) * 0.4


def tambor(rng):
    n = int(0.15 * SR)
    t = np.arange(n) / SR
    return (rng.standard_normal(n) * 0.5 + np.sin(2 * math.pi * 180 * t)) * np.exp(-t * 25) * 0.6


def musica(dur, rng):
    n = int(dur * SR)
    y = np.zeros(n + 2 * SR)
    bpm = rng.uniform(70, 150)
    beat = 60 / bpm
    raiz = rng.choice([110.0, 123.47, 130.81, 146.83, 164.81, 174.61, 196.0])
    menor = rng.random() < 0.5
    terc = 3 if menor else 4
    prog = [0, 5, 3, 7] if rng.random() < 0.5 else [0, 3, 5, 4]
    esc = [0, 2, 3 if menor else 4, 5, 7, 8 if menor else 9, 10 if menor else 11]
    arpegio = rng.random() < 0.6
    percusion = rng.random() < 0.75
    nb = int(dur / beat) + 4
    for b in range(nb):
        t0 = int(b * beat * SR)
        comp = b // 4
        grado = prog[comp % 4]
        base = raiz * 2 ** (grado / 12)
        acorde = [base, base * 2 ** (terc / 12), base * 2 ** (7 / 12)]
        if b % 4 == 0:
            for fr in acorde:
                s = nota(fr, beat * 4, rng) * 0.25
                poner(y, s, t0)
        if arpegio:
            for sub in range(2):
                fr = acorde[(b * 2 + sub) % 3] * 2
                s = nota(fr, beat / 2, rng) * 0.3
                p = t0 + int(sub * beat / 2 * SR)
                poner(y, s, p)
        if rng.random() < 0.3:
            fr = raiz * 4 * 2 ** (rng.choice(esc) / 12)
            s = nota(fr, beat, rng) * 0.2
            poner(y, s, t0)
        if percusion:
            if b % 2 == 0:
                s = bombo(rng) * 0.8
                poner(y, s, t0)
            if b % 4 in (1, 3):
                s = tambor(rng) * 0.6
                poner(y, s, t0)
            for sub in range(2):
                s = hat(rng)
                p = t0 + int(sub * beat / 2 * SR)
                poner(y, s, p)
    return normalizar(y[:n], 0.6).astype(np.float32)


def explosion(rng):
    dur = rng.uniform(0.8, 2.5)
    n = int(dur * SR)
    t = np.arange(n) / SR
    r = ruido_color(n, 2.0, rng) * np.exp(-t * rng.uniform(2, 5))
    sos = butter(2, rng.uniform(300, 1500), "lp", fs=SR, output="sos")
    r = sosfilt(sos, r + rng.standard_normal(n) * 0.2 * np.exp(-t * 8))
    f = 40 + 60 * np.exp(-t * 8)
    r += np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 4)
    return r


def paso(rng):
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    sos = butter(2, rng.uniform(400, 1200), "lp", fs=SR, output="sos")
    return sosfilt(sos, rng.standard_normal(n)) * np.exp(-t * 35)


def disparo(rng):
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    return rng.standard_normal(n) * np.exp(-t * 25)


def juego(dur, rng):
    n = int(dur * SR)
    y = ruido_color(n, rng.choice([1.0, 2.0]), rng) * rng.uniform(0.05, 0.3)
    for _ in range(rng.integers(1, 5)):
        e = explosion(rng) * rng.uniform(0.4, 1.0)
        p = rng.integers(0, n - 1)
        poner(y, e, p)
    if rng.random() < 0.7:
        per = rng.uniform(0.35, 0.7)
        p = rng.uniform(0, 1)
        while p < dur:
            s = paso(rng) * rng.uniform(0.3, 0.7)
            i = int(p * SR)
            poner(y, s, i)
            p += per
    if rng.random() < 0.5:
        p = rng.uniform(0, 3)
        while p < dur:
            s = disparo(rng) * rng.uniform(0.3, 0.6)
            i = int(p * SR)
            poner(y, s, i)
            p += rng.uniform(0.08, 0.3)
    return normalizar(y, 0.6).astype(np.float32)


def rir_sintetica(rt60, rng):
    n = int(rt60 * SR * 1.2)
    t = np.arange(n) / SR
    h = rng.standard_normal(n) * np.exp(-6.9 * t / rt60)
    h[0] = 1.0 + abs(h[0])
    return (h / np.sqrt(np.sum(h ** 2))).astype(np.float32)


def mezclar_ruido(x, ruido, snr, rng):
    seg = tomar_segmento(ruido, len(x), rng)
    ra = rms(x)
    rb = rms(seg)
    seg = seg * (ra / rb) / (10 ** (snr / 20))
    return x + seg


def tomar_segmento(ruido, n, rng):
    if len(ruido) <= n:
        return np.resize(ruido, n)
    p = rng.integers(0, len(ruido) - n)
    return ruido[p:p + n]


def hablar_largo(banco, dur, rng, py):
    trozos = []
    total = 0
    while total < dur * SR:
        frase = py.choice(FRASES)
        assert not PROHIBIDA.search(frase)
        idx = py.randrange(len(banco.voces))
        x = banco.sintetizar(idx, frase, py.uniform(0.85, 1.15), py.uniform(0.5, 0.9), py.uniform(0.5, 0.95))
        x = recortar(x)
        pausa = np.zeros(int(py.uniform(0.15, 0.7) * SR), dtype=np.float32)
        trozos += [x, pausa]
        total += len(x) + len(pausa)
    return normalizar(np.concatenate(trozos)[: int(dur * SR)], 0.7)


def ffmpeg_clip(origen, inicio, dur, destino):
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{inicio:.2f}", "-t", f"{dur}", "-i", str(origen),
           "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", str(destino)]
    return subprocess.run(cmd, capture_output=True, creationflags=NOWIN).returncode == 0


def duracion_archivo(origen):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(origen)]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NOWIN)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def musica_real(carpeta, py, max_s=600, clip=10):
    archivos = [p for p in MUSICA.rglob("*") if p.suffix.lower() in (".mp3", ".wav")] if MUSICA.exists() else []
    py.shuffle(archivos)
    hechos = 0
    for a in archivos:
        if hechos * clip >= max_s:
            break
        d = duracion_archivo(a)
        if d < clip + 20:
            continue
        ini = py.uniform(10, d - clip - 5)
        destino = carpeta / f"musica_real_{hechos:03d}.wav"
        if ffmpeg_clip(a, ini, clip, destino):
            hechos += 1
    return hechos


def main():
    seed = 1234
    rng = np.random.default_rng(seed)
    py = random.Random(seed)
    for sub in ("positivos", "negativos", "dificiles"):
        d = DESTINO / sub
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*.wav"):
            if not f.name.startswith("habla_"):
                f.unlink()
    rutas = descargar()
    banco = Banco(rutas)
    print("voces:", [(n, s) for n, s, _ in banco.voces], flush=True)

    neg = DESTINO / "negativos"
    pool = []
    conteo = {"habla": 50, "musica": 30, "juego": 40, "mezcla": 30}
    for i in range(conteo["habla"]):
        ruta = neg / f"habla_{i:03d}.wav"
        if ruta.exists():
            x = sf.read(str(ruta), dtype="float32")[0]
        else:
            x = hablar_largo(banco, 10, rng, py)
            guardar(ruta, x)
        pool.append(x)
    print("habla ok", flush=True)
    for i in range(conteo["musica"]):
        x = musica(10, rng)
        guardar(neg / f"musica_{i:03d}.wav", x)
        pool.append(x)
    for i in range(conteo["juego"]):
        x = juego(10, rng)
        guardar(neg / f"juego_{i:03d}.wav", x)
        pool.append(x)
    for i in range(conteo["mezcla"]):
        h = hablar_largo(banco, 10, rng, py)
        m = musica(10, rng) if i % 2 == 0 else juego(10, rng)
        x = mezclar_ruido(h, m, py.uniform(0, 12), rng)
        guardar(neg / f"mezcla_{i:03d}.wav", normalizar(x, 0.8))
    print("sintetico ok", flush=True)
    reales = musica_real(neg, py)
    print("musica real:", reales, flush=True)

    pos = DESTINO / "positivos"
    filas = []
    frases = list(POS)
    pesos = [POS[f][0] for f in frases]
    for i in range(N_POS):
        frase = py.choices(frases, pesos)[0]
        texto = py.choice(POS[frase][1])
        idx = i % len(banco.voces)
        length = py.uniform(0.77, 1.25)
        x = banco.sintetizar(idx, texto, length, py.uniform(0.4, 1.0), py.uniform(0.4, 1.0))
        x = recortar(x)
        rt = ""
        if py.random() < 0.5:
            rt = round(py.uniform(0.2, 0.8), 2)
            x = fftconvolve(x, rir_sintetica(rt, rng))[: len(x) + int(rt * SR * 0.3)].astype(np.float32)
        x = normalizar(x, 0.7)
        pre = int(py.uniform(0.2, 0.8) * SR)
        post = int(py.uniform(0.2, 0.8) * SR)
        x = np.pad(x, (pre, post))
        snr = ""
        if py.random() < 0.7:
            snr = round(py.uniform(5, 20), 1)
            x = mezclar_ruido(x, py.choice(pool), snr, rng)
        x = x * 10 ** (py.uniform(-12, 3) / 20)
        nombre = f"pos_{i:04d}.wav"
        guardar(pos / nombre, x)
        n, s, _ = banco.voces[idx]
        filas.append([nombre, texto, n, "" if s is None else s, round(length, 3), snr, rt])
        if i % 100 == 0:
            print("pos", i, flush=True)
    with open(DESTINO / "manifest.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["archivo", "frase", "voz", "speaker", "velocidad", "snr", "rir"])
        w.writerows(filas)

    dif = DESTINO / "dificiles"
    for i in range(100):
        texto = DIFICILES[i % len(DIFICILES)]
        assert not PROHIBIDA.search(texto)
        idx = py.randrange(len(banco.voces))
        x = banco.sintetizar(idx, texto, py.uniform(0.77, 1.25), py.uniform(0.4, 1.0), py.uniform(0.4, 1.0))
        x = normalizar(recortar(x), 0.7)
        x = np.pad(x, (int(py.uniform(0.2, 0.8) * SR), int(py.uniform(0.2, 0.8) * SR)))
        if py.random() < 0.5:
            x = mezclar_ruido(x, py.choice(pool), py.uniform(5, 20), rng)
        x = x * 10 ** (py.uniform(-12, 3) / 20)
        guardar(dif / f"dif_{i:03d}.wav", x)
    print("dificiles ok", flush=True)

    (DESTINO / ".gitignore").write_text("*.wav\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
