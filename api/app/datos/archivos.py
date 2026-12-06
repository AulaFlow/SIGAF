"""Archivos de las entregas en disco (issue #29).

La base solo guarda la ruta, el tamaño y el tipo; el archivo vive en una carpeta de la
API (en Docker, el volumen "entregas"). Reglas:

- El tipo se decide por los primeros bytes del archivo ("firma mágica"), no por el
  nombre ni por el Content-Type que manda el cliente: esos dos se pueden falsificar.
- El nombre lo pone la API (uuid4). Nunca se usa el nombre del cliente: así no hay
  "../" ni datos personales en el disco.
- Se escribe primero a un temporal y se renombra al final: si algo falla a la mitad
  no queda un archivo cortado con nombre válido.
- Toda ruta que llega de la base se revisa: debe quedar DENTRO de la carpeta raíz.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ..dominio.excepciones import ArchivoMuyGrandeError, TipoDeArchivoNoPermitidoError
from ..esquemas.entregas import TAMANO_MAXIMO_BYTES

TAMANO_BLOQUE = 1024 * 1024          # se copia de 1 MB en 1 MB (nunca todo en memoria)

# Firma mágica -> (tipo MIME, extensión). JPEG, PNG y PDF, como pide el issue.
FIRMAS: tuple[tuple[bytes, str, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"%PDF-", "application/pdf", "pdf"),
)
LARGO_FIRMA = max(len(firma) for firma, _, _ in FIRMAS)
EXTENSIONES = {tipo: ext for _, tipo, ext in FIRMAS}


def tipo_por_firma(inicio: bytes) -> tuple[str, str]:
    """(tipo MIME, extensión) según los primeros bytes, o TipoDeArchivoNoPermitidoError."""
    for firma, tipo, extension in FIRMAS:
        if inicio.startswith(firma):
            return tipo, extension
    raise TipoDeArchivoNoPermitidoError("Solo se aceptan imágenes JPEG o PNG y archivos PDF")


@dataclass(frozen=True)
class ArchivoGuardado:
    ruta: str          # relativa a la raíz, p. ej. "5/3f2a...c1.jpg" (la que va a la base)
    tamano_bytes: int
    tipo: str


@dataclass(frozen=True)
class ArchivoParaDescargar:
    ruta: Path         # absoluta, dentro de la raíz
    tipo: str
    nombre: str        # el que verá quien lo descarga, p. ej. "entrega_9.jpg"


class AlmacenDeArchivos:
    def __init__(self, raiz: Path, tamano_maximo: int = TAMANO_MAXIMO_BYTES) -> None:
        self._raiz = raiz
        self._maximo = tamano_maximo

    def guardar(self, carpeta: str, origen: BinaryIO) -> ArchivoGuardado:
        """Copia `origen` a <raiz>/<carpeta>/<uuid>.<ext> y regresa sus metadatos.

        Lanza TipoDeArchivoNoPermitidoError (vacío o de otro tipo) o
        ArchivoMuyGrandeError (pasa del máximo); en los dos casos no deja nada en disco.
        """
        destino = self._dentro_de_la_raiz(carpeta)
        destino.mkdir(parents=True, exist_ok=True)
        temporal = destino / f".{uuid.uuid4().hex}.subiendo"
        try:
            primero = origen.read(TAMANO_BLOQUE)
            tipo, extension = tipo_por_firma(primero[:LARGO_FIRMA])
            tamano = 0
            # 0o640: lo lee y escribe solo el usuario de la API (y su grupo lo lee).
            with os.fdopen(os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640),
                           "wb") as salida:
                bloque = primero
                while bloque:
                    tamano += len(bloque)
                    if tamano > self._maximo:
                        raise ArchivoMuyGrandeError("El archivo pasa de 50 MB")
                    salida.write(bloque)
                    bloque = origen.read(TAMANO_BLOQUE)
            final = destino / f"{uuid.uuid4().hex}.{extension}"
            os.replace(temporal, final)
        finally:
            temporal.unlink(missing_ok=True)   # tras os.replace ya no existe: no hace nada
        return ArchivoGuardado(f"{carpeta}/{final.name}", tamano, tipo)

    def borrar(self, ruta: str) -> None:
        """Borra un archivo guardado (si la base rechazó la entrega). Si no existe, nada."""
        self._dentro_de_la_raiz(ruta).unlink(missing_ok=True)

    def abrir(self, ruta: str) -> Path | None:
        """Ruta absoluta del archivo, o None si no está en disco.

        Las entregas viejas (antes del #29) tienen una ruta que escribió el cliente y
        nunca se subió; para esas también regresa None."""
        try:
            completa = self._dentro_de_la_raiz(ruta)
        except ValueError:
            return None
        return completa if completa.is_file() else None

    def _dentro_de_la_raiz(self, ruta: str) -> Path:
        raiz = self._raiz.resolve()
        completa = (raiz / ruta).resolve()
        if not completa.is_relative_to(raiz) or completa == raiz:
            # No debería pasar (las rutas las arma la API), pero si llega una ruta rara de
            # la base no se sale de la carpeta. ValueError: si pasa al guardar es un bug (500).
            raise ValueError("Ruta de archivo fuera de la carpeta de entregas")
        return completa
