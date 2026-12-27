import asyncio
import ctypes
import os
import random
import re
import socket
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from . import acomodo
from .pc import norm

Call = tuple[str, dict[str, Any]]

NO_WINDOW = 0x08000000
MAX_LATER = 24 * 60
PATIENCE = 4.0
ALOUD = {"dia"}
PRIVATE = {"pesados", "ausencia", "dia", "dia_tope", "ip", "notas", "nota", "nota_borra", "descarga"}
RISKY = {".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jar", ".scr", ".reg", ".lnk", ".com", ".hta", ".msix", ".appx"}
PARTIAL = {".crdownload", ".part", ".tmp", ".partial", ".ini"}
BROWSERS = ("chrome", "msedge", "firefox", "opera", "brave", "vivaldi", "zen", "arc")
UNITS = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "once": 11, "doce": 12, "quince": 15, "veinte": 20, "veinticinco": 25, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "cincuenta": 50, "sesenta": 60, "noventa": 90,
}
WORDS = "|".join(sorted(UNITS, key=len, reverse=True))
N = rf"(?:\d{{1,4}}|{WORDS})"
SPAN = rf"(?:media hora|(?:{N}) (?:segundos?|segs?|minutos?|mins?|horas?)(?: y (?:media|{N} minutos?))?)"
HEAD = re.compile(r"^(?:(?:oye|ey|hey|sapo|sapito|porfa|porfavor|por favor|a ver|dime|me dices|me puedes decir|puedes|podrias|quiero que|necesito que|ahora|ahorita|bueno|ok|va|we|wey|guey) )+")
TAIL = re.compile(r"(?: (?:porfa|porfis|por favor|porfavor|sapo|sapito|ahorita|ahora|we|wey|guey|bro|gracias|please|plis))+$")
PC = r"(?:la |el |mi )?(?:compu|computadora|pc|maquina|laptop|equipo)"
WIN = r"(?:la|esta|esa|mi) ventana"


def clean(text: str) -> str:
    t = re.sub(r"[¿?¡!.,;]+", " ", norm(text))
    t = re.sub(r"\bq\b", "que", " ".join(t.split()))
    return TAIL.sub("", HEAD.sub("", t)).strip()


def count(raw: str) -> int | None:
    return int(raw) if raw.isdigit() else UNITS.get(raw)


def minutes(span: str) -> float | None:
    if span == "media hora":
        return 30
    m = re.fullmatch(rf"({N}) (seg|min|hora)\w*(?: y (?:(media)|({N}) minutos?))?", span)
    n = count(m[1]) if m else None
    if not m or n is None:
        return None
    total = n * {"seg": 1 / 60, "min": 1, "hora": 60}[m[2]]
    if m[3]:
        total += 30 if m[2] == "hora" else 0.5
    if m[4]:
        total += count(m[4]) or 0
    return total or None


def clock(hour: str, minute: str | None, part: str | None) -> str | None:
    h, mm = count(hour), 0
    if minute:
        mm = {"media": 30, "cuarto": 15}.get(minute) or count(minute) or 0
    if h is None or h > 23 or mm > 59:
        return None
    if part in ("tarde", "noche", "pm") and h < 12:
        h += 12
    if part in ("manana", "madrugada", "am") and h == 12:
        h = 0
    return f"{h:02d}:{mm:02d}"


HOUR = rf"a las? ({N})(?:(?::| y | )(\d{{2}}|media|cuarto))?(?: (?:de la |en la |por la )?(manana|tarde|noche|madrugada|am|pm))?"
REMIND = r"(?:recuerdame|recordarme|avisame|acuerdame|hazme acordar)"

