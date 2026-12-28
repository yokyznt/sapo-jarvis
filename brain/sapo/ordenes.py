import difflib
import re
import time
import unicodedata

import numpy as np

from .intents import YOKISFY

CONFIRMA = frozenset({"sistema.apagar", "sistema.reiniciar", "archivos.borrar", "archivos.mover", "archivos.renombrar", "whatsapp.enviar", "discord.enviar", "redes.enviar", "instalar"})
LIBRES = frozenset({"whatsapp.enviar", "discord.enviar", "redes.enviar", "hermes.escribir", "notas.crear", "recordatorios.crear", "memoria.guardar", "memoria.buscar", "web.buscar", "archivos.buscar", "pantalla.tarea", "calcular", "memoria.olvidar"})


class Plan(dict):
    @property
    def herramienta(self):
        return self["herramienta"]

    @property
    def args(self):
        return self["args"]

    @property
    def pasos(self):
        if self["herramienta"] == "plan":
            return self["args"]["pasos"]
        return [{"herramienta": self["herramienta"], "args": self["args"]}]

    @property
    def needs_llm(self):
        return bool(self.get("needs_llm"))

    @property
    def confirmar(self):
        return bool(self.get("confirmar"))

    @property
    def capa(self):
        return self.get("capa", "")

    @property
    def confianza(self):
        return float(self.get("confianza", 0.0))


NUMEROS = {
    "cero": 0, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
    "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintidos": 22, "veintitres": 23,
    "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100,
}
TOKEN = re.compile(r"[,;]|[^\s,;:!?¿¡\"“”«»()\[\]]+")
RELLENO_1 = {"oye", "ey", "hey", "sapo", "sapito", "orale", "andale", "ahorita", "porfa", "porfis", "plis", "bueno", "oiga", "chale", "pues", "este", "ya", "va", "ahora", "y", "entonces", "eh", "mira", "fijate"}
RELLENO_2 = {("por", "favor"), ("a", "ver"), ("ya", "estuvo"), ("no", "manches"), ("no", "mames"), ("oye", "sapo")}
RELLENO_FIN = {"sapo", "sapito", "porfa", "porfis", "plis", "please"}
SEPARADORES = {",", ";", "y", "luego", "despues", "tambien", "ademas"}


def plano(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9.%+*/]", "", t).strip(".")


def limpio(t: str) -> str:
    t = unicodedata.normalize("NFC", t.lower())
    return re.sub(r"^[^\w]+|[^\w%]+$", "", t)


def tokens(texto: str):
    n, o = [], []
    for t in TOKEN.findall(texto or ""):
        if t in ",;":
            n.append(","), o.append(",")
            continue
        a = plano(t)
        if not a:
            continue
        if a in NUMEROS:
            a = str(NUMEROS[a])
        n.append(a), o.append(limpio(t))
    i = 0
    while i + 2 < len(n):
        if n[i].isdigit() and n[i + 1] == "y" and n[i + 2].isdigit() and int(n[i]) % 10 == 0 and 20 <= int(n[i]) <= 90 and 0 < int(n[i + 2]) < 10:
            n[i : i + 3] = [str(int(n[i]) + int(n[i + 2]))]
            o[i : i + 3] = [" ".join(o[i : i + 3])]
        i += 1
    return n, o


class Frase:
    def __init__(self, n, o):
        self.n, self.o = list(n), list(o)
        self.s = " ".join(self.n)

    def __bool__(self):
        return bool(self.n)

    def idx(self, a):
        return len(self.s[:a].split())

    def orig(self, a=0, b=None):
        b = len(self.s) if b is None else b
        return " ".join(self.o[self.idx(a) : self.idx(b)]).strip()

    def g(self, m, k=1):
        if m.group(k) is None:
            return ""
        return self.orig(*m.span(k))

    def sub(self, i, j=None):
        return Frase(self.n[i:j], self.o[i:j])

    def sin(self, a, b):
        i, j = self.idx(a), self.idx(b)
        return Frase(self.n[:i] + self.n[j:], self.o[:i] + self.o[j:])


def quitar_relleno(f: Frase) -> Frase:
    n, o = f.n, f.o
    cambio = True
    while cambio and n:
        cambio = False
        if len(n) > 1 and (n[0], n[1]) in RELLENO_2 and not (n[0] == "ya" and n[1] == "no"):
            n, o, cambio = n[2:], o[2:], True
        elif n[0] in RELLENO_1 and not (n[0] == "ya" and len(n) > 1 and n[1] == "no"):
            if n[0] == "este" and len(n) > 1 and n[1] in ("archivo", "pagina", "video"):
                break
            n, o, cambio = n[1:], o[1:], True
    while n and (n[-1] in RELLENO_FIN or tuple(n[-2:]) == ("por", "favor")):
        k = 2 if tuple(n[-2:]) == ("por", "favor") else 1
        n, o = n[:-k], o[:-k]
    return Frase(n, o)


ART = re.compile(r"^(?:el|la|los|las|un|una|unos|unas|mi|mis|tu|tus|al|del|lo)(?:\s+|$)")


def sin_art(t: str) -> str:
    t = t.strip()
    previo = None
    while previo != t:
        previo, t = t, ART.sub("", t).strip()
    return t


def paso(h, **args):
    return {"herramienta": h, "args": {k: v for k, v in args.items() if v is not None and v != ""}}


def pronombre(verbo: str) -> bool:
    return bool(re.search(r"(?:lo|la|los|las)$", verbo)) and verbo not in ("pausa", "sola", "hola")


APPS = [
    "bloc de notas", "explorador de archivos", "visual studio code", "google chrome", "epic games", "league of legends",
    "configuracion", "calculadora", "powerpoint", "photoshop", "premiere", "explorador", "whatsapp", "telegram", "spotify",
    "discord", "chrome", "firefox", "edge", "opera", "brave", "steam", "obs", "word", "excel", "notepad", "paint", "vscode",
    "terminal", "powershell", "cmd", "outlook", "teams", "zoom", "vlc", "minecraft", "roblox", "fortnite", "valorant",
    "godot", "blender", "unity", "notion", "slack", "yokisfy", "camara", "correo", "navegador", "medal", "capcut", "canva",
    "juego", "ajustes", "fotos", "reloj", "hermes", "kyzwheel", "yoklyn", "yokeyz", "khess",
]
SITIOS = {
    "youtube": "youtube.com", "twitch": "twitch.tv", "github": "github.com", "google": "google.com", "gmail": "gmail.com",
    "facebook": "facebook.com", "instagram": "instagram.com", "tiktok": "tiktok.com", "twitter": "x.com", "netflix": "netflix.com",
    "wikipedia": "wikipedia.org", "reddit": "reddit.com", "amazon": "amazon.com.mx", "mercado libre": "mercadolibre.com.mx",
    "chatgpt": "chatgpt.com", "gemini": "gemini.google.com", "classroom": "classroom.google.com", "drive": "drive.google.com",
    "google drive": "drive.google.com", "maps": "maps.google.com", "google maps": "maps.google.com", "pinterest": "pinterest.com",
    "linkedin": "linkedin.com", "kick": "kick.com", "disney plus": "disneyplus.com", "prime video": "primevideo.com",
    "youtube music": "music.youtube.com", "hbo": "max.com", "crunchyroll": "crunchyroll.com",
}
CARPETAS = {"descargas", "documentos", "escritorio", "imagenes", "videos", "downloads", "documents", "desktop", "onedrive"}
NAVEGADORES = ["chrome", "edge", "firefox", "opera", "brave"]
VERBOS_FUERTES = {
    "pon", "ponme", "ponle", "abre", "abreme", "cierra", "bajale", "subele", "baja", "sube", "busca", "buscame", "minimiza",
    "maximiza", "silencia", "bloquea", "apaga", "reinicia", "suspende", "graba", "recuerdame", "avisame", "anota", "reproduce",
    "pausa", "muestrame", "dile", "mandale", "toma", "guarda", "copia", "mueve", "borra", "lee", "leeme", "googlea",
}
VERBOS_TAREA = {
    "escribe", "escribeme", "suma", "resta", "dibuja", "pinta", "abre", "pon", "busca", "crea", "borra", "cambia", "selecciona",
    "guarda", "copia", "pega", "haz", "dale", "cierra", "mueve", "agrega", "quita", "inserta", "subraya", "entra", "presiona",
    "teclea", "llena", "activa", "desactiva", "da", "manda", "envia", "multiplica", "ordena", "marca", "click", "clic", "sube", "baja",
}


def cual_navegador(t: str) -> str:
    t = re.sub(r"^(?:el|la)?(?:navegador)?(?:de)?(?:google|microsoft)?", "", t)
    return next(iter(difflib.get_close_matches(t, NAVEGADORES, 1, 0.6)), "")


