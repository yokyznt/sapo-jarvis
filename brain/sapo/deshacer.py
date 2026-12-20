from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

TAM = 10


@dataclass
class Accion:
    texto: str
    inversa: Callable[[], Awaitable[None]] | None = None


class Pila:
    def __init__(self, tam: int = TAM) -> None:
        self.items: deque[Accion] = deque(maxlen=tam)

    def __len__(self) -> int:
        return len(self.items)

    def meter(self, texto: str, inversa: Callable[[], Awaitable[None]] | None = None) -> None:
        self.items.append(Accion(texto, inversa))

    def sacar(self) -> Accion | None:
        return self.items.pop() if self.items else None