FIXED: tuple[tuple[str, Call], ...] = (
    (r"(?:que (?:dia|fecha) es(?: hoy)?|en que (?:dia|fecha) estamos|a cuantos? estamos(?: hoy)?|(?:cual es )?la fecha(?: de hoy)?|que dia estamos)", ("quick", {"kind": "fecha"})),
    (rf"(?:cuanta (?:ram|memoria)(?: ram)? (?:estoy usando|uso|tengo(?: libre)?|me queda|queda(?: libre)?)|como (?:va|esta|anda) la (?:ram|memoria)|cuanta (?:ram|memoria) (?:usa|tiene) {PC})", ("quick", {"kind": "ram"})),
    (rf"que (?:app|programa|cosa)? ?(?:esta )?(?:usando|usa|consume|consumiendo|gasta|gastando|come|comiendo) (?:mas|tanta) (?:ram|memoria)(?: ram)?(?: en {PC})?", ("quick", {"kind": "tragones"})),
    (rf"como (?:esta|va|anda) {PC}|(?:cuanto cpu|cuanto procesador) (?:estoy usando|uso)", ("quick", {"kind": "pc"})),
    (rf"por que (?:va|esta|anda|se siente|corre)(?: tan| muy| bien)? (?:lent[oa]|trabad[oa]|pesad[oa])(?: {PC})?|por que {PC} (?:va|esta|anda|se siente|corre)(?: tan| muy| bien)? (?:lent[oa]|trabad[oa]|pesad[oa])", ("quick", {"kind": "lenta"})),
    (rf"por que (?:{PC} )?se (?:traba|alenta|congela|pasma)(?: tanto| mucho)?(?: {PC})?|{PC} (?:va|esta|anda)(?: muy| bien| super)? (?:lent[oa]|trabad[oa])|(?:que (?:tiene|le pasa a)|revisa|checa) {PC}", ("quick", {"kind": "lenta"})),
    (r"(?:que|cual)(?: app| programa| ventana)? (?:no (?:esta respondiendo|responde)|se (?:trabo|congelo|pasmo)|esta (?:trabad[oa]|congelad[oa]))", ("quick", {"kind": "trabado"})),
    (r"(?:cierra|cierrame|quita|mata|termina) (?:lo|la app|el programa|la ventana|las apps|los programas) que (?:no (?:esta respondiendo|responden?)|se (?:trabo|congelo|pasmo)|esta (?:trabad[oa]|congelad[oa]))", ("quick_pc", {"kind": "trabado", "end": True})),
    (rf"que (?:apps |programas |cosas )?se (?:abren?|prenden?|inician?) (?:sol[oa]s? )?(?:con windows|al (?:prender|iniciar|encender)(?: {PC})?|cuando (?:prendo|enciendo|inicio) {PC})", ("quick", {"kind": "arranque"})),
    (r"(?:abre|abreme|ensename) (?:las )?(?:apps|aplicaciones|programas) de inicio", ("quick_pc", {"kind": "ajustes", "page": "inicio"})),
    (r"cuanto (?:espacio|disco|almacenamiento)(?: libre)? (?:me )?(?:queda|tengo)(?: libre)?", ("quick", {"kind": "disco"})),
    (r"(?:que|cual es mi) (?:ip|direccion ip)(?: tengo)?", ("quick_private", {"kind": "ip"})),
    (r"(?:estoy conectado a|tengo|hay|si tengo|funciona el) internet", ("quick", {"kind": "internet"})),
    (r"(?:cancela|quita|borra|para|deten|apaga|elimina)(?:me|r)? (?:el |la |mi )(?:timer|temporizador|alarma|cronometro|recordatorio)|ya no me (?:avises|recuerdes)", ("quick", {"kind": "timer_quita"})),
    (r"(?:cancela|quita|borra|elimina)(?:me|r)? (?:todos los|todas las|mis|los|las) (?:timers|temporizadores|alarmas|recordatorios)", ("quick", {"kind": "timer_quita", "all": True})),
    (r"cuanto (?:tiempo )?(?:le )?(?:falta|queda)(?: (?:para|a|al|en|de))?(?: que (?:suene|acabe|termine|se acabe))? ?(?:el |la |mi )?(?:timer|temporizador|alarma|recordatorio)", ("quick", {"kind": "timer_falta"})),
    (r"(?:que|cual) (?:cancion|rola|musica) (?:es (?:esta|esa|la que (?:suena|esta sonando))|esta sonando|suena|estoy escuchando)|como se llama (?:esta|esa|la) (?:cancion|rola)(?: que (?:suena|esta sonando))?|(?:quien|de quien) (?:canta|es) (?:esta|esa)(?: cancion| rola)?|que (?:esta sonando|suena)", ("quick", {"kind": "cancion"})),
    (r"(?:de )?que me (?:perdi|he perdido)(?: (?:mientras|cuando|ahora que) no (?:estaba|estuve))?|me perdi de algo|(?:que|quien(?:es)?) (?:paso|hubo|llego|me llego|me escribio|me escribieron|me mando mensaje|me hablo) (?:mientras|cuando|ahora que) (?:no (?:estaba|estuve)|andaba fuera|estaba fuera|me fui)", ("quick_private", {"kind": "ausencia"})),
    (r"(?:en que se me (?:fue|ha ido|va) (?:el|mi) (?:dia|tiempo)(?: hoy)?|en que (?:gaste|he gastado|use|he usado|pase|he pasado) (?:el|mi) (?:dia|tiempo)(?: hoy)?|que (?:apps|programas) (?:use|he usado)(?: mas)?(?: hoy)?|cuanto (?:tiempo )?he (?:usado|estado en) (?:la|mi) (?:compu|computadora|pc)(?: hoy)?)", ("quick_private", {"kind": "dia", "app": "", "back": 0})),
    (r"(?:en que se me fue (?:el|mi) (?:dia|tiempo) ayer|en que (?:gaste|use|pase) (?:el|mi) (?:dia|tiempo) ayer|que (?:apps|programas) use(?: mas)? ayer)", ("quick_private", {"kind": "dia", "app": "", "back": 1})),
    (r"(?:que notas tengo|cuales son mis notas|(?:lee|leeme|dime|ensename) (?:mis|las) notas)", ("quick_private", {"kind": "notas"})),
    (r"(?:lee|leeme|dime|cual es|que dice) (?:mi |la )ultima nota", ("quick_private", {"kind": "nota"})),
    (r"(?:borra|elimina|quita) (?:mi |la )ultima nota", ("quick_private", {"kind": "nota_borra"})),
    (r"(?:tira|lanza|avienta|echa)(?:me)? (?:un|el|los|unos) dados?", ("quick", {"kind": "dado"})),
    (r"(?:tira|lanza|avienta|echa)(?:me)? (?:una|la) moneda|(?:echa(?:mos)? )?(?:un )?volado|aguila o sol|cara o cruz", ("quick", {"kind": "moneda"})),
    (rf"(?:cancela|quita|para|deten|aborta)(?:r)? (?:el )?(?:apagado|reinicio)|ya no (?:apagues|reinicies) {PC}|ya no la (?:apagues|reinicies)", ("quick", {"kind": "apagado_no"})),
    (r"(?:apaga|desactiva|silencia|mutea|calla|cierra)(?:me)? (?:el |mi )?(?:micro|microfono|mic)", ("quick", {"kind": "micro", "on": False})),
    (r"(?:prende|enciende|activa|abre|desmutea|desilencia)(?:me)? (?:el |mi )?(?:micro|microfono|mic)", ("quick", {"kind": "micro", "on": True})),
    (r"(?:apaga|apagame) (?:la pantalla|el monitor|los monitores|las pantallas)", ("quick_pc", {"kind": "pantalla"})),
    (r"(?:pon|activa|ponme|prende|cambia a|usa)(?: el)? (?:modo|tema) (?:oscuro|negro|noche)|quita(?: el)? (?:modo|tema) claro", ("quick_pc", {"kind": "tema", "dark": True})),
    (r"(?:pon|activa|ponme|prende|cambia a|usa)(?: el)? (?:modo|tema) (?:claro|blanco|dia)|quita(?: el)? (?:modo|tema) oscuro", ("quick_pc", {"kind": "tema", "dark": False})),
    (r"vacia(?:me|r)? (?:la )?papelera(?: de reciclaje)?", ("quick_pc", {"kind": "papelera"})),
    (r"(?:abre|abreme|ensename|muestrame)(?: a)? (?:mi |la )ultima (?:captura|foto de pantalla|screenshot)(?: de pantalla)?", ("quick_pc", {"kind": "captura"})),
    (r"(?:abre|abreme|ensename|muestrame) (?:lo ultimo que (?:descargue|baje)|(?:mi |la )ultima descarga|el ultimo archivo que (?:descargue|baje))", ("quick_private", {"kind": "descarga"})),
    (r"(?:abre|abreme|haz|pon)(?:me)? (?:una |otra )?(?:nueva pestana|pestana nueva|pestana)", ("quick_pc", {"kind": "pestana", "do": "nueva"})),
    (r"cierra(?:me)? (?:la|esta|esa) pestana", ("quick_pc", {"kind": "pestana", "do": "cierra"})),
    (r"(?:abre|abreme|recupera|reabre|regresa)(?: otra vez)? la (?:ultima )?pestana(?: que cerre| cerrada)", ("quick_pc", {"kind": "pestana", "do": "reabre"})),
    (r"(?:recarga|actualiza|refresca)(?: la| esta)? (?:pagina|pestana)", ("quick_pc", {"kind": "pestana", "do": "recarga"})),
    (r"(?:regresa|vuelve|regresate|ve)(?: a)? la pagina (?:anterior|pasada|de antes)", ("quick_pc", {"kind": "pestana", "do": "atras"})),
    (rf"(?:cierra|cierrame|quita) (?:esto|{WIN}|(?:la )?ventana actual)", ("quick_pc", {"kind": "ventana", "do": "cierra"})),
    (rf"(?:maximiza|agranda|haz grande) (?:esto|{WIN})|(?:pon|haz) (?:esto|{WIN}) en grande", ("quick_pc", {"kind": "ventana", "do": "maximiza"})),
    (rf"(?:minimiza|baja|esconde) (?:esto|{WIN})", ("quick_pc", {"kind": "ventana", "do": "minimiza"})),
    (r"(?:ponlo|dejalo|bajalo|subelo) (?:a|en) la mitad", ("volume", {"action": "set", "percent": 50})),
    (r"copia(?:me)? (?:esto|lo que (?:tengo )?(?:seleccionado|seleccione|marque|marcado))", ("copy_selection", {})),
    (r"(?:(?:se (?:oye|escucha)|esta) muy (?:fuerte|alto|recio)|esta muy (?:fuerte|alta|alto|recia|recio) (?:el volumen|la musica|el audio|el sonido))", ("volume", {"action": "down", "percent": 15})),
    (r"(?:(?:se (?:oye|escucha)|esta) muy (?:bajito|quedito)|se (?:oye|escucha) muy bajo|(?:casi )?no se (?:oye|escucha) bien|esta muy (?:baja|bajo|bajito|bajita|quedita|quedito) (?:el volumen|la musica|el audio|el sonido))", ("volume", {"action": "up", "percent": 15})),
)
TABLE = tuple((re.compile(rx), call) for rx, call in FIXED)