def sitio_en(t: str) -> tuple[str, str]:
    palabras = plano_frase(t).split()
    for i in range(len(palabras) - 1, 0, -1):
        cola = "".join(palabras[i:])
        url = sitio(sin_art(" ".join(palabras[:i]).removesuffix(" y"))) if cola.startswith("en") else ""
        navegador = cual_navegador(cola[2:]) if url else ""
        if navegador:
            return url, navegador
    return "", ""


def nombre_app(t: str) -> str:
    t = sin_art(t)
    t = re.sub(r"^(?:app|aplicacion|programa|ventana|juego)\s+(?:de|del)\s+", "", t)
    t = re.sub(r"^(?:la app|la aplicacion|el programa|la ventana)\s+(?:de |del )?", "", t)
    return sin_art(t)


CANCELAR = re.compile(r"^(?:cancela\w*|cancelar|ya no|no|nada|mejor no|olvidalo|olvidala|dejalo asi|dejalo|ahi muere|no hagas nada|no lo hagas|ya no lo hagas|alto|aborta)\b")
DESHACER = re.compile(r"^(?:deshaz\w*|deshacer|desase|regresalo como estaba|dejalo como estaba|control z|ctrl z)\b")


def r_cancelar(f, ctx):
    if DESHACER.search(f.s):
        return paso("deshacer")
    if CANCELAR.search(f.s) and len(f.n) <= 6 and not re.match(r"^no (?:el|la|los|las) otr", f.s):
        return paso("cancelar")
    return None


def r_correccion(f, ctx):
    if not re.match(r"^no (?:el|la|los|las) otr[oa]s?$", f.s):
        return None
    ultimo, ventana = ctx.get("ultimo"), ctx.get("ventana")
    if ventana and ultimo and ventana != ultimo:
        return {**paso("apps.cerrar", nombre=ultimo), "_llm": True}
    if ultimo in NAVEGADORES:
        otro = next(b for b in NAVEGADORES if b != ultimo and (ultimo != "chrome" or b == "edge"))
        return {**paso("apps.abrir", nombre=otro), "_llm": True}
    return None


HERMES_ESCRIBE = re.compile(r"^(?:dile|pidele|preguntale|mandale|encargale|pasale|escribele|avisale|manda|pregunta|pide)(?: a)? hermes(?: que| si| para que| de|:)? (.+)$")
HERMES_ESTADO = re.compile(r"\b(?:como va|como vas|ya acabo|ya termino|acabo|termino|que hace|que esta haciendo|estado|en que va|en que anda|sigue trabajando|avance|status|como anda)\b")


def r_hermes(f, ctx):
    if "hermes" not in f.n:
        return None
    m = HERMES_ESCRIBE.match(f.s)
    if m:
        return paso("hermes.escribir", texto=f.g(m))
    if HERMES_ESTADO.search(f.s):
        return paso("hermes.estado")
    m = re.match(r"^hermes (.+)$", f.s)
    if m:
        return paso("hermes.escribir", texto=f.g(m))
    return None


CANALES = r"whatsapp|whats|wa|discord|telegram|instagram|insta|ig|messenger|facebook|face|twitter"
RED = {"whats": "whatsapp", "wa": "whatsapp", "insta": "instagram", "ig": "instagram", "facebook": "messenger", "face": "messenger", "twitter": "x"}
MSG_VERBO = re.compile(rf"^(?:mandale|manda|mandar|mandales|enviale|envia|enviar|dile|diles|avisale|avisales|escribele|escribe|textea|textealea)\b(?: (?:(?:un|una) )?(?P<que>whatsapp|whats|mensaje|mensajito|msj|msg|wa|discord|dm|texto))?(?: (?:de|por) (?P<por>{CANALES}))?(?= |$)")
MSG_CANAL = re.compile(rf"\b(?P<prep>por|en|al|via) (?:el )?(?P<red>{CANALES})\b")
MSG_ANTES = re.compile(rf"^(?:por|en) (?:el )?(?P<red>{CANALES}) (?=(?:mandale|manda|mandales|enviale|envia|dile|avisale|escribele) )")
MSG_QUE = re.compile(r"\b(?:que|q|diciendo que|diciendole que|diciendo|:)\b")


def r_mensaje(f, ctx):
    canal = ""
    antes = MSG_ANTES.match(f.s)
    if antes:
        canal, f = antes.group("red"), f.sin(*antes.span())
    m = MSG_VERBO.match(f.s)
    if not m:
        return None
    verbo = f.n[0]
    canal = canal or m.group("por") or (m.group("que") if m.group("que") in ("whatsapp", "whats", "wa", "discord") else "")
    resto = f.sin(0, m.end())
    c = MSG_CANAL.search(resto.s)
    q = MSG_QUE.search(resto.s)
    if c and (RED.get(c.group("red"), c.group("red")) in ("whatsapp", "discord") or not q or c.start() < q.start() or c.group("prep") in ("por", "via")):
        canal = canal or c.group("red")
        resto = resto.sin(*c.span())
    canal = RED.get(canal, canal) or ("discord" if "discord" in f.n else "")
    s = resto.s
    if not s and canal:
        return paso("redes.enviar", red=canal, contacto="", texto="")
    if not s.startswith("a ") and not (verbo in ("dile", "mandale", "escribele", "avisale", "enviale") and s):
        return None
    if verbo == "escribe" and not s.startswith("a "):
        return None
    if s.startswith("a "):
        resto = resto.sub(1)
        s = resto.s
    q = MSG_QUE.search(s)
    if q and q.start() > 0:
        contacto, texto = resto.orig(0, q.start()), resto.orig(q.end())
    else:
        k = 2 if resto.n and resto.n[0] in ("la", "el", "mi", "al", "los", "las") else 1
        contacto, texto = " ".join(resto.o[:k]), " ".join(resto.o[k:])
    contacto = re.sub(r"^(?:al|a)\s+", "", contacto).strip()
    if not contacto:
        return None
    if canal == "discord":
        out = paso("discord.enviar", destino=contacto, texto=texto)
    elif canal and canal != "whatsapp":
        out = paso("redes.enviar", red=canal, contacto=contacto, texto=texto)
    else:
        out = paso("whatsapp.enviar", contacto=contacto, texto=texto)
    if not texto:
        out["_llm"] = True
    return out


DIAS = r"lunes|martes|miercoles|jueves|viernes|sabado|domingo"
HORA = r"a las? \d+(?:[:.]\d+)?(?: y (?:media|cuarto|\d+))?(?: (?:de la (?:manana|tarde|noche)|am|pm|en punto))?"
RELATIVO = r"en (?:un|una|unos|unas|\d+|media|medio|un par de)(?: \d+)? ?(?:segundos?|minutos?|mins?|horas?|dias?|semanas?|rato|ratito)(?: y media)?"
DIA = rf"(?:pasado manana|manana|hoy|esta (?:noche|tarde|manana)|el (?:{DIAS})|en la (?:noche|tarde|manana))(?: (?:{HORA}|en la (?:manana|tarde|noche)|temprano|en la noche))?"
CUANDO = re.compile(rf"\b(?:{RELATIVO}|{DIA}|{HORA}|al rato|al ratito|mas tarde)\b")
REC_LISTA = re.compile(r"\b(?:que|cuales|mis|ver|lista de|dime|ensename|tengo)\b.*\b(?:recordatorios|alarmas)\b|\brecordatorios tengo\b|\bque tengo pendiente\b")
REC_VERBO = re.compile(r"^(?:recuerdame|me recuerdas|me recuerdes|recordarme|avisame|ponme un recordatorio|pon un recordatorio|crea un recordatorio|creame un recordatorio|ponme una alarma|pon una alarma|ponme alarma|despiertame|hazme acordar|no me dejes olvidar|recordatorio|alarma)\b(?: (?:de|para))?")


def r_recordatorio(f, ctx):
    if REC_LISTA.search(f.s):
        return paso("recordatorios.listar")
    c = CUANDO.search(f.s)
    g = f
    if c:
        cuando = f.orig(*c.span())
        g = f.sin(*c.span())
    else:
        cuando = ""
    m = REC_VERBO.match(g.s)
    if not m:
        return None
    texto_f = g.sin(0, m.end())
    while texto_f.n and texto_f.n[0] in ("que", "de", "para", "a"):
        texto_f = texto_f.sub(1)
    texto = texto_f.orig()
    if not texto:
        texto = "avisar" if f.n[0] == "avisame" else "recordatorio"
    out = paso("recordatorios.crear", texto=texto, cuando=cuando)
    if not cuando:
        out["_llm"] = True
    return out


MEM_GUARDA = re.compile(r"^(?:acuerdate|acuerdese|recuerda|recuerde|memoriza|guarda en (?:tu )?memoria|apunta en tu memoria|no se te olvide|no olvides|ten en cuenta|aprendete)(?: de)?(?: que)? (.+)$")
MEM_OLVIDA = re.compile(r"^(?:olvida|olvidate|borra de tu memoria|ya no te acuerdes|deja de recordar)(?: de)?(?: lo de| eso de| lo que te dije de| todo lo de| que| lo que sabes de)? (.+)$")
MEM_BUSCA = re.compile(r"^(?:que te dije|que sabes|te acuerdas|donde deje|donde puse|donde quedo|donde quedaron|cual es mi|cuales son mis|como se llama mi|cuando es (?:el )?(?:cumpleanos|cumple)|que recuerdas|que te conte)\b")


