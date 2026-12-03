"""Conexión a PostgreSQL con DB-API 2.0 (psycopg 3), pool y transacciones.

Cada operación de la API corre en UNA transacción, con una conexión prestada
del pool:
    - si todo sale bien  -> commit
    - si algo falla      -> rollback y la base queda como estaba
    - siempre            -> la conexión regresa al pool

Al iniciar la transacción se ponen en la sesión, con set_config(..., true)
(true = solo dura esta transacción; al reutilizar la conexión del pool no
queda nada de la petición anterior):
    - search_path = sigaf, public
    - las llaves de cifrado y seudonimización (vienen de variables de entorno)
    - las variables de la persona autenticada (p. ej. sigaf.alumno_sesion)
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Protocol, TypeVar

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from ..config import Configuracion
from ..dominio.personas import Persona
from .disponibilidad import es_solo_lectura
from .errores import traducir_error_bd

T = TypeVar("T")


# Antes de COMMIT o PREPARE TRANSACTION se quita el statement_timeout (D20). Si se
# venciera mientras PostgreSQL espera a la réplica síncrona, cancelaría la espera y
# el commit quedaría hecho SOLO en el primario, y la API lo vería como éxito: eso
# rompe CP (D5). Un corte de red en ese momento lo detectan keepalives y
# tcp_user_timeout (config.py); con la réplica local caída, se espera, como siempre.
SQL_SIN_LIMITE_AL_CONFIRMAR = "SELECT set_config('statement_timeout', '0', true)"


class FuenteDeConexiones(Protocol):
    """Lo único que BaseDeDatos necesita de un pool (en pruebas, uno falso)."""

    def getconn(self) -> psycopg.Connection: ...

    def putconn(self, conexion: psycopg.Connection) -> None: ...


def crear_pool(config: Configuracion) -> ConnectionPool:
    """Pool de conexiones de sigaf_api_svc. Se abre y cierra en el lifespan de la app."""
    return ConnectionPool(
        config.dsn,
        min_size=1,
        max_size=config.db_pool_max,
        open=False,
        name="sigaf_api",
        check=ConnectionPool.check_connection,   # descarta conexiones caídas antes de prestarlas
        # Si el fragmento no responde, getconn() se rinde rápido (PoolTimeout) en lugar
        # de dejar colgada la petición 30 s (D20). Con connect_timeout en el dsn.
        timeout=config.db_timeout,
    )


class TransaccionGlobal:
    """Una transacción que abarca todos los fragmentos (#62).

    Sirve para las tablas REPLICADAS (usuario está completo en A y en B): un alta o
    una baja se escribe en todos los fragmentos o en ninguno.
        en(centro)    -> cursor del fragmento de ese centro (alumno, profesor, grupo)
        otros(centro) -> cursores de los demás fragmentos (la copia de usuario)
        todos()       -> cursores de todos los fragmentos, en orden (cambios a usuario)
    Con una sola base, en() y todos() dan el mismo cursor y todo es una transacción normal.
    """

    def __init__(self, cursores: dict[str, Any], fragmento_de: Callable[[int], str]) -> None:
        self._cursores = cursores
        self._fragmento_de = fragmento_de

    def en(self, centro_academico_id: int) -> psycopg.Cursor:
        return self._cursores[self._fragmento_de(centro_academico_id)]

    def todos(self) -> list[psycopg.Cursor]:
        return [self._cursores[nombre] for nombre in sorted(self._cursores)]

    def otros(self, centro_academico_id: int) -> list[psycopg.Cursor]:
        """Los fragmentos que NO son el del centro (con una sola base, ninguno)."""
        propio = self._fragmento_de(centro_academico_id)
        return [self._cursores[nombre] for nombre in sorted(self._cursores) if nombre != propio]


UNICA = "unica"   # nombre del "fragmento" cuando la base no está fragmentada


class BaseDeDatos:
    def __init__(self, config: Configuracion, pool: FuenteDeConexiones) -> None:
        self._config = config
        self._pool = pool

    def pool_para(self, centro_academico_id: int | None = None) -> FuenteDeConexiones:
        """Punto de extensión para el enrutador por centro (issue #6 de alex).

        Hoy hay un solo pool. El enrutador sobrescribe este método para elegir
        el pool del fragmento A o B según directorio_fragmento.
        """
        return self._pool

    def _variables_de_sesion(self, persona: Persona | None) -> dict[str, str]:
        variables = {
            "search_path": "sigaf, public",
            "sigaf.llave_datos": self._config.llave_datos,
            "sigaf.llave_seudonimo": self._config.llave_seudonimo,
            # Una sentencia que tarda más (p. ej. la VPN se cortó) se cancela: 503 (D20).
            "statement_timeout": f"{self._config.db_statement_timeout}s",
        }
        if persona is not None:
            variables.update(persona.variables_de_sesion())
        return variables

    def prestar(
        self, centro_academico_id: int | None, solo_lectura: bool
    ) -> tuple[FuenteDeConexiones, psycopg.Connection]:
        """Pool y conexión para la transacción. Con una sola base, la de siempre.

        BaseDistribuida (enrutador.py) lo sobrescribe: si el fragmento no responde
        y es lectura, presta una conexión de la copia (D20).
        """
        pool = self.pool_para(centro_academico_id)
        return pool, pool.getconn()

    @contextmanager
    def transaccion(
        self, persona: Persona | None = None, centro_academico_id: int | None = None,
        solo_lectura: bool | None = None,
    ) -> Iterator[psycopg.Cursor]:
        """solo_lectura: None = lo decide la petición (GET/HEAD, ver disponibilidad.py)."""
        # Fragmento: el centro explícito o, si no se da, el de la persona autenticada
        # (shard key). Sin ninguno de los dos, catálogos: cualquier fragmento sirve.
        if centro_academico_id is None and persona is not None:
            centro_academico_id = persona.centro_academico_id
        if solo_lectura is None:
            solo_lectura = es_solo_lectura()
        pool, conexion = self.prestar(centro_academico_id, solo_lectura)
        try:
            with conexion.cursor(row_factory=dict_row) as cur:   # filas como dict
                self._preparar_sesion(cur, persona)
                yield cur
                cur.execute(SQL_SIN_LIMITE_AL_CONFIRMAR)
        except psycopg.Error as error:
            conexion.rollback()
            traducido = traducir_error_bd(error)
            if traducido is None:
                raise
            raise traducido from error
        except BaseException:   # cualquier otra cosa (incluso Ctrl+C): rollback y se propaga
            conexion.rollback()
            raise
        else:
            conexion.commit()
        finally:
            pool.putconn(conexion)   # siempre regresa al pool (si quedó rota, el pool la descarta)

    def _preparar_sesion(self, cur: psycopg.Cursor, persona: Persona | None) -> None:
        for nombre, valor in self._variables_de_sesion(persona).items():
            # Parámetros %s: el driver manda los valores aparte (nada de f-strings en SQL).
            cur.execute("SELECT set_config(%s, %s, true)", (nombre, valor))

    @contextmanager
    def transaccion_global(self, persona: Persona | None = None) -> Iterator[TransaccionGlobal]:
        """Con una sola base no hay nada que coordinar: es una transacción normal.

        BaseDistribuida (enrutador.py) la sobrescribe con commit en dos fases (2PC).
        """
        with self.transaccion(persona) as cur:
            yield TransaccionGlobal({UNICA: cur}, lambda _centro: UNICA)

    def en_todos(
        self, consulta: Callable[[psycopg.Cursor], list[T]], persona: Persona | None = None
    ) -> list[T]:
        """Corre la consulta "en todos los fragmentos". Con una sola base, son uno: la base.

        BaseDistribuida (enrutador.py) lo sobrescribe para correrla en A y en B. Así quien
        llama no necesita saber si la base está fragmentada (issue #11: el login busca al
        alumno o al profesor sin conocer su centro).
        """
        with self.transaccion(persona) as cur:
            return list(consulta(cur))
