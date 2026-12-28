VOWELS = frozenset("aeiou")
PAIRS = {
    frozenset(pair): cost
    for pair, cost in (("ou", 0.15), ("bp", 0.3), ("sx", 0.25), ("ei", 0.2), ("ao", 0.4), ("ae", 0.4), ("fp", 0.6), ("tp", 0.6))
}
WEAK = frozenset("ldrtnuisjk")
CALLS = ("oie", "oies")
CALL_LIMIT = 1.0
ALONE = 0.35
SPLIT = 0.25
FAIR = 60
REACH = 0.8
WORDS = frozenset(
    """
    abbott abe about abu acaba acabo acepto ahi al apa apoco apodo apollo apolo apos apoya apoyo apuro aqui asado asalto ave baba babor bebo bo bobo boo
    cabo cabos campo cap capa capas capaz capo cava cebolla cebollas celos cepillo cero cerro cha chad chale champan champu chan chao chapa chaparro
    chapman chase chau chava chaval chavo chavos chef chico chino chip chips chivo cho choco chulo chupa chupar cia ciao cita citas city civil daba
    dato debo echaba echado es esa escapa escapan escapar escape escapo ese eso espia esponja esposa esposas esposo esta estas esto estos estoy exito
    favor gato guapa guapo guapos ha hacia happy has hasta have hay haz hizo hubo huevo isabel jabon japon jefe la labio labor lapiz lava le llevo lo lobo
    chavo chavos chava chavas mapa mapas mato opio oppa osito oso pa pablo papa papas papel papi papito para pasa pasame pasas pase paso pato pavo pavos pepe pero pillo pobre
    poli pon pony popo por pos post pues rap rapido rato robo sa sabado sabados sabanas sabe sabeis sabelo sabemos saben saber saberlo sabes sabia sabian
    sabias sabido sabio sabios sabor sabores sabotaje sabra sabran sabras sabre sabria sabroso saca sacala sacalo sacame sacan sacar sacas sacate saco
    sacos said sake sal sala salas sale salen sales salgo sali salid salio salir sally salon salta salto saltos salud salva salvar salve salvo sam san
    sana sanar sano sanos santa santo santos sapea sapiens saque saquen saques sara sarah satan saturno saul sauna savage savannah say scott se sea seamos
    seca seco secos see segun sello sellos seno senor senos sentado sento seok sepa sepamos sepan separa separar separe sepas sesos set seul sexo sexto
    shaw she shepherd si sido sigo silla sillon simon sino sip sirvo sitio sitios skip so soborno sofa sois sol sola solo solos solto somos son sonny sono
    soo sopa sopas sophia sophie sopla soplo soplon soporta soportar soporte soporto sorbo sos south soy spa spanish spike spray st stop su suave suaves
    suba suban subas sube suben subes subi subio subir subo sudor sully sumo sun supe super supera supo supone suponer supongo suponia supuse sur sus
    sutton suyo suyos swat tapa tapo tipo tipos topo trapo usa usaba usaban usado usados usamos usaron uso vapor xavier zane zapatillas zapatito zapato
    zapatos zar zero zeus zorro zumo
    """.split()
)

PEOPLE = frozenset("chavo chavos chava chavas chaval chico jefe pablo papa papi papito pepe saul sara sarah guapo guapa isabel santos sophia simon".split())

SHARDS = frozenset("ap app apo appo apu appu apple aple apos".split())
BROKEN = 0.55


def swap(a: str, b: str) -> float:
    if a == b:
        return 0.0
    return PAIRS.get(frozenset((a, b)), 0.5 if a in VOWELS and b in VOWELS else 1.0)


def distance(heard: str, target: str) -> float:
    prev = [0.0]
    for c in target:
        prev.append(prev[-1] + (0.45 if c in VOWELS else 0.9))
    for a in heard:
        extra = 0.4 if a in VOWELS else 0.7
        row = [prev[0] + extra]
        for j, b in enumerate(target):
            tail = (0.2 if a in WEAK else 0.5) if j == len(target) - 1 else extra
            row.append(min(prev[j] + swap(a, b), prev[j + 1] + tail, row[j] + (0.45 if b in VOWELS else 0.9)))
        prev = row
    return prev[-1]


def calling(heard: str) -> bool:
    return len(heard) > 1 and min(distance(heard, c) for c in CALLS) <= CALL_LIMIT


def limit(sense: int) -> float:
    return REACH * max(0, min(100, sense)) / FAIR


def broken(words: list[str], sounds: list[str]) -> int:
    for i in range(min(2, len(words) - 1)):
        if sounds[i].endswith("oies") and words[i + 1] in SHARDS:
            return i + 2
        if sounds[i].endswith("oie") and words[i + 1] == "es" and i + 2 < len(words) and words[i + 2] in SHARDS:
            return i + 3
    return 0


def closest(words: list[str], sounds: list[str], name: str) -> tuple[float, int, int, bool]:
    best = (9.0, 0, 0, False)
    for start in range(min(4, len(words))):
        called = start > 0 and (calling(sounds[start - 1]) or calling("".join(sounds[max(0, start - 2) : start])))
        if start and not called:
            continue
        for end in (start + 1, start + 2):
            window = words[start:end]
            if len(window) < end - start or all(w in WORDS for w in window) or (len(window) == 2 and len(window[1]) > 4):
                continue
            cost = distance("".join(sounds[start:end]), name) + (SPLIT if len(window) == 2 else 0.0) + (0.0 if called else ALONE)
            if cost < best[0]:
                best = (cost, start, end, called)
    end = broken(words, sounds) if name == "sapo" else 0
    return (BROKEN, 1, end, True) if end and BROKEN < best[0] else best


def denies(words: list[str], sounds: list[str], known: frozenset[str] = WORDS) -> bool:
    return not broken(words, sounds) and any(calling(sounds[i]) and words[i + 1] in known for i in range(min(2, len(words) - 1)))