def r_memoria(f, ctx):
    m = MEM_GUARDA.match(f.s)
    if m:
        return paso("memoria.guardar", texto=f.g(m))
    m = MEM_OLVIDA.match(f.s)
    if m:
        return paso("memoria.olvidar", tema=sin_art(f.g(m)))
    if MEM_BUSCA.match(f.s):
        return paso("memoria.buscar", pregunta=f.orig())
    return None


CLIMA = re.compile(r"\b(?:clima|que tiempo|el tiempo|tiempo hace|temperatura|llover|lluvia|llueve|llovera|pronostico|hace calor|hace frio|cuantos grados)\b")
CIUDAD = re.compile(r"\b(?:en|de|para|por)(?: la ciudad de)? ([a-z][a-z0-9 ]*?)(?: (?:hoy|manana|ahorita|ahora|esta semana|este fin|el fin|en la tarde|en la noche|en la manana|y)\b.*)?$")


def r_clima(f, ctx):
    m = CLIMA.search(f.s)
    if not m:
        return None
    resto = f.sub(f.idx(m.end()))
    c = CIUDAD.search(resto.s)
    ciudad = sin_art(resto.g(c)) if c else ""
    if ciudad in ("hoy", "manana", "aqui", "afuera", "mi ciudad", "la semana"):
        ciudad = ""
    return paso("clima.consultar", ciudad=ciudad)


OPS = {"por": "*", "x": "*", "veces": "*", "multiplicado": "*", "entre": "/", "dividido": "/", "sobre": "/", "mas": "+", "menos": "-", "+": "+", "*": "*", "/": "/", "-": "-"}
CALC = re.compile(r"^(?:cuanto es|cuanto da|cuanto son|cuantos son|calcula|calculame|resuelve|haz la cuenta de|cuanto sale)\b")
NUM = r"\d+(?:\.\d+)?"


def fmt(x: float) -> str:
    return f"{x:g}"


def r_calcular(f, ctx):
    if not CALC.match(f.s) or not re.search(r"\d", f.s):
        return None
    p = re.search(rf"({NUM}) ?(?:por ?ciento|%) de ({NUM})", f.s)
    if p:
        return paso("calcular", expresion=f"{p.group(2)}*{fmt(float(p.group(1)) / 100)}")
    out, espera = [], "n"
    for t in f.n:
        if re.fullmatch(NUM, t):
            if espera != "n":
                return None
            out.append(t)
            espera = "o"
        elif t in OPS and espera == "o":
            out.append(OPS[t])
            espera = "n"
        elif re.fullmatch(rf"{NUM}([+*/-]{NUM})+", t) and espera == "n":
            out.append(t)
            espera = "o"
    if len(out) < 3 or espera != "o":
        return None
    return paso("calcular", expresion="".join(out))


def r_info(f, ctx):
    if re.search(r"\b(?:que horas? (?:es|son)|la hora|dime la hora|hora es|que hora)\b", f.s) and not re.search(r"\ben (?:una|\d+|media) hora", f.s):
        return paso("sistema.hora")
    if re.search(r"\b(?:que copie|lo que copie|portapapeles|que tengo copiado|lo copiado|que acabo de copiar)\b", f.s):
        return paso("portapapeles.leer")
    return None


def r_obs(f, ctx):
    s = f.s
    if re.search(r"\bclip\b", s):
        seg = re.search(r"(\d+) ?(?:segundos?|segs?)\b", s)
        mins = re.search(r"\b(\d+|un|una|medio) ?minutos?\b", s)
        if seg:
            return paso("obs.clip", segundos=int(seg.group(1)))
        if mins:
            v = mins.group(1)
            return paso("obs.clip", segundos=30 if v == "medio" else 60 * (1 if v in ("un", "una") else int(v)))
        return paso("obs.clip")
    if re.search(r"\bescena\b", s):
        m = re.search(r"\bescena(?: de la| del| de| llamada| que se llama| a la| al| a| por)? (.+)$", s)
        if m:
            return paso("obs.escena", nombre=sin_art(f.g(m)))
        return None
    if re.search(r"\bgrab(?:a|ar|ando|acion|e)?\b|\bgrab$", s) or re.search(r"\bempieza a grab\w*", s):
        if re.search(r"\b(?:deja de|para de|para|deten|detener|termina|corta|acaba|apaga|ya no|quita|parale a|stop)\b", s):
            return paso("obs.grabar", on=False)
        return paso("obs.grabar", on=True)
    return None


APAGAR = re.compile(r"^(?:apaga|apagar|apagala|apagalo|apagame)(?: (?:la|el|mi))?(?: (?:compu|computadora|pc|maquina|equipo|todo|sistema|ordenador|laptop))?$")


LUEGO = re.compile(r"\b(?:en|dentro de) (?:\d+|un|una|media|dos|tres|cinco|diez|quince|veinte|treinta|cuarenta|cincuenta)\b|\ba las? \w+|\bmanana\b|\bcuando\b|\bal rato\b|\bdespues\b|\bluego\b")


def r_sistema(f, ctx):
    s = f.s
    if LUEGO.search(s) and re.match(r"^(?:apaga|reinicia|suspende|bloquea|hiberna)", s):
        return None
    if APAGAR.match(s) or re.match(r"^apaga(?:r)? (?:la |el |mi )?(?:compu|computadora|pc|maquina|equipo|laptop)\b", s):
        return paso("sistema.apagar")
    if re.match(r"^(?:reinicia|reiniciar|reiniciala|reinicialo)\b", s) and not re.search(r"\b(?:cancion|musica|rola|spotify|discord|chrome)\b", s):
        return paso("sistema.reiniciar")
    if re.match(r"^(?:suspende|suspender|suspendela|pon a dormir|duerme|hiberna|manda a dormir)\b", s):
        return paso("sistema.suspender")
    if re.match(r"^(?:bloquea|bloquear|bloqueala|bloquealo)\b", s):
        return paso("sistema.bloquear")
    if re.search(r"\b(?:captura|capturala|screenshot|screen|pantallazo)\b", s) or re.search(r"\btoma(?:le)? (?:una )?foto (?:a|de) la pantalla\b", s):
        return paso("sistema.captura")
    return None


def ajuste(s, permitir_sin_signo=False):
    m = re.search(r"\b(?:a|al|en|hasta(?: el)?) (\d{1,3})\b", s)
    if m:
        return {"nivel": min(100, int(m.group(1)))}
    if re.search(r"\b(?:al )?(?:maximo|tope|todo lo que da|full)\b", s):
        return {"nivel": 100}
    if re.search(r"\b(?:al )?minimo\b", s):
        return {"nivel": 0}
    if re.search(r"\ba la mitad\b", s):
        return {"nivel": 50}
    if re.search(r"\b(?:baja\w*|menos|reduce\w*|disminuye\w*|bajito|quedito|despacio)\b", s):
        signo = -1
    elif re.search(r"\b(?:sube\w*|subir\w*|mas|aumenta\w*|alza\w*|fuerte|alto)\b", s):
        signo = 1
    else:
        return None
    n = re.search(r"\b(\d{1,3})\b", s)
    if n:
        cantidad = int(n.group(1))
    elif re.search(r"\b(?:mucho|chingo|bastante|monton|un buen|harto|machin)\b", s):
        cantidad = 30
    else:
        cantidad = 10
    return {"cambio": signo * cantidad}


SILENCIO_OFF = re.compile(r"\b(?:quita(?:le)? el (?:silencio|mute)|desmutea\w*|desilencia\w*|ponle (?:el )?sonido|pon (?:el )?sonido|regresa(?:le)? el sonido|activa el sonido|quitale lo mudo|devuelvele el sonido)\b")
SILENCIO_ON = re.compile(r"^(?:silencio|silencia\w*|mutea\w*|mute|quita(?:le)? el (?:sonido|volumen|audio)|calla todo|sin sonido|ponlo en silencio|modo silencio)\b")
VOLUMEN = re.compile(r"\b(?:volumen|bajale|subele|bajarle|subirle|mas fuerte|mas bajito|mas quedito|mas alto|menos ruido)\b|^(?:sube|baja)(?:le)?(?: (?:el|la))?(?: (?:volumen|sonido|musica|tantito|un poco|poquito|un chingo|mucho))?$|^(?:sube|baja) (?:el|la) (?:sonido|musica)\b")


