"""Qué pasa en esta petición si un fragmento no responde (D20, issue #27).

Cada máquina tiene un fragmento completo y una copia de solo lectura del otro
(standby cluster). Si un fragmento no responde:
    - lectura  -> se lee de su copia y la respuesta lo dice en encabezados:
                  X-SIGAF-Origen: copia, X-SIGAF-Fragmento-Copia,
                  X-SIGAF-Replicado-Hasta y X-SIGAF-Ultimo-Contacto (ISO 8601)
    - escritura -> 503 siempre (CP): nunca se escribe en la copia
Si el dato no está en la copia: 503, no 404 (podría existir en el fragmento).

¿Lectura o escritura? Por el método HTTP (GET/HEAD = lectura). Además, las
búsquedas del enrutador en los dos fragmentos (en_todos: login, ubicar un
alumno o un grupo) siempre son lecturas, aunque la petición sea POST.

El estado vive en un ContextVar: lo crea el middleware al empezar la petición
y lo leen la capa de datos y el manejador de errores. FastAPI copia el contexto
al hilo que corre la ruta, y como el objeto es el mismo, lo que anota la capa de
datos lo ve el middleware al terminar.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import Request, Response

METODOS_DE_LECTURA = frozenset({"GET", "HEAD"})

ENCABEZADO_ORIGEN = "X-SIGAF-Origen"
ENCABEZADO_FRAGMENTO = "X-SIGAF-Fragmento-Copia"
ENCABEZADO_REPLICADO = "X-SIGAF-Replicado-Hasta"
ENCABEZADO_CONTACTO = "X-SIGAF-Ultimo-Contacto"
ENCABEZADOS_EXPUESTOS = (ENCABEZADO_ORIGEN, ENCABEZADO_FRAGMENTO,
                         ENCABEZADO_REPLICADO, ENCABEZADO_CONTACTO)


@dataclass(frozen=True)
class EstadoCopia:
    """Qué tan al día está la copia (sigaf.fn_estado_copia, db/13)."""

    replicado_hasta: datetime | None
    ultimo_contacto: datetime | None


@dataclass
class EstadoPeticion:
    solo_lectura: bool
    copias: dict[str, EstadoCopia] = field(default_factory=dict)   # fragmento -> estado

    def leyo_de_copia(self, fragmento: str, estado: EstadoCopia) -> None:
        self.copias[fragmento] = estado


_estado: ContextVar[EstadoPeticion | None] = ContextVar("sigaf_estado_peticion", default=None)


def estado_actual() -> EstadoPeticion | None:
    """None fuera de una petición HTTP (p. ej. al arrancar o en pruebas sin app)."""
    return _estado.get()


def es_solo_lectura() -> bool:
    estado = estado_actual()
    return estado is not None and estado.solo_lectura


def _iso(momento: datetime | None) -> str:
    return momento.isoformat() if momento is not None else ""


def _segundos(momento: datetime | None) -> float:
    return momento.timestamp() if momento is not None else float("-inf")


def encabezados_de_copia(estado: EstadoPeticion) -> dict[str, str]:
    if not estado.copias:
        return {}
    # Si se leyó de más de una copia (no debería pasar: cada máquina tiene una),
    # se informa la más atrasada.
    fragmento, copia = min(estado.copias.items(),
                           key=lambda par: _segundos(par[1].replicado_hasta))
    return {
        ENCABEZADO_ORIGEN: "copia",
        ENCABEZADO_FRAGMENTO: fragmento,
        ENCABEZADO_REPLICADO: _iso(copia.replicado_hasta),
        ENCABEZADO_CONTACTO: _iso(copia.ultimo_contacto),
    }


async def middleware_disponibilidad(
    request: Request, siguiente: Callable[[Request], Awaitable[Response]]
) -> Response:
    token = _estado.set(EstadoPeticion(solo_lectura=request.method in METODOS_DE_LECTURA))
    try:
        respuesta = await siguiente(request)
        estado = _estado.get()
        if estado is not None:
            respuesta.headers.update(encabezados_de_copia(estado))
        return respuesta
    finally:
        _estado.reset(token)