BATTERY = re.compile(r"(?:cuant[ao]|que tanta|como (?:va|esta|anda) (?:de|la)|que) (?:bateria|pila|carga)(?: (?:le |me )?(?:queda|tienen?|hay|traen?)(?: (?:al|a|en|de))?| (?:del|de))?(?: (?:mis|mi|los|las|el|la) (.+)| (audifonos|mouse|raton|control|teclado|laptop|compu))?")
HEAVY = re.compile(r"que (?:es lo que )?(?:me )?(?:ocupa|pesa|llena|gasta)(?: mas)?(?: espacio)?(?: (?:en|de|a))?(?: el| mis| la)?(?: carpeta(?: de)?)? ?(?:disco(?: duro)? ?([a-z])?|(descargas|documentos|videos|escritorio|imagenes))")
DISK = re.compile(r"cuanto (?:espacio|almacenamiento)(?: libre)? (?:me |le )?(?:queda|tengo|tiene|hay)(?: libre)? (?:en|al?)(?: el)? (?:disco )?(?:duro )?([a-z])")
NUMBER = re.compile(r"(?:dime|dame|elige|escoge|piensa(?: en)?)? ?(?:un )?numero (?:al azar |random )?(?:del|de|entre)(?: el)? (\d{1,6}) (?:al?|y|hasta)(?: el)? (\d{1,6})")
TIMER = re.compile(rf"(?:pon|ponme|haz|hazme|inicia|activa|empieza|quiero|dame)(?: un| una| el)? (?:timer|temporizador|cronometro|alarma|cuenta regresiva) (?:de|en|por|para|a|dentro de) ({SPAN})(?: (?:para|de|que diga) (.+))?|(?:timer|temporizador) (?:de )?({SPAN})")
REMIND_IN = re.compile(rf"{REMIND} (?:en|dentro de) ({SPAN}) (?:que |de |para )?(.+)")
REMIND_LATE = re.compile(rf"{REMIND} (?:que |de |para )?(.+?) (?:en|dentro de) ({SPAN})")
REMIND_DAY = re.compile(rf"{REMIND} manana {HOUR} (?:que |de |para )?(.+)")
REMIND_DAY_LATE = re.compile(rf"{REMIND} (?:que |de |para )?(.+?) manana {HOUR}")
WAKE_DAY = re.compile(rf"(?:despiertame|levantame|ponme una alarma|pon una alarma)(?: para)? manana {HOUR}")
POWER_IN = re.compile(rf"(apaga|apagame|reinicia|reiniciame)(?:r)? {PC} (?:en|dentro de) ({SPAN})|(?:en|dentro de) ({SPAN}) (apaga|apagame|reinicia|reiniciame) {PC}")
POWER_AT = re.compile(rf"(apaga|apagame|reinicia|reiniciame)(?:r)? {PC} {HOUR}")
APP_SET = re.compile(r"(?:pon|sube|baja|ponle|subele|bajale)(?: el volumen)?(?: (?:a|de|al))? ([a-z][a-z0-9 ]{1,24}?) (?:al?|en) (\d{1,3})(?: por ?ciento)?")
NOT_APP = re.compile(r"\b(?:volumen|brillo|todo|musica|audio|sonido|la|el|los|las|un|una|cancion|alarma|timer|temporizador|pantalla|ventana)\b")
SIDE = re.compile(rf"(?:pon|manda|mueve|pasa|acomoda|pega)(?:me)? (?:esto|{WIN}) (?:a|al|en|hacia)(?: el| la)?(?: lado)? ?(izquierda|izquierdo|derecha|derecho)")
MONITOR = re.compile(r"(?:pon|manda|mueve|pasa|cambia|avienta)(?:me)? (?:a )?(.+?) (?:a|al|en)(?: el| la)? (?:otro|otra|segundo|segunda) (?:monitor|pantalla)")
FULL = re.compile(r"(?:pon|haz)(?:me)? (?:a )?(.+?) en (?:pantalla completa|grande)")
TUBE = re.compile(r"(?:busca|buscame|buscar) (?:en (?:youtube|yt) (.+)|(.+) en (?:youtube|yt))")
RADIO = re.compile(r"(?:apaga|prende|enciende|activa|desactiva|quita|conecta|abre)(?:me)? (?:el |las |los |mis |mi )?(bluetooth|wifi|wi fi|internet|no molestar|modo no molestar|notificaciones|audifonos)")
PAGES = {
    "inicio": ("ms-settings:startupapps", "las apps de inicio"),
    "bluetooth": ("ms-settings:bluetooth", "Bluetooth"),
    "audifonos": ("ms-settings:bluetooth", "Bluetooth"),
    "wifi": ("ms-settings:network-wifi", "Wi-Fi"),
    "wi fi": ("ms-settings:network-wifi", "Wi-Fi"),
    "internet": ("ms-settings:network", "Red"),
    "no molestar": ("ms-settings:notifications", "Notificaciones"),
    "modo no molestar": ("ms-settings:notifications", "Notificaciones"),
    "notificaciones": ("ms-settings:notifications", "Notificaciones"),
}