TODA_LA_PC = {"compu", "computadora", "pc", "laptop", "todo", "todos", "eso", "esto", "musica", "cancion", "rola", "sonido", "audio", "volumen", "sistema", "windows", "equipo", "maquina", "bocina", "bocinas", "audifonos", "microfono", "mic", "notificaciones", "avisos", "celular", "telefono", "ya", "tantito", "poco", "mitad", "maximo", "minimo", "tope", "full", "mas", "menos", "tele", "television", "monitor", "pantalla"}
SUENA = r"(?:(?:el|la|mi) )?(?P<app>[a-z0-9][a-z0-9.+-]*(?: [a-z0-9][a-z0-9.+-]*)?)"
VOLUMEN_APP = re.compile(r"\b(?:volumen|sonido|audio) (?:de|del|a|al) " + SUENA + r"(?= (?:a|al|en|hasta|un|tantito|poquito|mucho|bastante|por)\b|$)")
SILENCIO_APP = re.compile(r"^(?:silencia\w*|mutea\w*|mute|quitale el (?:sonido|volumen|audio)) (?:(?:a|al) )?" + SUENA + "$")
SONIDO_APP = re.compile(r"^(?:quitale el (?:silencio|mute)|desmutea\w*|desilencia\w*|regresale el sonido|devuelvele el sonido|activa el sonido) (?:(?:a|al|de|del) )?" + SUENA + "$")
SALIDA = r"(?P<salida>audifonos?|auriculares|cascos|headset|bocinas?|altavoces|parlantes|tele|television|monitor|pantalla)"
SALIDA_PC = re.compile(r"^(?:pon|manda|pasa|saca|cambia|quiero)\w* (?:(?:el|la|todo el) )?(?:audio|sonido|salida(?: de(?:l)? (?:audio|sonido))?) (?:a|al|en|por|hacia) (?:(?:el|la|los|las|mis) )?" + SALIDA + "$")
SALIDA_APP = re.compile(r"^(?:manda|pasa|saca|cambia)\w* (?:(?:el|la) )?(?:(?:audio|sonido) (?:de|del) )?" + SUENA + r" (?:a|al|en|por|hacia) (?:(?:el|la|los|las|mis) )?" + SALIDA + "$")


def de_app(m) -> str | None:
    app = m.group("app") if m else None
    return app if app and app.split()[0] not in TODA_LA_PC and not app.split()[0].isdigit() else None


def r_sonido(f, ctx):
    s = f.s
    m = SALIDA_PC.match(s)
    if m:
        return paso("sistema.salida", salida=m.group("salida"))
    m = SALIDA_APP.match(s)
    if de_app(m):
        return paso("sistema.salida", salida=m.group("salida"), app=m.group("app"))
    app = de_app(SONIDO_APP.match(s))
    if app:
        return paso("sistema.silencio", on=False, app=app)
    app = de_app(SILENCIO_APP.match(s))
    if app:
        return paso("sistema.silencio", on=True, app=app)
    app = de_app(VOLUMEN_APP.search(s))
    if app:
        a = ajuste(s)
        return paso("sistema.volumen", app=app, **a) if a else None
    if SILENCIO_OFF.search(s):
        return paso("sistema.silencio", on=False)
    if SILENCIO_ON.search(s):
        return paso("sistema.silencio", on=True)
    if "brillo" in f.n:
        a = ajuste(s)
        return {"herramienta": "sistema.brillo", "args": a} if a else None
    if VOLUMEN.search(s):
        a = ajuste(s)
        return {"herramienta": "sistema.volumen", "args": a} if a else None
    m = re.match(r"^(?:ponlo|ponla|dejalo|dejala|ponle) (?:a|al|en) (\d{1,3})$", s)
    if m:
        return paso("sistema.volumen", nivel=min(100, int(m.group(1))))
    return None


CTRL = (
    ("anterior", re.compile(r"\b(?:anterior|la de antes|regresale|regresa(?: a)? la (?:cancion|rola)|cancion pasada|rola pasada|la pasada|atras)\b")),
    ("siguiente", re.compile(r"\b(?:siguiente|la que sigue|otra cancion|otra rola|cambiale(?: de (?:cancion|rola))?|salta(?:la|le|te)?|saltatela|skip|adelantala|pasala|cambia de (?:cancion|rola))\b")),
    ("sigue", re.compile(r"\b(?:play|reanuda\w*|continua\w*|sigue con|quita(?:le)? la pausa|despausa\w*|resume)\b")),
    ("pausa", re.compile(r"\b(?:pausa\w*|pausar|para la (?:musica|cancion|rola)|parala|deten(?:la)?(?: la (?:musica|cancion|rola))?|apaga(?:le)?(?: a)? la (?:musica|cancion|rola)|quita(?:le)? la (?:musica|cancion|rola)|calla la musica|stop)\b")),
    ("repetir", re.compile(r"\b(?:repite\w*|repetir|otra vez|de nuevo|una vez mas)\b")),
    ("sigue", re.compile(r"^(?:sigue|siguele|dale)$")),
)


def r_control(f, ctx):
    if len(f.n) > 8 or re.search(r"\b(?:archivo|carpeta|pagina|grab\w*|escena|volumen|brillo|nombre)\b", f.s):
        return None
    for accion, rx in CTRL:
        if rx.search(f.s):
            return paso("musica.control", accion=accion)
    return None


def r_pantalla(f, ctx):
    s = f.s
    if re.search(r"^(?:echale un ojo|echa un ojo|mira|checa|revisa|ve|velo|observa)(?: a)? (?:la|mi|esta) pantalla\b|^que (?:hay|ves) en (?:la|mi) pantalla|^que ves$", s):
        return paso("pantalla.tarea", app="pantalla", tarea="ver qué hay")
    m = re.match(r"^en (?:el |la |mi )?(.+)$", s)
    if not m:
        return None
    resto = f.sub(f.idx(m.start(1)))
    for i, t in enumerate(resto.n):
        if t in VERBOS_TAREA and 1 <= i <= 4:
            app = " ".join(resto.o[:i])
            if re.search(r"\d|\bcuanto\b|\bque\b", " ".join(resto.n[:i])):
                return None
            return paso("pantalla.tarea", app=app, tarea=" ".join(resto.o[i:]))
    return None


NOTA = re.compile(r"^(?:anota(?:me|lo|la)?|apunta(?:me|lo|la)?|nota|toma nota(?: de)?|haz una nota(?: de)?|crea una nota(?: de)?|guarda una nota(?: de)?|agrega a (?:mis )?notas|escribe en (?:mis )?notas)(?: que)?(?: (.+))?$")
DESCRIBE = {"sistema.captura": "captura de pantalla", "web.leer": "resumen de la página", "portapapeles.leer": "lo que copié", "clima.consultar": "clima"}


def r_notas(f, ctx):
    m = NOTA.match(f.s)
    if m and m.group(1):
        return paso("notas.crear", texto=f.g(m))
    if m or re.match(r"^(?:guarda(?:la|lo|me)?|mandal[oa]|pasal[oa]|ponl[oa])(?: (?:esto|eso))? (?:en|a) (?:mis |las )?notas$", f.s):
        prev = ctx.get("_prev")
        if prev:
            return paso("notas.crear", texto=DESCRIBE.get(prev["herramienta"], prev["herramienta"]))
        if ctx.get("ultimo"):
            return paso("notas.crear", texto=ctx["ultimo"])
    return None


ARCH_EXT = re.compile(r"\.[a-z0-9]{2,4}$")
ARCH_PAL = re.compile(r"\b(?:archivo|archivos|documento|documentos|pdf|foto|fotos|imagen|imagenes|tarea|tareas|factura|facturas|contrato|contratos|carpeta|presentacion|zip|recibo|recibos|reporte|informe|captura|capturas|cv|curriculum)\b")


def objeto_archivo(t: str) -> str:
    t = sin_art(t)
    t = re.sub(r"^(?:archivo|carpeta|documento)\s+(?:de |del |que se llama |llamado )?", "", t)
    return sin_art(t)


def carpeta_de(t: str) -> str:
    t = sin_art(t)
    t = re.sub(r"^carpeta(?: de| del)?\s+", "", t)
    return sin_art(t)


def r_archivos(f, ctx):
    s = f.s
    m = re.match(r"^(mueve\w*|movi|pasa(?:lo|la|los|las)?|copia(?:lo|la|los|las|me)?|manda(?:lo|la)) ?(.*)$", s)
    if m:
        verbo, resto = m.group(1), f.sub(1)
        d = list(re.finditer(r"\b(?:a|al|hacia|para|en)\b", resto.s))
        if d:
            corte = d[-1]
            origen = objeto_archivo(resto.orig(0, corte.start()))
            destino = carpeta_de(resto.orig(corte.end()))
            if not origen and pronombre(verbo):
                origen = ctx.get("ultimo", "")
            if origen and destino:
                h = "archivos.copiar" if verbo.startswith("copia") else "archivos.mover"
                return paso(h, origen=origen, destino=destino)
        return None
    m = re.match(r"^(?:renombra(?:lo|la)?|cambia(?:le)? el nombre|ponle (?:de |por )?nombre)\b ?(.*)$", s)
    if m:
        resto = f.sub(f.idx(m.start(1))) if m.group(1) else Frase([], [])
        partes = [p.strip() for p in re.split(r"(?:^| )(?:a|como|por) ", resto.orig()) if p.strip()] if resto else []
        partes = [p for p in partes if p]
        if len(partes) >= 2:
            return paso("archivos.renombrar", ruta=objeto_archivo(partes[0]), nuevo=partes[-1])
        if len(partes) == 1 and ctx.get("ultimo"):
            return paso("archivos.renombrar", ruta=ctx["ultimo"], nuevo=partes[0])
        return None
    m = re.match(r"^(borra\w*|elimina\w*|tira(?:lo|la)?|manda(?:lo|la)? a la papelera)\b ?(.*)$", s)
    if m:
        ruta = objeto_archivo(f.g(m, 2)) if m.group(2) else ""
        if not ruta and pronombre(m.group(1).split()[0]):
            ruta = ctx.get("ultimo", "")
        return paso("archivos.borrar", ruta=ruta) if ruta else None
    m = re.match(r"^(?:(?:checame|checa|revisa|revisame|dime|mira|ve) )?que (?:hay|tengo) en (?:mis |mi |la carpeta de |el |la )?(.+)$", s)
    if m and m.group(1) in CARPETAS:
        return paso("archivos.abrir", ruta=f.g(m))
    return None


