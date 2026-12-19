import csv
import random
import sys

import numpy as np
import soundfile as sf

import generar as g

N = 720
SEMILLA = 777

PALABRAS = """papá mamá Paco vato wey sopa salsa sala zapato capo campo santo saco paso
papa mama pato gato chato Pepe Pablo Sara Pedro Pancho Paola Pati Poncho Beto Memo Nacho Lalo Chuy Toño Checo Rafa Luis Juan Ana Eva Rosa Luna
tapo tampoco sapa sepo sipo sabo papo sopapo soplo sapote zapatero sacapuntas
hijo hija abuelo abuela tío tía primo prima hermano hermana amigo amiga jefe jefa doctor doctora maestro maestra compadre comadre
carnal bro güey cuate chavo chava morro morra viejo vieja
cielo mundo mono mapa taza tapa tarro tapón sapiencia saldo salto santa sano sabio sabor saber
sábado domingo lunes martes miércoles jueves viernes
sofá silla mesa puerta ventana coche carro moto bici camión
pasó pasa pesa peso pozo poso pozo paz pan pasta pastel pavo pavo pelo perro lobo loro oso
hoy ya mira espera espérame escucha ven vente ándale órale
casa cosa caso cerro cero cepo copo coco loco poco toco
jarvis robot compu pantalla teléfono celular cargador control
tapete tomate topo toro tuco tipo tubo
sopor sapiente zopenco zapata zampa sampa sampo zumo
cómo dónde cuándo qué quién
clase tarea examen lápiz libro
flaco gordo chaparro güero prieto
Santiago Sofía Sergio Sandra Samuel Saúl Sapira Zacarías Zoe
ratón teclado monitor mouse
caballo sapiens soga sopera sopero sapero
""".split()

PALABRAS = sorted(set(w for w in PALABRAS if not g.PROHIBIDA.search(w)))

SAPO_SIN_OYE = [
    "el sapo salta en el estanque", "vi un sapo verde en el jardín", "mi hermano encontró un sapo",
    "el sapo croa cuando llueve", "ese sapo es enorme", "había un sapo debajo de la piedra",
    "los sapos salen de noche", "el sapo se comió una mosca", "la rana y el sapo son parientes",
    "un sapo cruzó el camino", "dibujé un sapo para la tarea", "el cuento del sapo y la princesa",
    "qué feo está ese sapo", "el sapo es un anfibio", "me asustó un sapo en el baño",
    "el sapo está en la maceta", "tenemos un sapo en el patio", "el sapo brinca muy alto",
    "ayer capturamos un sapo", "ese sapo me mira raro", "hay un sapo en la alberca",
    "un sapo gigante vive en el río", "dile al sapo que se vaya", "el sapo de la fábula",
    "el sapito croaba toda la noche", "los sapitos nacen en el agua", "un sapito verde saltó",
    "joya sapo", "joya sapo verde", "toya sapo", "hoya sapo", "boya sapo", "doy sapo", "hoy sapo",
    "soy sapo", "ese es un sapo", "este sapo es mío", "mira, un sapo", "mira el sapo",
    "no vi al sapo", "ese pobre sapo", "el sapo y yo", "como un sapo", "sapo verde", "sapo de pantano",
    "sapo gigante", "un sapo cualquiera", "qué sapo tan grande", "la piel del sapo",
]

OYE_SIN_SAPO = [
    "oye", "oye, ¿qué haces?", "oye, ¿me ayudas?", "oye, ven acá", "oye, no me dijiste",
    "oye, ¿ya comiste?", "oye, escucha esto", "oye, dame eso", "oye, ¿a dónde vas?",
    "oye, qué buena canción", "oye, apaga la luz", "oye, ¿tú sabes qué hora es?",
    "oye, préstame tu lápiz", "oye, cállate", "oye, ya vámonos", "oye eso no se hace",
    "oye tú, el de atrás", "oye, no te olvides del pan", "oye, abre la puerta",
    "oye, mira nada más", "oye, cuéntame todo", "oye, no manches", "oye, ¿en serio?",
    "oye, tengo una duda", "oye, se me hace tarde", "oye bien lo que te digo",
    "oye, otra vez", "oye, espérame tantito", "oye, ¿cuánto cuesta?", "oye, ¿estás ahí?",
    "oye, ¿quién es?", "oye, ¿lo escuchaste?", "oye, ya llegué",
    "hey, oye", "ey, oye", "oiga", "oigan todos", "oye eso suena raro", "oye, atiende",
]