def spoken(original: str, piece: str) -> str:
    words, want = original.split(), piece.split()
    flat = [clean(w) or norm(w) for w in words]
    for i in range(len(words) - len(want) + 1):
        if flat[i : i + len(want)] == want:
            return " ".join(words[i : i + len(want)]).strip(" .,;!?¡¿")
    return piece


def timer(span: str, what: str) -> Call | None:
    mins = minutes(span)
    return ("set_timer", {"minutes": mins, "text": what}) if mins else None


SPENT = re.compile(
    r"(?:cuanto(?: tiempo)?|cuantas horas) (?:(?:llevo|estuve|pase|he estado|he pasado)(?: (?P<a>hoy|ayer))? (?:en|jugando(?: a)?|usando)|(?:jugue|he jugado)(?: (?P<b>hoy|ayer))? a|(?:use|he usado)(?: (?P<c>hoy|ayer))?) (?P<app>[\w+.-]+(?: [\w+.-]+){0,3}?)(?: (?P<d>hoy|ayer))?"
)
CAP = re.compile(
    rf"(?:(?:avisa|avisame|dime|recuerdame|echame un grito|grita|gritame) )?(?:cuando|si|en cuanto|al) (?:ya )?(?:lleve|llevo|cumpla|pase|paso|llegar|llegue)(?: de| a)?(?: ya)?(?: mas de)? (?P<span>{SPAN})(?: hoy)? (?:en|jugando(?: a)?|usando|de) (?P<app>[\w+.-]+(?: [\w+.-]+){{0,3}}?)(?: hoy)?(?: (?:me )?(?:avisa|avisame|avisas|dices))?"
)
NOT_SPENT = re.compile(r"(?:el|la|los|las|mi|mis|un|una|de|del|este|esta|esto|eso|casa|clase|clases|total|hoy|ayer|fila|espera|linea|llamada)\b")
THE_PC = re.compile(rf"(?:{PC})")


def spent(t: str) -> Call | None:
    m = SPENT.fullmatch(t)
    if not m:
        return None
    back = int("ayer" in (m["a"], m["b"], m["c"], m["d"]))
    if THE_PC.fullmatch(m["app"]):
        return "quick_private", {"kind": "dia", "app": "", "back": back}
    return None if NOT_SPENT.match(m["app"]) else ("quick_private", {"kind": "dia", "app": m["app"], "back": back})


def capped(t: str) -> Call | None:
    m = CAP.fullmatch(t)
    mins = minutes(m["span"]) if m else None
    if not m or not mins:
        return None
    if THE_PC.fullmatch(m["app"]):
        return "quick_private", {"kind": "dia_tope", "app": "", "minutes": mins}
    return None if NOT_SPENT.match(m["app"]) else ("quick_private", {"kind": "dia_tope", "app": m["app"], "minutes": mins})


def aloud(call: dict[str, Any]) -> bool:
    fn = call["function"]
    return fn["name"] == "quick_private" and (fn.get("arguments") or {}).get("kind") in ALOUD