def r_buscar(f, ctx):
    s = f.s
    m = re.match(r"^(?:googlea|googleame|investiga|busca en (?:google|internet|la web)|buscame en (?:google|internet)|busca en google) (.+)$", s)
    if m:
        return paso("web.buscar", consulta=f.g(m))
    m = re.match(r"^(?:busca|buscame|encuentra|encuentrame|localiza|localizame) (.+)$", s)
    if not m:
        return None
    resto = f.sub(1)
    carpeta = ""
    c = re.search(r" (?:en|dentro de) (?:la carpeta de |la carpeta |mis |mi |el |la )?(descargas|documentos|escritorio|imagenes|videos|onedrive|la usb|el disco d)$", resto.s)
    if c:
        carpeta = resto.g(c)
        resto = resto.sin(c.start(), c.end())
    navegador = ""
    c = re.search(rf" en (?:el )?(?:google )?({'|'.join(NAVEGADORES)})$", resto.s)
    if c and not carpeta:
        navegador = c.group(1)
        resto = resto.sin(c.start(), c.end())
    q = re.sub(r"\s+en (?:google|internet|la web)$", "", resto.orig())
    archivo = bool(carpeta) or resto.n[:1] in (["mi"], ["mis"]) or bool(ARCH_PAL.search(resto.s)) or bool(ARCH_EXT.search(q))
    if archivo:
        return paso("archivos.buscar", consulta=objeto_archivo(q), carpeta=carpeta)
    return paso("web.buscar", consulta=q, navegador=navegador)


def r_leer(f, ctx):
    m = re.match(r"^(?:lee|leeme|leer|lee me|resume|resumeme)(?: (?:esta|la|esa|el))? (?:pagina|pestana|web|articulo|noticia|sitio|esto)(?: (?:de|en) (.+))?$", f.s)
    if not m:
        return None
    url = ""
    if m.group(1):
        u = sin_art(f.g(m))
        url = u if "." in u else SITIOS.get(plano(u), "")
    return paso("web.leer", url=url)


def sitio(nombre: str) -> str:
    n = " ".join(plano(x) for x in nombre.split())
    n = re.sub(r"^(?:la )?(?:pagina|pag|web|sitio)(?: de| del)?\s+", "", n)
    if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", n):
        return n
    if n in SITIOS:
        return SITIOS[n]
    return ""


def ctx_app(ctx, pref="ventana"):
    otro = "ultimo" if pref == "ventana" else "ventana"
    return ctx.get(pref) or ctx.get(otro) or ""


def r_apps(f, ctx):
    s = f.s
    m = re.match(r"^(cierra\w*|cerrar|mata(?:le|lo|la)?|termina(?:lo|la)?|quita(?:lo|la)?) ?(.*)$", s)
    if m and (m.group(1).startswith("cierra") or m.group(1) == "cerrar" or m.group(2) or pronombre(m.group(1))):
        resto = f.g(m, 2)
        if re.fullmatch(r"(?:todo|todas|todas las ventanas|las ventanas|todos)", sin_art(plano_frase(resto))):
            return paso("apps.minimizar", nombre="todo")
        nombre = nombre_app(resto) if resto else (ctx_app(ctx) if pronombre(m.group(1)) or m.group(1) == "cierra" else "")
        if nombre in ("ventana", "esta ventana", "esto", "eso"):
            nombre = ctx_app(ctx)
        return paso("apps.cerrar", nombre=nombre) if nombre else None
    m = re.match(r"^(minimiza\w*|esconde\w*|oculta\w*|muestra el escritorio|ensename el escritorio)\b ?(.*)$", s)
    if m:
        resto = f.g(m, 2)
        if m.group(1).endswith("escritorio") or re.fullmatch(r"(?:todo|todas|todas las ventanas|las ventanas|todos|ventanas)?", sin_art(plano_frase(resto))):
            if not resto and pronombre(m.group(1)):
                return paso("apps.minimizar", nombre=ctx_app(ctx)) if ctx_app(ctx) else None
            return paso("apps.minimizar", nombre="todo")
        return paso("apps.minimizar", nombre=nombre_app(resto))
    m = re.match(r"^(maximiza\w*|agranda\w*|pon en pantalla completa|pantalla completa)\b ?(.*)$", s)
    if m:
        resto = f.g(m, 2)
        nombre = nombre_app(resto) if resto else ctx_app(ctx)
        return paso("apps.maximizar", nombre=nombre) if nombre else None
    m = re.match(r"^(?:muestrame|muestra|trae|traeme|traete|cambiate a|pasate a|ensename|enfoca|ve a la ventana de|regresa a) (.+)$", s)
    if m:
        nombre = nombre_app(f.g(m))
        if sitio(nombre) and plano(nombre) not in APPS:
            return paso("web.abrir", url=sitio(nombre))
        return paso("apps.mostrar", nombre=nombre)
    m = re.match(r"^(abre\w*|abrir|inicia\w*|lanza\w*|ejecuta\w*|arranca\w*|prende|entra a|entra en|metete a|corre) ?(.*)$", s)
    if m:
        verbo, resto = m.group(1), f.g(m, 2)
        if not resto:
            if not pronombre(verbo):
                return None
            obj = ctx.get("ultimo") or ctx.get("ventana") or ""
            if not obj:
                return None
            if ARCH_EXT.search(obj) or obj in CARPETAS or ctx.get("_archivo"):
                return paso("archivos.abrir", ruta=obj)
            return paso("apps.abrir", nombre=obj)
        p = plano_frase(resto)
        if re.match(r"^(?:la |mi |mis )?carpeta\b", p) or sin_art(p) in CARPETAS:
            return paso("archivos.abrir", ruta=carpeta_de(resto))
        if ARCH_EXT.search(resto) and not sitio(resto):
            return paso("archivos.abrir", ruta=objeto_archivo(resto))
        w = sitio(sin_art(resto))
        if w:
            return paso("web.abrir", url=w)
        w, navegador = sitio_en(resto)
        if w:
            return paso("web.abrir", url=w, navegador=navegador)
        return paso("apps.abrir", nombre=nombre_app(resto))
    return None


def plano_frase(t: str) -> str:
    return " ".join(x for x in (plano(y) for y in t.split()) if x)


MUSICA = re.compile(r"^(?:pon|ponme|ponle|pone|ponnos|reproduce|reproduceme|reproducir|toca|tocame|tocanos|avientate|avientame|echate|echame|quiero (?:escuchar|oir)|escuchemos|play|dale play a|busca y pon) (.+)$")
NO_MUSICA = re.compile(r"^(?:el |la |los )?(?:volumen|brillo|escena|recordatorio|alarma|pausa|play|siguiente|anterior|sonido|otra vez|estado|nota|silencio|captura|mute|un recordatorio|una alarma|un clip)\b")
PREFIJOS = re.compile(r"^(?:musica de|musica del|rolas de|una rola de|una rola|unas rolas de|la rola de|una cancion de|la cancion de|unas canciones de|canciones de|algo de|un poco de|la de|el de|las de|un video de|el video de|videos de|un video|el disco de|el album de|la playlist de|mi playlist de|mi playlist|la playlist|la lista de|a)\s+")


def r_musica(f, ctx):
    m = MUSICA.match(f.s)
    if not m:
        return None
    resto = f.sub(1) if f.n[0] not in ("quiero", "dale", "busca") else f.sub(f.idx(m.start(1)))
    s = resto.s
    if NO_MUSICA.match(s):
        return None
    if f.n[0] in ("avientate", "avientame", "echate", "echame") and not re.search(r"\b(?:rola|rolas|cancion|canciones|musica|tema|disco|album|playlist)\b", s):
        return None
    donde = ""
    d = re.search(r"\s*\b(?:en|desde|por|de) (?:el )?(youtube|yt|spotify|youtube music|" + YOKISFY + r")$", s)
    if d:
        donde = "youtube" if d.group(1) in ("youtube", "yt", "youtube music") else "spotify" if d.group(1) == "spotify" else "yokisfy"
        resto = resto.sin(d.start(), d.end())
    s2, previo = resto.s, None
    while previo != s2:
        previo = s2
        s2 = PREFIJOS.sub("", s2).strip()
    q = resto.orig(len(resto.s) - len(s2)) if s2 else ""
    if not q:
        q = "música"
    if not donde and re.search(r"\bvideos?\b", s):
        donde = "youtube"
    out = paso("musica.poner", busqueda=q, donde=donde)
    if not donde:
        out["_donde"] = True
    return out