PARECIDAS = [
    "ya pasó", "ya pasó todo", "hoy es sábado", "hoy es sábado por la tarde", "ese es un zapo", "oye, ya pasó",
    "no lo sé", "ya lo sé", "oye saco", "hoy sopa", "oye, hoy es sábado", "ay sapa", 
    "oye zapo", "oye sapa", "oye sampo", "oye capo", "oye tapo", "oye sabo",
    "ahora sí", "ya sé qué hacer", "pásame la sopa", "qué sabroso está", "voy a la tienda",
    "ya me voy a dormir", "está muy sabroso el caldo", "ese chavo es muy payaso",
    "ya pasó la hora", "el pasto está mojado", "pasó el camión", "cierra la puerta", "tengo sueño",
    "la sopa está fría", "dame el zapato", "oye, ¿ya pasó el camión?", "oye, ¿ya pasó?",
    "oye socio", "oye sapiencia", "oye sopapo", "oye, sal de ahí", "oye salsa",
]


def textos(py):
    out = []
    for w in PALABRAS:
        out.append(("oye " + w, "oye"))
    for _ in range(max(0, 380 - len(out))):
        out.append(("oye " + py.choice(PALABRAS), "oye"))
    for t in SAPO_SIN_OYE:
        out.append((t, "sapo"))
    for t in OYE_SIN_SAPO:
        out.append((t, "oye_solo"))
    for t in PARECIDAS:
        out.append((t, "parecida"))
    while len(out) < N:
        w = py.choice(PALABRAS)
        t = py.choice(["oye, " + w, "oye " + w + ".", "¡oye " + w + "!", "oye " + w + ", ven"])
        out.append((t, "oye"))
    return out[:N]


def main():
    rng = np.random.default_rng(SEMILLA)
    py = random.Random(SEMILLA)
    destino = g.DESTINO / "dificiles2"
    destino.mkdir(parents=True, exist_ok=True)
    banco = g.Banco(g.descargar())
    print("voces", len(banco.voces), "palabras", len(PALABRAS), flush=True)
    pool = []
    for f in sorted((g.DESTINO / "negativos").glob("*.wav"))[::4]:
        pool.append(sf.read(str(f), dtype="float32")[0])
    items = textos(py)
    py.shuffle(items)
    filas = []
    for i, (texto, tipo) in enumerate(items):
        assert not g.PROHIBIDA.search(texto) or tipo == "sapo" or tipo == "parecida" or tipo == "oye"
        assert not g.re.search(r"\boye,? sapos?\b|\boye,? sapitos?\b", texto.lower())
        idx = i % len(banco.voces)
        x = banco.sintetizar(idx, texto, py.uniform(0.77, 1.25), py.uniform(0.4, 1.0), py.uniform(0.4, 1.0))
        x = g.normalizar(g.recortar(x), 0.7)
        rt = ""
        if py.random() < 0.3:
            rt = round(py.uniform(0.2, 0.8), 2)
            x = g.fftconvolve(x, g.rir_sintetica(rt, rng))[: len(x) + int(rt * g.SR * 0.3)].astype(np.float32)
            x = g.normalizar(x, 0.7)
        x = np.pad(x, (int(py.uniform(0.2, 0.8) * g.SR), int(py.uniform(0.2, 0.8) * g.SR)))
        snr = ""
        if py.random() < 0.6:
            snr = round(py.uniform(5, 20), 1)
            x = g.mezclar_ruido(x, py.choice(pool), snr, rng)
        x = x * 10 ** (py.uniform(-12, 3) / 20)
        nombre = f"dif2_{i:04d}.wav"
        g.guardar(destino / nombre, x)
        n, s, _ = banco.voces[idx]
        filas.append([nombre, texto, tipo, n, "" if s is None else s, snr, rt])
        if i % 100 == 0:
            print(i, flush=True)
    with open(destino.parent / "manifest_dificiles2.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["archivo", "frase", "tipo", "voz", "speaker", "snr", "rir"])
        w.writerows(filas)
    print("listo", len(filas))


if __name__ == "__main__":
    sys.exit(main())