def wants(text: str) -> Call | None:
    t = clean(text)
    if not t or len(t) > 160:
        return None
    for rx, (name, args) in TABLE:
        if rx.fullmatch(t):
            return name, dict(args)
    if call := spent(t) or capped(t):
        return call
    if m := TIMER.fullmatch(t):
        return timer(m[1] or m[3], spoken(text, m[2]) if m[2] else "se acabó el tiempo")
    if m := POWER_IN.fullmatch(t):
        mins = minutes(m[2] or m[3])
        verb = m[1] or m[4]
        return ("quick", {"kind": "apagado", "action": "restart" if verb.startswith("rein") else "shutdown", "minutes": mins}) if mins else None
    if m := POWER_AT.fullmatch(t):
        at = clock(m[2], m[3], m[4])
        return ("quick", {"kind": "apagado", "action": "restart" if m[1].startswith("rein") else "shutdown", "at": at, "loose": m[4] is None}) if at else None
    if m := WAKE_DAY.fullmatch(t):
        at = clock(m[1], m[2], m[3] or "manana")
        return ("set_timer", {"at": at, "day": "mañana", "text": "despierta"}) if at else None
    if m := REMIND_DAY.fullmatch(t):
        at = clock(m[1], m[2], m[3])
        return ("set_timer", {"at": at, "day": "mañana", "text": spoken(text, m[4])}) if at else None
    if m := REMIND_DAY_LATE.fullmatch(t):
        at = clock(m[2], m[3], m[4])
        return ("set_timer", {"at": at, "day": "mañana", "text": spoken(text, m[1])}) if at else None
    if m := REMIND_IN.fullmatch(t):
        return timer(m[1], spoken(text, m[2]))
    if m := REMIND_LATE.fullmatch(t):
        return timer(m[2], spoken(text, m[1]))
    if call := acomodo.wants(t):
        return call
    if m := HEAVY.fullmatch(t):
        return "quick_private", {"kind": "pesados", "drive": m[1] or "", "folder": m[2] or ""}
    if m := DISK.fullmatch(t):
        return "quick", {"kind": "disco", "drive": m[1]}
    if m := BATTERY.fullmatch(t):
        return "quick", {"kind": "bateria", "name": (m[1] or m[2] or "").strip()}
    if (m := NUMBER.fullmatch(t)) and int(m[1]) < int(m[2]):
        return "quick", {"kind": "numero", "low": int(m[1]), "high": int(m[2])}
    if m := SIDE.fullmatch(t):
        return "quick_pc", {"kind": "ventana", "do": "izquierda" if m[1].startswith("izq") else "derecha"}
    if m := MONITOR.fullmatch(t):
        return "quick_pc", {"kind": "ventana", "do": "monitor", "name": "" if re.fullmatch(rf"esto|{WIN}", m[1]) else m[1]}
    if m := FULL.fullmatch(t):
        return "quick_pc", {"kind": "ventana", "do": "maximiza", "name": "" if re.fullmatch(rf"esto|{WIN}", m[1]) else m[1]}
    if m := TUBE.fullmatch(t):
        return "open_url", {"url": "https://www.youtube.com/results?search_query=" + quote_plus(spoken(text, m[1] or m[2]))}
    if m := RADIO.fullmatch(t):
        return "quick_pc", {"kind": "ajustes", "page": m[1]}
    if (m := APP_SET.fullmatch(t)) and not NOT_APP.search(m[1]) and int(m[2]) <= 100:
        return "app_volume", {"app": m[1], "action": "set", "percent": int(m[2])}
    return None


def human(mins: float) -> str:
    total = max(1, round(mins * 60))
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    bits = [f"{h} hora{'s' * (h != 1)}"] * bool(h) + [f"{m} minuto{'s' * (m != 1)}"] * bool(m)
    if not h and m < 5 and s:
        bits.append(f"{s} segundo{'s' * (s != 1)}")
    return " y ".join(bits) or "menos de un minuto"


def gigas(n: float) -> str:
    return f"{n / 1024**3:.1f}".removesuffix(".0")


def newest(folders: list[Path], skip: set[str] = PARTIAL) -> Path | None:
    files = []
    for folder in folders:
        try:
            files += [(e.stat().st_mtime, Path(e.path)) for e in os.scandir(folder) if e.is_file() and Path(e.name).suffix.lower() not in skip]
        except OSError:
            continue
    return max(files)[1] if files else None


class Machine:
    def memory(self) -> tuple[int, int]:
        import psutil

        m = psutil.virtual_memory()
        return m.total - m.available, m.total

    def cpu(self) -> float:
        import psutil

        return psutil.cpu_percent(0.4)

    def hogs(self) -> list[tuple[str, int]]:
        import psutil

        out: dict[str, int] = {}
        for p in psutil.process_iter(["name", "memory_info"]):
            name, mem = p.info["name"], p.info["memory_info"]
            if name and mem and name not in ("System", "Registry", "Memory Compression", "MemCompression"):
                key = name.removesuffix(".exe")
                out[key] = out.get(key, 0) + mem.rss
        return sorted(out.items(), key=lambda i: -i[1])[:3]

    def disks(self) -> list[tuple[str, int, int]]:
        import psutil

        out = []
        for part in psutil.disk_partitions():
            if "cdrom" in part.opts or not part.fstype:
                continue
            try:
                use = psutil.disk_usage(part.mountpoint)
            except OSError:
                continue
            out.append((part.device[:1].upper(), use.free, use.total))
        return out

    def address(self) -> str:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.connect(("192.0.2.1", 9))
                return s.getsockname()[0]
            except OSError:
                return ""

    def online(self) -> bool:
        flags = ctypes.c_ulong()
        return bool(ctypes.WinDLL("wininet").InternetGetConnectedState(ctypes.byref(flags), 0))

    def batteries(self) -> list[dict]:
        from .baterias import read_batteries

        out = read_batteries()
        import psutil

        own = psutil.sensors_battery()
        return out + ([{"name": "la compu", "level": round(own.percent)}] if own else [])

    def microphone(self, on: bool) -> None:
        import comtypes
        from pycaw.pycaw import AudioUtilities

        comtypes.CoInitialize()
        try:
            from pycaw.pycaw import IAudioEndpointVolume

            device = AudioUtilities.GetMicrophone()
            if device is None:
                raise LookupError("no hallé micrófono")
            point = device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
            point.SetMute(0 if on else 1, None)
        finally:
            comtypes.CoUninitialize()

    def shutdown(self, *args: str) -> bool:
        return subprocess.run(["shutdown", *args], creationflags=NO_WINDOW, capture_output=True, timeout=10).returncode == 0

    def screen_off(self) -> None:
        ctypes.WinDLL("user32").PostMessageW(0xFFFF, 0x0112, 0xF170, 2)

    def theme(self, dark: bool) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", 0, winreg.KEY_SET_VALUE) as key:
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0 if dark else 1)
        user32 = ctypes.WinDLL("user32")
        user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 500, None)

    def empty_bin(self) -> bool:
        return ctypes.WinDLL("shell32").SHEmptyRecycleBinW(None, None, 7) in (0, -2147418113)

    def front(self) -> int:
        user32 = ctypes.WinDLL("user32")
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        return int(user32.GetForegroundWindow() or 0)

    def areas(self, hwnd: int) -> tuple[tuple[int, int, int, int], list[tuple[int, int, int, int]]]:
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("full", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

        user32 = ctypes.WinDLL("user32")
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(Info)]

        def work(handle) -> tuple[int, int, int, int]:
            info = Info(size=ctypes.sizeof(Info))
            user32.GetMonitorInfoW(handle, ctypes.byref(info))
            r = info.work
            return r.left, r.top, r.right - r.left, r.bottom - r.top

        found: list[tuple[int, int, int, int]] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        def visit(handle, _dc, _rect, _data):
            found.append(work(handle))
            return True

        user32.EnumDisplayMonitors(None, None, visit, 0)
        return work(user32.MonitorFromWindow(hwnd, 2)), found