REGLAS = (
    r_correccion, r_cancelar, r_hermes, r_mensaje, r_recordatorio, r_memoria, r_clima, r_calcular, r_info, r_obs, r_sistema,
    r_sonido, r_control, r_pantalla, r_notas, r_archivos, r_leer, r_buscar, r_apps, r_musica,
)


def reglas(f: Frase, ctx):
    if not f:
        return None
    for r in REGLAS:
        p = r(f, ctx)
        if p:
            return p
    return None


def por_contexto(f: Frase, ctx):
    prev = ctx.get("_prev")
    if not prev or not f:
        return None
    h = prev["herramienta"]
    if h in ("apps.abrir", "apps.mostrar") and f.n[0] in VERBOS_TAREA:
        return paso("pantalla.tarea", app=prev["args"].get("nombre", ""), tarea=f.orig())
    if h.startswith("hermes.") and re.search(r"\bestado\b|\bcomo va\b", f.s):
        return paso("hermes.estado")
    return None


def ajustar(p, ctx):
    prev = ctx.get("_prev")
    h = p["herramienta"]
    if prev and h in ("web.buscar", "archivos.buscar") and prev["herramienta"] == "archivos.abrir" and not p["args"].get("carpeta"):
        consulta = p["args"].get("consulta", "")
        return paso("archivos.buscar", consulta=consulta, carpeta=prev["args"].get("ruta", ""))
    if h == "musica.poner" and p.pop("_donde", False):
        app = plano(str(ctx.get("_app", "")))
        p["args"]["donde"] = "youtube" if "youtube" in app else "yokisfy" if re.search(YOKISFY, app) else "spotify" if "spotify" in app else ""
    return p


def actualizar(ctx, p):
    h, a = p["herramienta"], p["args"]
    ctx["_prev"] = p
    if h in ("apps.abrir", "apps.mostrar", "apps.maximizar") and a.get("nombre"):
        ctx["ventana"] = ctx["ultimo"] = ctx["_app"] = a["nombre"]
        ctx["_archivo"] = False
    elif h == "web.abrir":
        ctx["_app"] = a.get("url", "")
    elif h == "archivos.abrir":
        ctx["ultimo"], ctx["_archivo"] = a.get("ruta", ""), True
    elif h in ("archivos.copiar", "archivos.mover"):
        ctx["ultimo"], ctx["_archivo"] = a.get("origen", ""), True
    elif h == "archivos.renombrar":
        ctx["ultimo"], ctx["_archivo"] = a.get("nuevo", ""), True


def partir(n, o):
    trozos, actual = [], ([], [])
    for i, t in enumerate(n):
        if t in SEPARADORES and actual[0] and i + 1 < len(n):
            if t == "y" and actual[0][-1].isdigit() and n[i + 1].isdigit():
                actual[0].append(t), actual[1].append(o[i])
                continue
            trozos.append((actual, t, o[i]))
            actual = ([], [])
            continue
        if t in (",", ";"):
            continue
        actual[0].append(t), actual[1].append(o[i])
    if actual[0]:
        trozos.append((actual, "", ""))
    return trozos


def intenta(f: Frase, ctx):
    f = quitar_relleno(f)
    if not f:
        return None, f
    p = reglas(f, ctx) or por_contexto(f, ctx)
    if p and p["herramienta"] not in LIBRES:
        for i in range(2, len(f.n)):
            if f.n[i] in VERBOS_FUERTES and f.n[i - 1] not in ("y", "que", "a", "de"):
                izq, der = quitar_relleno(f.sub(0, i)), quitar_relleno(f.sub(i))
                if len(izq.n) >= 2 and not sin_art(" ".join(izq.n[1:])):
                    continue
                pi = reglas(izq, ctx)
                if not pi:
                    continue
                c2 = dict(ctx)
                actualizar(c2, ajustar(dict(pi, args=dict(pi["args"])), ctx))
                pd = reglas(der, c2) or por_contexto(der, c2)
                if pd:
                    return ("split", izq, der), f
    return p, f


INICIO = r"^\W*(?:(?:oye|ey|hey|sapo|sapito|bueno|pues|porfa|orale|a ver|por favor|ahora|y)\W+)*"
MANDO = re.compile(
    INICIO +
    r"(?:(?:toma|agarra|ten)\s+(?:el\s+)?(?:control|mando)(?:\s+de\s+(?:la|mi)\s+(?:compu|computadora|pc))?(?!\s+de\b)"
    r"|(?:controla|maneja|usa|agarra)\s+(?:la|mi)\s+(?:compu|computadora|pc)"
    r"|(?:saca|usa|con|activa|prende|enciende|despierta|trae|agarra)\s+tu\s+(?:propio\s+)?(?:cursor|mouse|raton)"
    r"|(?:saca|usa|activa|prende|enciende|con)\s+el\s+cursor|modo\s+cursor)\b(?:\W+(?:y|e|para|que|luego)\b)*\W*"
)
MANDO_FIN = re.compile(r"\s+(?:con|usando)\s+tu\s+(?:propio\s+)?(?:cursor|mouse|raton)\W*$")
MANDO_EL = re.compile(
    INICIO + r"(?:(?:me|le|q|que|puedes|podrias|quiero|necesito|ocupo)\s+)*"
    r"(?:minimi[szc]|maximi[szc]|cierr|cerr|abr|pon|quit|mand|escrib|busc|dale|darle|haz|muev|mover|arrastr|selecc|pic[ao]|picale|apriet|presion|oprim|puls|sub[ei]|baj|guard|copi|peg|borr|cambi|entr|toca|marc|elig|llen|dibuj)\w*\b.*?"
    r"(?P<fin>\s+(?:con|usando)\s+el\s+(?:cursor|mouse|raton)\W*)$"
)


UNO = r"(?:la|el|los|las|este|esta|estos|estas|ese|esa|esos|esas|mi|mis|un|una|al|a la|a ese|a este|en la|en el)"
SUELTO = (
    r"(?:(?:dale|darle|dar|da|des|haz|hazle|hacer|hagas|pon|ponle)\s+(?:un\s+|doble\s+|dos\s+)*cli(?:c|ck|k)s?\b"
    r"|(?:clickea|cliquea|clickear|cliquear|clickees|cliquees)\b"
    r"|(?:presiona|presionar|presiones|oprime|oprimir|oprimas|pulsa|pulsar|pulses|teclea|teclear|teclees)\s+\w"
    rf"|(?:toca|tocar|toques|pica|picale|picarle|piques|aprieta|apretar|apretale|aprietes|dale|darle|des)\s+(?:{UNO}\s+)?(?:\w+\s+)?(?:boton|botones|enlace|link|icono|tecla|casilla|menu|pestana|enter|escape)\b"
    rf"|(?:llena|llenar|llename|llenes|rellena|rellenar|rellename|rellenes|completa|completar|completes|contesta|contestar|contestes)\s+{UNO}\s+(?:\w+\s+)?(?:formularios?|formato|registro|encuesta|solicitud|datos|campos|cuestionario|planilla)\b"
    rf"|(?:haz|hacer|hazle|hagas)\s+scroll\b|(?:baja|bajar|bajale|bajes|sube|subir|subele|subas|desliza|recorre)\s+(?:un\s+poco\s+)?{UNO}\s+(?:pagina|pantalla|lista)\b"
    r"|(?:arrastra|arrastrar|arrastres)\s+\w"
    rf"|(?:selecciona|seleccionar|selecciones|marca|marcar|marques|desmarca|desmarcar|palomea|elige|elegir|elijas|escoge|escojas)\s+{UNO}\s+(?:\w+\s+)?(?:casillas?|opcion|opciones|cuadros?|recuadros?)\b"
    r"|(?:escribe|escribir|escribas|pon|pongas)\s+.+\s+en\s+(?:el|la|ese|esa|este|esta)\s+(?:buscador|campo|barra|caja|cuadro|celda|formulario)\b"
    r"|(?:cierra|cerrar|cierres|quita|quitar|quites)\s+(?:el|la|ese|esa|este|esta|los)\s+(?:anuncios?|popup|cartel|recuadro|ventanita)\b"
    r"|(?:pon|poner|pongas|cambia|cambiar|cambies|traduce|traducir|traduzcas|pasa)\s+(?:la|esta|esa)\s+pagina\b"
    r"|(?:abre|abrir|abras|elige|elegir|elijas|escoge|selecciona|pon|ponle|pongas|dale)\s+(?:la|el|al|a la)\s+(?:primer|primera|segundo|segunda|tercer|tercera|cuarto|cuarta|ultimo|ultima)\s+(?:opcion|resultado|video|enlace|link|correo|mensaje|pestana|producto|publicacion|post)\b"
    r"|(?:contesta|contestar|contestes|responde|responder|respondas)\s+(?:a\s+)?(?:este|ese)\s+(?:correo|mensaje|comentario)\b)"
)
PIDE = r"(?:(?:me|le)\s+)?(?:(?:puedes|podrias|quiero\s+que|necesito\s+que|ocupo\s+que|ayudame\s+a)\s+)?(?:(?:me|le)\s+)?"
SOLTAR = re.compile(INICIO + PIDE + SUELTO)
DESPUES = re.compile(r"(?:,|\by|\be|\bluego|\bdespues|\bentonces)\s+(?:(?:luego|despues|ahi|entonces)\s+)?" + SUELTO)
ARRANQUE = re.compile(INICIO)
SEGUIR = re.compile(
    r"(?:(?:sigue|siguele|continua|continuale|termina|terminalo|terminala|acaba|acabalo|acabala|intenta|intentalo)"
    r"|(?:hazlo|vuelve a intentarlo))(?: (?:tu|con|lo|eso|ahi|ya|otra|vez|de|nuevo|donde|te|quedaste|que|estabas|haciendo|el|tu|cursor))*"
)
SOLO_HAZLO = re.compile(r"(?:hazlo|hacelo|haz eso)(?: ya)?")
SOLTARLO = frozenset({"nada", "ya no", "olvidalo", "dejalo", "dejalo asi", "asi dejalo", "mejor no", "ya nada", "no gracias", "no nada", "cancela", "cancelalo", "ya", "para", "detente", "alto", "guarda tu cursor", "guarda el cursor"})
NI_ESO = frozenset({"no", "ninguno", "ninguna"})
TE_TOCA = re.compile(r"(?:mejor )?(?:hazlo|haz eso|hazmelo)(?: (?:tu|mismo|sapo|solo|por mi|en la compu|en mi compu|con tu cursor|mejor))+")

