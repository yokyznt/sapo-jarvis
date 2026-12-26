import re
import unicodedata

LAUGH = re.compile(r"^(?:ja|je|ji|jo|croac|cro|zz+|ha|he)+$")
STOP = re.compile(r"[.!?…]")
WORDS = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


def fold(word: str) -> str:
    t = unicodedata.normalize("NFD", word.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn" or c == "\u0303")


def spans(text: str) -> list[tuple[str, int, int]]:
    return [(fold(m.group()), m.start(), m.end()) for m in WORDS.finditer(text)]


def named(text: str, found: list[tuple[str, int, int]], i: int, j: int) -> bool:
    return i > 0 and text[found[i][1]].isupper() and text[found[j][1]].isupper()


def plain(run: list[str]) -> bool:
    return not any(any(c.isdigit() for c in w) or LAUGH.match(w) for w in run)


def joined(text: str, found: list[tuple[str, int, int]], i: int, size: int) -> bool:
    if size == 1 and found[i][0] == "no" and i and found[i - 1][0] == "si":
        return False
    if not STOP.search(text[found[i + size - 1][2] : found[i + size][1]]):
        return True
    before = text[found[i - 1][2] : found[i][1]] if i else "."
    last = i + 2 * size
    after = text[found[last - 1][2] : found[last][1]] if last < len(found) else "."
    return bool(STOP.search(before) and STOP.search(after))


def smooth(text: str) -> str:
    size = 8
    while size:
        found = spans(text)
        keys = [w for w, _, _ in found]
        hit = next((i for i in range(len(keys) - 2 * size + 1) if keys[i : i + size] == keys[i + size : i + 2 * size] and plain(keys[i : i + size]) and joined(text, found, i, size) and not (size == 1 and named(text, found, i, i + 1))), None)
        if hit is None:
            size -= 1
            continue
        head, tail = text[: found[hit + size - 1][2]], text[found[hit + 2 * size - 1][2] :]
        text = head + tail
    return text


class Once:
    def __init__(self) -> None:
        self.said: list[list[str]] = []

    def known(self, keys: list[str]) -> bool:
        if len(keys) < 2:
            return bool(self.said) and self.said[-1] == keys and plain(keys)
        core = [w for w in keys if len(w) > 3 or w.isdigit()]
        for old in self.said:
            if old == keys:
                return True
            if len(core) >= 2 and core == [w for w in old if len(w) > 3 or w.isdigit()] and ("no" in old) == ("no" in keys):
                return True
        return False

    def __call__(self, part: str) -> str:
        part = smooth(part)
        found = spans(part)
        keys = [w for w, _, _ in found]
        if not keys:
            return part
        if self.known(keys):
            return ""
        last = self.said[-1] if self.said else []
        for size in range(min(len(last), len(keys) - 1, 8), 1, -1):
            if last[-size:] == keys[:size] and plain(keys[:size]):
                part = part[found[size][1] :]
                keys = keys[size:]
                break
        self.said.append(keys)
        return part


SENTENCE = re.compile(r"(?<=[.!?…])\s+")


def once(text: str) -> str:
    fresh = Once()
    return " ".join(p for p in (fresh(s) for s in SENTENCE.split(text)) if p)