class Quick:
    def __init__(self, box: Any, machine: Any = None, rng: random.Random | None = None):
        self.box = box
        self.machine = machine or Machine()
        self.rng = rng or random.Random()
        self.health: Any = None
        self.layouts: Any = None
        self.tell: Any = None
        self.scanning: asyncio.Task | None = None

    def fail(self, why: str) -> Exception:
        from .tools import ToolError

        return ToolError(why)

    async def run(self, a: dict[str, Any], ask: Any) -> str:
        work = getattr(self, "do_" + str(a.get("kind") or ""), None)
        if work is None:
            raise self.fail("eso no lo sé hacer")
        return ("ok: " if a["kind"] in PRIVATE else "exacto: ") + await work(a, ask)

    async def do_fecha(self, a, ask) -> str:
        from .tools import DAYS, MONTHS

        n = self.box.now()
        return f"Hoy es {DAYS[n.weekday()]} {n.day} de {MONTHS[n.month - 1]} de {n.year}."

    async def do_ram(self, a, ask) -> str:
        used, total = await self.box.call(self.machine.memory)
        return f"Estás usando {gigas(used)} de {gigas(total)} gigas de RAM; te quedan {gigas(total - used)}."

    async def do_tragones(self, a, ask) -> str:
        hogs = await self.box.call(self.machine.hogs)
        return "Lo que más RAM usa: " + ", ".join(f"{n} con {gigas(b)} gigas" for n, b in hogs) + "."

    def doctor(self) -> Any:
        if self.health is None:
            from .salud import Health

            self.health = Health()
        return self.health

    async def do_lenta(self, a, ask) -> str:
        from .salud import verdict

        seen = await self.box.call(self.doctor().look)
        hogs = await self.box.call(self.machine.hogs)
        return verdict(seen, await self.box.call(self.machine.disks), hogs[0][0] if hogs else "")

    async def do_trabado(self, a, ask) -> str:
        stuck = await self.box.call(self.doctor().hung)
        if not stuck:
            return "Todo está respondiendo."
        names = " y ".join(dict.fromkeys(n for _, n in stuck))
        if not a.get("end"):
            return f"No responde {names}. Si quieres, dime «cierra lo que no responde»."
        if not await self.box.confirmed(ask, f"¿Cierro {names}? Lo que no hayas guardado ahí se pierde."):
            return "Va, espero a que reaccione."
        left = [n for pid, n in stuck if not await self.box.call(self.doctor().end, pid, n)]
        if left:
            raise self.fail(f"Windows no me dejó cerrar {' y '.join(dict.fromkeys(left))}")
        return f"Listo, cerré {names}."

    async def do_arranque(self, a, ask) -> str:
        names = await self.box.call(self.doctor().startup)
        if not names:
            return "Ninguna app se abre sola con Windows."
        more = f" y {len(names) - 8} más" if len(names) > 8 else ""
        return f"Con Windows se abren {len(names)}: {', '.join(names[:8])}{more}. Para quitar alguna, dime «abre las apps de inicio»."

    async def do_pesados(self, a, ask) -> str:
        folder, drive = str(a.get("folder") or ""), str(a.get("drive") or "").upper()
        if folder:
            key = {"descargas": "downloads", "documentos": "documents", "videos": "videos", "escritorio": "desktop", "imagenes": "pictures"}[folder]
            root, where = self.box.pc.folder(key), folder
        else:
            if not drive:
                disks = await self.box.call(self.machine.disks)
                drive = min(disks, key=lambda d: d[1])[0] if disks else "C"
            root, where = Path(f"{drive}:/"), f"el disco {drive}"
        if self.scanning and not self.scanning.done():
            return "Todavía estoy revisando el disco; te aviso en cuanto acabe."
        job = asyncio.create_task(self.heaviest(root, where))
        done, _ = await asyncio.wait({job}, timeout=PATIENCE if self.tell else None)
        if done:
            return job.result()
        self.scanning = asyncio.create_task(self.tell_later(job))
        return f"Estoy revisando {where}; tarda unos minutos y te aviso."

    async def tell_later(self, job: asyncio.Task) -> None:
        await self.tell(await job)

    async def heaviest(self, root: Path, where: str) -> str:
        try:
            top, whole = await self.doctor().heavy(root)
        except (LookupError, OSError):
            return f"No pude revisar {where}."
        if not top:
            return f"No hallé nada pesado en {where}."
        text = ", ".join(f"{n} con {gigas(b)} gigas" if b >= 1024**3 / 20 else f"{n} con {max(1, b >> 20)} megas" for n, b in top)
        return f"Lo que más ocupa en {where}: {text}." + ("" if whole else " No alcancé a revisar todo, puede ser más.")

    def rooms(self) -> Any:
        if self.layouts is None:
            self.layouts = acomodo.Acomodos(self.box.pc, lambda: self.machine.areas(0)[1])
        return self.layouts

    async def do_acomodo(self, a, ask) -> str:
        rooms, do, name = self.rooms(), a["do"], str(a.get("name") or "").strip()
        names = await self.box.call(rooms.names)
        if do == "lista":
            return f"Tienes {len(names)}: {', '.join(names)}." if names else "No tienes acomodos. Pon tus ventanas como te gustan y dime «guarda este acomodo como tarea»."
        if do == "guarda":
            name = name or "normal"
            try:
                apps, old = await self.box.call(rooms.save, name)
            except LookupError as e:
                raise self.fail(str(e))

            async def forget() -> None:
                await self.box.call(rooms.put, name, old)

            self.box.pila.meter(f"el acomodo {name}", forget)
            return f"{'Cambié' if old else 'Guardé'} el acomodo {name} con {', '.join(apps[:5])}{f' y {len(apps) - 5} más' if len(apps) > 5 else ''}. Para regresarlo, dime «pon mi acomodo de {name}»."
        key = await self.box.call(rooms.key, name)
        if key is None:
            raise self.fail(f"no tengo un acomodo {name}".rstrip() + (f"; tienes {', '.join(names)}" if names else "; primero guarda uno"))
        if do == "borra":
            if not await self.box.confirmed(ask, f"¿Borro el acomodo {key}?"):
                return "Va, lo dejo."
            await self.box.call(rooms.put, key, None)
            return f"Listo, borré el acomodo {key}."
        moved, missing, stuck, before = await self.box.call(rooms.arrange, key)
        first = list({m["app"].lower(): m for m in reversed(missing)}.values())[::-1]
        opened = [m for m in first if await self.box.call(rooms.open, m)]
        if opened:
            rooms.later(opened)
        if before:

            async def back() -> None:
                await self.box.call(rooms.restore, before)

            self.box.pila.meter("las ventanas como estaban", back)
        text = f"Listo, tu acomodo {key}." if moved or opened else f"No pude poner el acomodo {key}."
        if opened:
            text += f" Estoy abriendo {', '.join(Path(m['app']).stem for m in opened)}."
        failed = stuck + [Path(m["app"]).stem for m in first if m not in opened]
        return text + (f" No pude con {', '.join(dict.fromkeys(failed))}." if failed else "")

    async def do_pc(self, a, ask) -> str:
        cpu = await self.box.call(self.machine.cpu)
        used, total = await self.box.call(self.machine.memory)
        mood = "Va sobrada" if cpu < 50 and used / total < 0.75 else "Va algo cargada" if cpu < 85 and used / total < 0.9 else "Anda a tope"
        return f"{mood}: procesador al {cpu:.0f}% y RAM al {used / total * 100:.0f}%."

    async def do_disco(self, a, ask) -> str:
        disks = await self.box.call(self.machine.disks)
        want = str(a.get("drive") or "").upper()
        disks = [d for d in disks if not want or d[0] == want]
        if not disks:
            raise self.fail(f"no hallé el disco {want}")
        return "Te quedan " + " y ".join(f"{free / 1024**3:.0f} gigas libres en {name}" for name, free, _ in disks) + "."

    async def do_ip(self, a, ask) -> str:
        ip = await self.box.call(self.machine.address)
        if not ip:
            raise self.fail("no estás conectado a ninguna red")
        return f"Tu IP en la red de tu casa es {ip}."

    async def do_internet(self, a, ask) -> str:
        return "Sí, estás conectado." if await self.box.call(self.machine.online) else "No, ahorita no tienes conexión."

    async def do_bateria(self, a, ask) -> str:
        items = await self.box.call(self.machine.batteries)
        if not items:
            raise self.fail("ningún aparato conectado me dice su batería")
        want = [w for w in norm(str(a.get("name") or "")).split() if len(w) > 3]
        hit = [i for i in items if any(w.rstrip("s") in norm(i["name"]) for w in want)]
        return "; ".join(f"{i['name']}: {i['level']}%" for i in hit or items) + "."

    def pending(self) -> list[tuple[datetime, str, Any]]:
        if self.box.reminders is not None:
            return [(datetime.fromisoformat(i["due"]), i["text"], i["id"]) for i in self.box.reminders.items()]
        return sorted(((d, w, t) for t, (d, w) in self.box.pending.items() if not t.done()), key=lambda i: i[0])

    async def do_timer_falta(self, a, ask) -> str:
        items = self.pending()
        if not items:
            return "No tienes ningún timer puesto."
        due, what, _ = items[0]
        return f"Faltan {human((due - self.box.now()).total_seconds() / 60)}: {what}."

    async def do_timer_quita(self, a, ask) -> str:
        items = self.pending()
        if not items:
            return "No tienes ningún timer puesto."
        if a.get("all") and len(items) > 1 and not await self.box.confirmed(ask, f"¿Quito tus {len(items)} recordatorios?"):
            return "Va, los dejo."
        gone = items if a.get("all") else items[:1]
        for _, _, key in gone:
            if self.box.reminders is not None:
                self.box.reminders.remove(key)
            else:
                key.cancel()
        return f"Listo, quité «{gone[0][1]}»." if len(gone) == 1 else f"Listo, quité {len(gone)}."

    async def do_cancion(self, a, ask) -> str:
        sp = self.box.spotify
        if sp is None or not sp.pages():
            raise self.fail("solo puedo ver lo que suena en Spotify y no lo tengo a la mano")
        state = await sp.now()
        now = " ".join(str(state.get("now") or "").split()).strip(" -")
        if not now:
            return "Ahorita no hay nada puesto en Spotify."
        bits = [b.strip() for b in now.split(" - ") if b.strip()]
        return f"Es «{bits[0]}»" + (f", de {bits[1]}." if len(bits) > 1 else ".")

    def notes(self) -> list[Path]:
        folder = self.box.notes_dir or self.box.pc.folder("documents") / "Sapo"
        try:
            return sorted(folder.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return []

    async def do_dia(self, a, ask) -> str:
        if self.box.dia is None:
            raise self.fail("todavía no llevo la cuenta")
        return self.box.dia.answer(str(a.get("app") or ""), int(a.get("back") or 0))

    async def do_dia_tope(self, a, ask) -> str:
        if self.box.dia is None:
            raise self.fail("todavía no llevo la cuenta")
        return self.box.dia.cap(str(a.get("app") or ""), float(a.get("minutes") or 0) * 60)

    async def do_ausencia(self, a, ask) -> str:
        if self.box.away is None:
            raise self.fail("todavía no puedo ver qué llegó")
        return self.box.away.answer()

    async def do_notas(self, a, ask) -> str:
        files = self.notes()
        if not files:
            return "No tienes notas."
        bodies = [" ".join(p.read_text("utf-8", "replace").split())[:60] for p in files[:3]]
        return f"Tienes {len(files)}. " + ("Las últimas: " if len(files) > 1 else "") + "; ".join(bodies) + "."

    async def do_nota(self, a, ask) -> str:
        files = self.notes()
        return "Dice: " + " ".join(files[0].read_text("utf-8", "replace").split())[:200] if files else "No tienes notas."

    async def do_nota_borra(self, a, ask) -> str:
        files = self.notes()
        if not files:
            return "No tienes notas."
        body = " ".join(files[0].read_text("utf-8", "replace").split())[:50]
        if not await self.box.confirmed(ask, f"¿Mando a la papelera la nota «{body}»?"):
            return "Va, la dejo."
        await self.box.call(self.box.pc.trash, files[0])
        return "Listo, está en la papelera."

    async def do_dado(self, a, ask) -> str:
        return f"Salió {self.rng.randint(1, 6)}."

    async def do_moneda(self, a, ask) -> str:
        return f"Cayó {self.rng.choice(('águila', 'sol'))}."

    async def do_numero(self, a, ask) -> str:
        return f"El {self.rng.randint(int(a['low']), int(a['high']))}."

    async def do_micro(self, a, ask) -> str:
        on = bool(a.get("on"))
        if not on and not await self.box.confirmed(ask, "Si apago el micrófono yo tampoco te oigo. ¿Lo apago?"):
            return "Va, lo dejo prendido."
        try:
            await self.box.call(self.machine.microphone, on)
        except LookupError as e:
            raise self.fail(str(e)) from e
        return "Micrófono prendido." if on else "Micrófono apagado. Para prenderlo, escríbemelo."

    def until(self, at: str, loose: bool) -> float:
        now = self.box.now()
        h, m = map(int, at.split(":"))
        due = now.replace(hour=h, minute=m, second=0, microsecond=0)
        step = timedelta(hours=12 if loose and 1 <= h <= 12 else 24)
        while due <= now:
            due += step
        return (due - now).total_seconds() / 60

    async def do_apagado(self, a, ask) -> str:
        mins = self.until(str(a["at"]), bool(a.get("loose"))) if a.get("at") else float(a["minutes"])
        if not 1 <= mins <= MAX_LATER:
            raise self.fail("puede ser de 1 minuto a 24 horas")
        word = "reinicio" if a.get("action") == "restart" else "apago"
        if not await self.box.confirmed(ask, f"¿{word.capitalize()} la compu en {human(mins)}?"):
            return "Va, no la toco."
        if not await self.box.call(self.machine.shutdown, "/r" if word == "reinicio" else "/s", "/t", str(round(mins * 60))):
            raise self.fail("Windows no me dejó; quizá ya había un apagado puesto")
        return f"Listo, la {word} en {human(mins)}. Si te arrepientes, dime «cancela el apagado»."

    async def do_apagado_no(self, a, ask) -> str:
        return "Listo, ya no se apaga." if await self.box.call(self.machine.shutdown, "/a") else "No había ningún apagado puesto."

    async def do_pantalla(self, a, ask) -> str:
        await self.box.call(self.machine.screen_off)
        return "Pantalla apagada; mueve el mouse para prenderla."

    async def do_tema(self, a, ask) -> str:
        await self.box.call(self.machine.theme, bool(a.get("dark")))
        return "Listo, modo oscuro." if a.get("dark") else "Listo, modo claro."

    async def do_papelera(self, a, ask) -> str:
        if not await self.box.confirmed(ask, "¿Vacío la papelera? Eso ya no se recupera."):
            return "Va, la dejo."
        if not await self.box.call(self.machine.empty_bin):
            raise self.fail("Windows no me dejó vaciarla")
        return "Papelera vacía."

    async def do_captura(self, a, ask) -> str:
        pics = self.box.pc.folder("pictures")
        path = newest([pics / "Capturas del Sapo", pics / "Screenshots", pics / "Capturas de pantalla"])
        if path is None:
            raise self.fail("no hallé capturas")
        await self.box.call(self.box.pc.open_path, path)
        return "Aquí está la última captura."

    async def do_descarga(self, a, ask) -> str:
        folder = self.box.pc.folder("downloads")
        path = newest([folder])
        if path is None:
            raise self.fail("no hallé descargas")
        if path.suffix.lower() in RISKY:
            await self.box.call(self.box.pc.open_path, folder)
            return f"Lo último es {path.name}. Es un programa, así que solo te abrí la carpeta."
        await self.box.call(self.box.pc.open_path, path)
        return f"Abrí {path.name}."

    async def do_ajustes(self, a, ask) -> str:
        url, name = PAGES[a["page"]]
        await self.box.call(self.box.pc.open_path, url)
        return f"Eso no lo puedo mover yo solo, pero te abrí {name} en Configuración."

    async def active(self) -> Any:
        front = await self.box.call(self.machine.front)
        for w in await self.box.call(self.box.pc.windows):
            if w.hwnd == front:
                return w
        raise self.fail("no veo ninguna ventana al frente")

    async def do_pestana(self, a, ask) -> str:
        w = await self.active()
        if not w.process.lower().removesuffix(".exe").startswith(BROWSERS):
            raise self.fail("el navegador no está al frente")
        keys, said = {
            "nueva": ((0x11, 0x54), "Pestaña nueva."),
            "cierra": ((0x11, 0x57), "Pestaña cerrada."),
            "reabre": ((0x11, 0x10, 0x54), "Ahí está de vuelta."),
            "recarga": ((0x74,), "Recargada."),
            "atras": ((0x12, 0x25), "Regresé."),
        }[a["do"]]
        await self.box.call(self.box.pc.combo, *keys)
        return said

    async def do_ventana(self, a, ask) -> str:
        w = await self.box.target({"title": a["name"]}) if a.get("name") else await self.active()
        do, pc = a["do"], self.box.pc
        if do == "cierra":
            return (await self.box.close_window({"title": w.title}, ask)).removeprefix("ok: ").removeprefix("cancelado: ").capitalize() + "."
        if do in ("maximiza", "minimiza"):
            await self.box.call(pc.window_do, w.hwnd, "maximize" if do == "maximiza" else "minimize")
            return "Listo."
        old = await self.box.call(pc.window_rect, w.hwnd)
        here, all_areas = await self.box.call(self.machine.areas, w.hwnd)
        await self.box.call(pc.window_do, w.hwnd, "restore")
        if do == "monitor":
            others = [r for r in all_areas if r != here]
            if not others:
                raise self.fail("solo tienes un monitor")
            x, y, width, height = others[0]
            spot = (x, y, width, height)
        else:
            x, y, width, height = here
            half = width // 2
            spot = (x if do == "izquierda" else x + width - half, y, half, height)
        await self.box.call(pc.window_move, w.hwnd, *spot)

        async def back() -> None:
            await self.box.call(pc.window_move, w.hwnd, *old)

        self.box.pila.meter(f"la ventana {w.title} en su lugar de antes", back)
        return "Listo."