PLATICA = re.compile(
    INICIO + r"(?:como (?:estas|andas|te|le|se)|que (?:onda|tal|haces|opinas|piensas|crees|bonit\w+|padre|risa|flojera)|jaj\w*|gracias|hola|buen(?:os|as) \w+|te (?:quiero|amo|odio|extrano|ves)"
    r"|cuentame|estoy|ando|tengo (?:hambre|sueno|frio|calor|sed|flojera)|me (?:siento|duele|aburro|gusta\w*|cae\w*)|ya (?:llegue|me voy|vine|termine|comi|regrese))\b"
)


def llanito(texto: str) -> str:
    return "".join(unicodedata.normalize("NFKD", c)[0] for c in texto).lower()


def en_corto(texto: str) -> str:
    return " ".join(p for p in re.sub(r"[^a-z0-9]+", " ", llanito(texto)).split() if p not in ("sapo", "sapito", "oye", "porfa", "pues", "bueno"))


def llama_cursor(texto: str) -> bool:
    m = MANDO.search(llanito(texto))
    return m is not None and not texto[m.end() :].strip(" .!¡¿?")


def es_platica(texto: str) -> bool:
    return PLATICA.match(llanito(texto)) is not None


def suelta_cursor(texto: str, sin_tarea: bool) -> bool:
    t = en_corto(texto)
    return t in SOLTARLO or sin_tarea and t in NI_ESO


def sigue_cursor(texto: str) -> bool:
    t = en_corto(texto)
    return SEGUIR.fullmatch(t) is not None and SOLO_HAZLO.fullmatch(t) is None


def te_toca(texto: str) -> bool:
    return TE_TOCA.fullmatch(en_corto(texto)) is not None


def al_mando(texto: str) -> str:
    llano = llanito(texto)
    if len(llano) != len(texto):
        return ""
    m = MANDO.search(llano)
    if m:
        return texto[m.end() :].strip()
    m = MANDO_FIN.search(llano)
    if m:
        return "" if te_toca(texto) else texto[: m.start()].strip()
    m = MANDO_EL.search(llano)
    if m:
        return "" if te_toca(texto) else texto[: m.start("fin")].strip()
    if SOLTAR.search(llano) or DESPUES.search(llano) and "?" not in texto:
        m = ARRANQUE.search(llano)
        return texto[m.end() if m else 0 :].strip()
    return ""


def interpretar_reglas(texto: str, ctx: dict):
    n, o = tokens(texto)
    base = quitar_relleno(Frase(n, o))
    ctx = dict(ctx or {})
    tarea = al_mando(texto)
    if tarea:
        return [paso("pantalla.tarea", app="", tarea=tarea)], False
    pasos, frases, llm = [], [], False
    pendiente = None
    for (tn, to), sep_n, sep_o in partir(base.n, base.o):
        f = Frase(tn, to)
        if pendiente:
            f = Frase(pendiente.n + f.n, pendiente.o + f.o)
            pendiente = None
        cola = [f]
        while cola:
            g = cola.pop(0)
            p, g = intenta(g, ctx)
            if isinstance(p, tuple):
                cola[:0] = [p[1], p[2]]
                continue
            if p is None and pasos:
                junta = Frase(frases[-1].n + [sep_n or "y"] + g.n, frases[-1].o + [sep_o or "y"] + g.o)
                c2 = dict(ctx.get("_antes", {}))
                q = reglas(junta, c2)
                if q:
                    q = ajustar(q, c2)
                    pasos[-1], frases[-1] = q, junta
                    ctx2 = c2
                    actualizar(ctx2, q)
                    ctx2["_antes"] = ctx.get("_antes", {})
                    ctx = ctx2
                else:
                    llm = True
                continue
            if p is None:
                if g.n and not pasos:
                    pendiente = g
                continue
            p = ajustar(p, ctx)
            llm = llm or bool(p.pop("_llm", False))
            antes = {k: v for k, v in ctx.items() if k != "_antes"}
            actualizar(ctx, p)
            ctx["_antes"] = antes
            pasos.append(p)
            frases.append(g)
    for p in pasos:
        p.pop("_llm", None)
        p.pop("_donde", None)
    if pendiente is not None and pasos:
        llm = True
    if CONDICION.search(base.s):
        llm = True
    return pasos, llm


CONDICION = re.compile(r"\b(?:en cuanto|cuando termines|cuando acabes|despues de que|antes de que|hasta que|si no|siempre que|cada vez que)\b")


HERRAMIENTAS = {
    "apps.abrir": ("abrir una aplicacion o programa", ["abre spotify", "abreme el discord", "inicia steam", "ejecuta el juego", "abre word", "lanza obs"]),
    "apps.cerrar": ("cerrar una aplicacion o ventana", ["cierra chrome", "cierra el discord", "mata el proceso de steam", "cierra esa ventana"]),
    "apps.minimizar": ("minimizar ventanas", ["minimiza todo", "esconde la ventana", "minimiza el chrome", "muestra el escritorio"]),
    "apps.maximizar": ("maximizar una ventana", ["maximiza word", "ponlo en pantalla completa", "agranda la ventana"]),
    "apps.mostrar": ("traer al frente una ventana", ["muestrame discord", "traeme el chrome", "cambiate a spotify"]),
    "sistema.volumen": ("subir o bajar el volumen del sonido", ["sube el volumen", "bajale tantito", "volumen al 40", "mas fuerte", "esta muy alto bajale"]),
    "sistema.silencio": ("silenciar o quitar el silencio", ["silencia la compu", "mutea todo", "quita el mute", "regresale el sonido"]),
    "sistema.salida": ("cambiar por donde sale el audio", ["pon el audio en los audifonos", "manda spotify a las bocinas", "cambia el sonido a la tele"]),
    "sistema.brillo": ("brillo de la pantalla", ["sube el brillo", "bajale al brillo", "brillo al 50", "esta muy brillante la pantalla"]),
    "sistema.apagar": ("apagar la computadora", ["apaga la compu", "apaga la pc", "ya apagate compu"]),
    "sistema.reiniciar": ("reiniciar la computadora", ["reinicia la pc", "reinicia la computadora"]),
    "sistema.suspender": ("suspender la computadora", ["suspende la compu", "pon la compu a dormir"]),
    "sistema.bloquear": ("bloquear la sesion", ["bloquea la compu", "bloquea la sesion"]),
    "sistema.captura": ("captura de pantalla", ["toma un screenshot", "sacale captura a esto", "haz una captura de pantalla"]),
    "sistema.hora": ("decir la hora", ["que hora es", "dime la hora", "que horas son"]),
    "musica.poner": ("reproducir musica cancion artista playlist", ["pon musica de queen", "reproduce mi playlist", "ponme algo de rock", "toca una cancion de shakira", "quiero oir jazz"]),
    "musica.control": ("pausar o cambiar la cancion", ["pausa la cancion", "siguiente rola", "regresa a la anterior", "dale play", "repite esa"]),
    "archivos.buscar": ("buscar archivos en la computadora", ["busca mi archivo de tareas", "encuentra el pdf de la escuela", "donde esta mi documento"]),
    "archivos.abrir": ("abrir carpeta o archivo", ["abre la carpeta de descargas", "abre mis documentos", "abre el archivo de excel"]),
    "archivos.mover": ("mover archivos", ["mueve el archivo al escritorio", "pasa las fotos a imagenes"]),
    "archivos.copiar": ("copiar archivos", ["copia el documento a la usb", "haz una copia en documentos"]),
    "archivos.renombrar": ("renombrar archivos", ["renombra el archivo", "cambiale el nombre al documento"]),
    "archivos.borrar": ("borrar archivos", ["borra ese archivo", "elimina la carpeta vieja", "manda a la papelera eso"]),
    "web.buscar": ("buscar en internet google", ["busca en google como hacer tamales", "investiga quien gano el partido", "googlea el precio del dolar"]),
    "web.abrir": ("abrir pagina web", ["abre youtube", "entra a facebook", "abre la pagina de netflix"]),
    "web.leer": ("leer la pagina web actual", ["leeme esta pagina", "lee el articulo", "resumeme la pagina"]),
    "obs.clip": ("guardar un clip de la partida", ["guarda un clip", "clipea eso", "sacale clip a lo ultimo"]),
    "obs.grabar": ("grabar la pantalla con obs", ["empieza a grabar", "deja de grabar", "graba la partida"]),
    "obs.escena": ("cambiar escena de obs", ["cambia a la escena de camara", "pon la escena de pausa"]),
    "hermes.escribir": ("pedirle una tarea a hermes", ["dile a hermes que haga el reporte", "pidele a hermes que arregle el bug"]),
    "hermes.estado": ("preguntar como va hermes", ["ya termino hermes", "que esta haciendo hermes"]),
    "whatsapp.enviar": ("mandar mensaje de whatsapp", ["mandale un mensaje a mi mama", "dile a pedro que ya voy", "escribele a ana por whatsapp"]),
    "discord.enviar": ("mandar mensaje por discord", ["mandale a luis por discord que se conecte", "escribe en discord que ya entro"]),
    "redes.enviar": ("mandar mensaje por instagram telegram messenger o x", ["mandale a ana por instagram que ya voy", "escribele a luis por telegram que gracias"]),
    "memoria.guardar": ("recordar un dato del usuario", ["acuerdate que mi color favorito es el rojo", "recuerda que mi perro se llama max"]),
    "memoria.olvidar": ("olvidar un dato", ["olvida lo de mi perro", "borra de tu memoria lo del trabajo"]),
    "memoria.buscar": ("consultar lo que el usuario conto", ["que te dije de mi hermana", "donde deje el cargador", "te acuerdas de mi novia"]),
    "recordatorios.crear": ("crear recordatorio alarma", ["recuerdame ir al doctor manana", "ponme una alarma a las 6", "avisame en una hora"]),
    "recordatorios.listar": ("ver recordatorios", ["que recordatorios tengo", "mis alarmas"]),
    "clima.consultar": ("clima del dia", ["como esta el clima", "va a llover hoy", "que temperatura hace en leon"]),
    "pantalla.tarea": ("hacer algo en una app viendo la pantalla", ["en excel haz una tabla", "en word escribe mi nombre", "mira la pantalla y dime que ves"]),
    "portapapeles.leer": ("leer el portapapeles", ["que copie", "leeme lo que copie"]),
    "notas.crear": ("crear una nota", ["anota que manana hay junta", "apunta comprar huevos", "toma nota de esto"]),
    "calcular": ("hacer una cuenta matematica", ["cuanto es 7 por 8", "calcula 100 entre 4", "cuanto es 12 mas 30"]),
    "deshacer": ("deshacer lo ultimo", ["deshaz eso", "regresalo como estaba"]),
    "cancelar": ("cancelar la accion", ["cancela", "mejor no", "no hagas nada"]),
    "charla": ("platicar conversar preguntas generales opiniones saludos", [
        "hola como estas", "que onda", "como te llamas", "que haces", "buenas tardes", "te caigo bien", "estoy triste",
        "que opinas de la musica", "cuentame algo", "dime un dato curioso", "quien gano el mundial", "que es la fotosintesis",
        "por que el cielo es azul", "ayudame con mi tarea de mate", "que puedo cenar hoy", "eres muy chistoso", "te quiero",
        "que piensas de mi", "tengo hambre", "estoy aburrido", "dime algo bonito", "cual es tu color favorito", "adios",
        "nos vemos", "muchas gracias", "eres el mejor", "que sabes hacer", "como funcionas", "de donde eres", "cuantos anos tienes",
        "que dia es hoy", "explicame la relatividad", "que significa la palabra resiliencia", "animame", "dame un consejo",
        "hablame de los dinosaurios", "como estuvo tu dia", "eres un robot", "que te gusta", "jajaja que risa",
    ]),
}


def ngramas(s: str):
    out = {}
    for w in s.split():
        out["w:" + w] = out.get("w:" + w, 0) + 1
        w = f" {w} "
        for k in (2, 3, 4):
            for i in range(len(w) - k + 1):
                g = w[i : i + k]
                out[g] = out.get(g, 0) + 1
    return out


class Clasificador:
    def __init__(self, herramientas=HERRAMIENTAS):
        textos, etiquetas = [], []
        for h, (desc, ejemplos) in herramientas.items():
            for t in [desc] + ejemplos:
                textos.append(" ".join(tokens(t)[0]))
                etiquetas.append(h)
        docs = [ngramas(t) for t in textos]
        vocab = {}
        for d in docs:
            for g in d:
                vocab.setdefault(g, len(vocab))
        df = np.zeros(len(vocab))
        for d in docs:
            for g in d:
                df[vocab[g]] += 1
        self.idf = np.log((1 + len(docs)) / (1 + df)) + 1
        m = np.zeros((len(docs), len(vocab)), dtype=np.float32)
        for i, d in enumerate(docs):
            for g, c in d.items():
                m[i, vocab[g]] = (1 + np.log(c)) * self.idf[vocab[g]]
        m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
        self.m, self.vocab, self.etiquetas = m, vocab, np.array(etiquetas)
        self.clases = list(herramientas)

    def vector(self, s: str):
        v = np.zeros(len(self.vocab), dtype=np.float32)
        for g, c in ngramas(s).items():
            j = self.vocab.get(g)
            if j is not None:
                v[j] = (1 + np.log(c)) * self.idf[j]
        return v / (np.linalg.norm(v) + 1e-9)

    def predecir(self, s: str):
        sims = self.m @ self.vector(s)
        mejor = {}
        for h, x in zip(self.etiquetas, sims):
            if x > mejor.get(h, -1):
                mejor[h] = float(x)
        orden = sorted(mejor.items(), key=lambda kv: -kv[1])
        return orden[0][0], orden[0][1], orden[0][1] - orden[1][1]


_clasificador = None


def clasificador():
    global _clasificador
    if _clasificador is None:
        _clasificador = Clasificador()
    return _clasificador


UMBRAL = 0.45
MARGEN = 0.08
SIN_ARGS = frozenset({"sistema.hora", "sistema.captura", "sistema.bloquear", "sistema.suspender", "recordatorios.listar", "hermes.estado", "portapapeles.leer", "deshacer"})


def armar(pasos, capa, confianza, llm):
    if len(pasos) == 1:
        p = Plan(herramienta=pasos[0]["herramienta"], args=pasos[0]["args"])
    else:
        p = Plan(herramienta="plan", args={"pasos": pasos})
    p["confirmar"] = any(x["herramienta"] in CONFIRMA for x in pasos)
    p["needs_llm"] = bool(llm)
    p["confianza"] = round(float(confianza), 3)
    p["capa"] = capa
    return p


def route(text, ctx=None):
    ctx = dict(ctx or {})
    pasos, llm = interpretar_reglas(text or "", ctx)
    if pasos:
        return armar(pasos, "reglas", 0.6 if llm else 0.95, llm)
    s = " ".join(quitar_relleno(Frase(*tokens(text or ""))).n)
    if not s:
        return armar([paso("charla")], "vacio", 1.0, False)
    h, score, margen = clasificador().predecir(s)
    if h == "charla" and score >= UMBRAL * 0.8:
        return armar([paso("charla")], "clasificador", score, False)
    if h in SIN_ARGS and score >= UMBRAL and margen >= MARGEN:
        return armar([paso(h)], "clasificador", score, False)
    p = armar([paso("charla")], "clasificador", score, True)
    p["sugerencia"] = h
    return p


def medir(text, ctx=None):
    t0 = time.perf_counter()
    p = route(text, ctx)
    return p, (time.perf_counter() - t0) * 1000


interpretar = route
clasificador()
