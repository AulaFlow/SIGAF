"""Enrutador por centro académico (issue #6).

La base está partida en dos fragmentos por centro_academico_id (la shard key):
    A = CCB, CCSH, CCA      B = CCEA, CCS, CCDC      (reparto provisional, issue #4)

El reparto NO está escrito aquí: se lee de la tabla directorio_fragmento al
arrancar la API. Si el equipo cambia el reparto, solo se actualiza la tabla.

Reglas (decisión del equipo, CAP: CP en lo académico):
    - con centro      -> primario del fragmento de ese centro (lee y escribe)
    - sin centro      -> catálogos replicados: cualquier fragmento sirve, se usa el primero
    - "de todos"      -> en_todos(): corre la consulta en cada fragmento y junta resultados
Las réplicas no se usan para escribir; quedan como respaldo (failover en el issue #9).

Un fragmento por máquina (D20, issue #27):
    - "sin centro" va al fragmento LOCAL de esta API (SIGAF_FRAGMENTO_LOCAL): login,
      catálogos y bitácora de accesos siguen aunque la otra máquina no responda.
    - Si un fragmento no responde: la lectura va a su copia (SIGAF_DB_COPIAS) y la
      escritura responde 503 (FragmentoNoDisponibleError). Ver disponibilidad.py.
    - en_todos() siempre es lectura: si un fragmento no responde, busca en su copia.

Tablas replicadas (usuario) y commit en dos fases (2PC, issue #62):
    transaccion_global() abre una transacción en CADA fragmento y al final:
        registro: inserta el gid en sigaf.decision_2pc de A, dentro de la transacción de A
        fase 1: PREPARE TRANSACTION en A y luego en B (cada uno promete que puede confirmar)
        fase 2: si los dos prometieron, COMMIT PREPARED en A y luego en B
    Si algo falla antes de la fase 2, ROLLBACK (PREPARED) en orden inverso: B y luego A.
    El commit de A es LA decisión: la fila de decision_2pc existe si y solo si A
    confirmó (db/14). Si la API se cae o la VPN se corta a la mitad, recuperar_2pc()
    decide con esa fila: si está en A -> se confirma en todos; si no está -> nadie
    confirmó y se revierte en todos. (Antes se deducía de "A ya no la tiene
    preparada", y fallaba si la conexión se cortaba justo después del PREPARE de B.)
    Dos APIs (Mac y Fedora, D20): el gid lleva SIGAF_API_ID y cada API solo
    recupera las suyas. Se revisa al arrancar y cada minuto (recuperar_cada()).
    Necesita max_prepared_transactions > 0 en PostgreSQL (db/patroni/entrypoint.sh).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

import psycopg
from psycopg.rows import dict_row

from ..config import Configuracion
from ..dominio.excepciones import (
    ConfirmacionInciertaError,
    FragmentoNoDisponibleError,
    ServicioNoDisponibleError,
)
from ..dominio.personas import Persona
from .disponibilidad import EstadoCopia, estado_actual
from .errores import traducir_error_bd
from .postgres import (
    SQL_SIN_LIMITE_AL_CONFIRMAR,
    BaseDeDatos,
    FuenteDeConexiones,
    TransaccionGlobal,
)

T = TypeVar("T")
log = logging.getLogger("sigaf.api")

PREFIJO_2PC = "sigaf2pc-"                 # así recuperar_2pc() solo toca las nuestras
ANTIGUEDAD_RECUPERAR = timedelta(minutes=1)   # una más nueva puede seguir en curso
RECUPERAR_CADA_SEGUNDOS = 60
SQL_REGISTRAR_DECISION = "INSERT INTO sigaf.decision_2pc (gid) VALUES (%s)"
SQL_DECISIONES = "SELECT gid FROM sigaf.decision_2pc WHERE gid = ANY(%s)"
# Las filas viejas ya no sirven, salvo las de un gid que siga preparado en algún lado.
SQL_LIMPIAR_DECISIONES = (
    "DELETE FROM sigaf.decision_2pc WHERE starts_with(gid, %s) "
    "AND creada_en < now() - interval '1 hour' AND NOT (gid = ANY(%s))"
)

SQL_ESTADO_COPIA = "SELECT replicado_hasta, ultimo_contacto FROM sigaf.fn_estado_copia()"

SQL_DIRECTORIO = (
    "SELECT centro_academico_id, fragmento, host_primario, host_replica "
    "FROM sigaf.directorio_fragmento ORDER BY centro_academico_id"
)


class CentroDesconocidoError(LookupError):
    """El centro no aparece en directorio_fragmento: no sabemos a qué fragmento va."""

    def __init__(self, centro_academico_id: int) -> None:
        super().__init__(f"El centro {centro_academico_id} no está en directorio_fragmento")
        self.centro_academico_id = centro_academico_id


class DirectorioInvalidoError(ValueError):
    """directorio_fragmento tiene datos que no cuadran (p. ej. un fragmento con dos primarios)."""


@dataclass(frozen=True)
class Nodo:
    """Dirección de una base, como viene en directorio_fragmento: 'host:puerto'."""

    host: str
    puerto: int

    @classmethod
    def desde_texto(cls, texto: str) -> Nodo:
        host, separador, puerto = texto.strip().rpartition(":")
        if not separador or not host:
            return cls(texto.strip(), 5432)          # sin puerto: el de siempre
        if not puerto.isdigit() or not 1 <= int(puerto) <= 65535:
            raise DirectorioInvalidoError(f"Puerto inválido en '{texto}'")
        return cls(host, int(puerto))


@dataclass(frozen=True)
class Fragmento:
    nombre: str                      # 'A' o 'B'
    primario: Nodo
    replica: Nodo
    centros: tuple[int, ...]


def armar_fragmentos(filas: list[tuple[Any, ...]]) -> dict[str, Fragmento]:
    centros: dict[str, list[int]] = {}
    nodos: dict[str, tuple[str, str]] = {}
    for centro_id, fragmento, host_primario, host_replica in filas:
        nombre = str(fragmento).strip()
        par = (host_primario.strip(), host_replica.strip())
        if nodos.setdefault(nombre, par) != par:
            raise DirectorioInvalidoError(
                f"El fragmento {nombre} tiene más de un primario/réplica en el directorio"
            )
        centros.setdefault(nombre, []).append(int(centro_id))
    return {
        nombre: Fragmento(
            nombre=nombre,
            primario=Nodo.desde_texto(nodos[nombre][0]),
            replica=Nodo.desde_texto(nodos[nombre][1]),
            centros=tuple(centros[nombre]),
        )
        for nombre in sorted(centros)
    }


class Enrutador:
    """Sabe a qué fragmento va cada centro y qué pool usar para cada fragmento."""

    def __init__(
        self, fragmentos: Mapping[str, Fragmento], pools: Mapping[str, FuenteDeConexiones],
        local: str | None = None,
    ) -> None:
        if not fragmentos:
            raise DirectorioInvalidoError("directorio_fragmento está vacío")
        faltan = set(fragmentos) - set(pools)
        if faltan:
            raise DirectorioInvalidoError(f"Falta el pool de: {', '.join(sorted(faltan))}")
        if local is not None and local not in fragmentos:
            raise DirectorioInvalidoError(f"El fragmento local {local} no está en el directorio")
        self.local = local
        self.fragmentos = dict(fragmentos)
        self._pools = dict(pools)
        self._centro_a_fragmento = {
            centro: f.nombre for f in self.fragmentos.values() for centro in f.centros
        }

    def fragmento_de(self, centro_academico_id: int) -> str:
        try:
            return self._centro_a_fragmento[centro_academico_id]
        except KeyError:
            raise CentroDesconocidoError(centro_academico_id) from None

    def fragmento_para(self, centro_academico_id: int | None = None) -> str:
        if centro_academico_id is None:
            # Catálogos replicados: cualquiera sirve; el de esta máquina si se configuró (D20).
            return self.local or self.nombres()[0]
        return self.fragmento_de(centro_academico_id)

    def pool_para(self, centro_academico_id: int | None = None) -> FuenteDeConexiones:
        return self._pools[self.fragmento_para(centro_academico_id)]

    def nombres(self) -> list[str]:
        return sorted(self.fragmentos)

    def pool_de_fragmento(self, nombre: str) -> FuenteDeConexiones:
        return self._pools[nombre]


class BaseDistribuida(BaseDeDatos):
    """BaseDeDatos que elige el fragmento según el centro (usa el enchufe pool_para)."""

    def __init__(
        self, config: Configuracion, enrutador: Enrutador,
        copias: Mapping[str, FuenteDeConexiones] | None = None,
    ) -> None:
        super().__init__(config, enrutador.pool_para(None))
        self.enrutador = enrutador
        self._copias = dict(copias or {})   # fragmento -> pool de su copia (D20)

    def pool_para(self, centro_academico_id: int | None = None) -> FuenteDeConexiones:
        return self.enrutador.pool_para(centro_academico_id)

    def prestar(
        self, centro_academico_id: int | None, solo_lectura: bool
    ) -> tuple[FuenteDeConexiones, psycopg.Connection]:
        """Conexión al primario del fragmento; si no responde, la decisión de D20:
        lectura -> copia (marcada en la respuesta); escritura -> 503."""
        nombre = self.enrutador.fragmento_para(centro_academico_id)
        pool = self.enrutador.pool_de_fragmento(nombre)
        try:
            return pool, pool.getconn()
        except psycopg.OperationalError:    # incluye PoolTimeout: no respondió a tiempo
            log.warning("El fragmento %s no responde (%s)", nombre,
                        "lectura" if solo_lectura else "escritura")
            if not solo_lectura:
                raise FragmentoNoDisponibleError(nombre, escritura=True) from None
            return self._prestar_copia(nombre)

    def _prestar_copia(self, nombre: str) -> tuple[FuenteDeConexiones, psycopg.Connection]:
        copia = self._copias.get(nombre)
        if copia is None:
            raise FragmentoNoDisponibleError(nombre, escritura=False)
        try:
            conexion = copia.getconn()
        except psycopg.OperationalError:
            raise FragmentoNoDisponibleError(nombre, escritura=False) from None
        try:
            with conexion.cursor() as cur:
                cur.execute(SQL_ESTADO_COPIA)
                replicado_hasta, ultimo_contacto = cur.fetchone()
        except psycopg.Error:
            conexion.rollback()
            copia.putconn(conexion)
            raise FragmentoNoDisponibleError(nombre, escritura=False) from None
        estado = estado_actual()
        if estado is not None:
            estado.leyo_de_copia(nombre, EstadoCopia(replicado_hasta, ultimo_contacto))
        return copia, conexion

    @contextmanager
    def transaccion_en_fragmento(
        self, fragmento: str, persona: Persona | None = None, solo_lectura: bool | None = None
    ) -> Iterator[psycopg.Cursor]:
        """Una transacción en un fragmento concreto (la usa en_todos)."""
        centro = self.enrutador.fragmentos[fragmento].centros[0]
        with self.transaccion(persona, centro_academico_id=centro,
                              solo_lectura=solo_lectura) as cur:
            yield cur

    def en_todos(
        self, consulta: Callable[[psycopg.Cursor], list[T]], persona: Persona | None = None
    ) -> list[T]:
        """Corre la misma consulta en cada fragmento y junta los resultados (A y luego B).

        Cada fragmento va en su propia transacción: si uno falla, se lanza el error
        y no se regresan resultados a medias. Siempre es lectura (D20): si un
        fragmento no responde se busca en su copia, aunque la petición sea POST.
        """
        resultados: list[T] = []
        for nombre in self.enrutador.nombres():
            with self.transaccion_en_fragmento(nombre, persona, solo_lectura=True) as cur:
                resultados.extend(consulta(cur))
        return resultados

    def prefijo_2pc(self) -> str:
        """Prefijo de los gid de ESTA API: sigaf2pc-<SIGAF_API_ID>-"""
        return f"{PREFIJO_2PC}{self._config.api_id}-"

    @contextmanager
    def transaccion_global(self, persona: Persona | None = None) -> Iterator[TransaccionGlobal]:
        """Commit en dos fases (2PC) sobre todos los fragmentos (ver el inicio del archivo)."""
        gid = f"{self.prefijo_2pc()}{uuid.uuid4().hex}"   # mismo id en A y en B
        nombres = self.enrutador.nombres()
        prestadas: list[tuple[FuenteDeConexiones, Any]] = []
        iniciadas: list[Any] = []                   # en orden: A, B
        cursores: dict[str, Any] = {}
        en_curso: str | None = None                 # fragmento con el que se está hablando
        try:
            for nombre in nombres:
                en_curso = nombre
                pool = self.enrutador.pool_de_fragmento(nombre)
                try:
                    conexion = pool.getconn()
                except psycopg.OperationalError:
                    # Todo o nada (#62) y CP (D20): sin un fragmento no se escribe en ninguno.
                    raise FragmentoNoDisponibleError(nombre, escritura=True) from None
                prestadas.append((pool, conexion))
                conexion.tpc_begin(gid)
                iniciadas.append(conexion)
                cursores[nombre] = conexion.cursor(row_factory=dict_row)
                self._preparar_sesion(cursores[nombre], persona)
            en_curso = None                         # el cuerpo usa cualquiera de los dos
            yield TransaccionGlobal(cursores, self.enrutador.fragmento_de)
            en_curso = nombres[0]
            cursores[nombres[0]].execute(SQL_REGISTRAR_DECISION, (gid,))   # ver db/14
            for nombre, conexion in zip(nombres, iniciadas, strict=True):   # fase 1: A y B
                en_curso = nombre
                cursores[nombre].execute(SQL_SIN_LIMITE_AL_CONFIRMAR)
                conexion.tpc_prepare()
        except psycopg.Error as error:
            self._revertir(iniciadas, gid)
            traducido = traducir_error_bd(error)
            if traducido is None:
                raise
            if type(traducido) is ServicioNoDisponibleError and en_curso is not None:
                traducido = FragmentoNoDisponibleError(en_curso, escritura=True)
            raise traducido from error
        except BaseException:
            self._revertir(iniciadas, gid)
            raise
        else:
            self._confirmar(iniciadas, gid)          # fase 2
        finally:
            for cur in cursores.values():
                cur.close()
            for pool, conexion in prestadas:
                pool.putconn(conexion)

    @staticmethod
    def _revertir(iniciadas: list[Any], gid: str) -> None:
        """B y luego A (ver recuperar_2pc)."""
        for conexion in reversed(iniciadas):
            try:
                conexion.tpc_rollback()
            except psycopg.Error:
                log.exception("2PC %s: no se pudo revertir; lo hará recuperar_2pc", gid)

    @staticmethod
    def _confirmar(iniciadas: list[Any], gid: str) -> None:
        primera, *resto = iniciadas
        try:
            primera.tpc_commit()
        except psycopg.Error as error:
            # No sabemos si A confirmó. recuperar_2pc() lo deja igual en todos: con la
            # fila de decision_2pc en A se confirma, sin ella se revierte.
            log.exception("2PC %s: no se sabe si A confirmó; lo resuelve recuperar_2pc", gid)
            raise ConfirmacionInciertaError() from error
        for conexion in resto:
            try:
                conexion.tpc_commit()
            except psycopg.Error:
                # A ya confirmó: la decisión es "sí". Lo pendiente lo termina recuperar_2pc.
                log.exception("2PC %s: falta confirmar un fragmento; lo hará recuperar_2pc",
                              gid)

    def recuperar_2pc(self, ahora: datetime | None = None) -> dict[str, int]:
        """Termina las transacciones 2PC de ESTA API que quedaron preparadas.

        Regla: si el gid está en sigaf.decision_2pc del primer fragmento, A confirmó
        -> se confirma en los demás; si no está, nadie confirmó -> se revierte en
        todos. Solo toca las de esta API (prefijo con SIGAF_API_ID) con más de un
        minuto. Si algún fragmento no responde, no toca nada: lo intenta la próxima vez.
        """
        limite = (ahora or datetime.now(UTC)) - ANTIGUEDAD_RECUPERAR
        prefijo = self.prefijo_2pc()
        nombres = self.enrutador.nombres()
        conexiones: dict[str, tuple[FuenteDeConexiones, Any]] = {}
        propias: set[str] = set()                    # todas las de esta API, de cualquier edad
        pendientes: dict[str, dict[str, Any]] = {}   # gid -> {fragmento: xid}
        resultado = {"confirmadas": 0, "revertidas": 0}
        try:
            for nombre in nombres:
                pool = self.enrutador.pool_de_fragmento(nombre)
                try:
                    conexion = pool.getconn()
                except psycopg.OperationalError:
                    log.warning("2PC: el fragmento %s no responde; se recupera después", nombre)
                    return resultado
                conexiones[nombre] = (pool, conexion)
                for xid in conexion.tpc_recover():
                    if not (xid.gtrid.startswith(prefijo)
                            and xid.database == self._config.db_nombre):
                        continue
                    propias.add(xid.gtrid)
                    if xid.prepared is not None and xid.prepared < limite:
                        pendientes.setdefault(xid.gtrid, {})[nombre] = xid
            primera = conexiones[nombres[0]][1]
            with primera.cursor() as cur:
                cur.execute(SQL_DECISIONES, (list(pendientes),))
                decididas = {fila[0] for fila in cur.fetchall()}
            primera.rollback()                        # solo fue lectura
            for gid, donde in pendientes.items():
                confirmar = gid in decididas
                orden = nombres if confirmar else list(reversed(nombres))
                for nombre in orden:
                    if nombre in donde:
                        conexion = conexiones[nombre][1]
                        if confirmar:
                            conexion.tpc_commit(donde[nombre])
                        else:
                            conexion.tpc_rollback(donde[nombre])
                clave = "confirmadas" if confirmar else "revertidas"
                resultado[clave] += 1
                log.warning("2PC %s: %s en %s", gid, clave, ", ".join(sorted(donde)))
            with primera.cursor() as cur:
                cur.execute(SQL_LIMPIAR_DECISIONES, (prefijo, list(propias)))
            primera.commit()
        finally:
            for pool, conexion in conexiones.values():
                pool.putconn(conexion)
        return resultado


async def recuperar_cada(base: BaseDeDatos, segundos: float = RECUPERAR_CADA_SEGUNDOS) -> None:
    """Corre recuperar_2pc() cada minuto: lo que dejó un corte se resuelve solo al
    volver la conexión, sin reiniciar la API. Un error se anota y se sigue."""
    recuperar = getattr(base, "recuperar_2pc", None)
    if recuperar is None:                       # una sola base: no hay 2PC
        return
    while True:
        await asyncio.sleep(segundos)
        try:
            await asyncio.to_thread(recuperar)
        except Exception:
            log.exception("No se pudieron revisar las transacciones 2PC pendientes")

def crear_base_distribuida(
    config: Configuracion,
    pool_inicial: FuenteDeConexiones,
    fabrica_pool: Callable[[Configuracion], Any],
    abrir: Callable[[Any], None],
) -> tuple[BaseDeDatos, list[Any]]:
    """Arma la base al arrancar la API.

    1. Con el pool inicial (SIGAF_DB_HOST) lee directorio_fragmento.
    2. Abre un pool al primario de cada fragmento y a cada copia (D20). abrir()
       no debe esperar: si la otra máquina no responde al arrancar, la API arranca
       igual y ese fragmento se atiende desde su copia.
    Si el directorio está vacío (base recién creada), se queda con un solo pool,
    así la API sigue funcionando en desarrollo.

    Regresa la base y los pools nuevos que hay que cerrar al apagar.
    """
    conexion = pool_inicial.getconn()
    try:
        with conexion.cursor() as cur:
            cur.execute(SQL_DIRECTORIO)
            filas = cur.fetchall()
        conexion.commit()
    finally:
        pool_inicial.putconn(conexion)

    if not filas:
        return BaseDeDatos(config, pool_inicial), []

    fragmentos = armar_fragmentos(filas)
    pools: dict[str, Any] = {}
    for nombre, fragmento in fragmentos.items():
        nodo = fragmento.primario
        if (nodo.host, nodo.puerto) == (config.db_host, config.db_puerto):
            pools[nombre] = pool_inicial                 # ya está abierto, se reutiliza
            continue
        pool = fabrica_pool(replace(config, db_host=nodo.host, db_puerto=nodo.puerto))
        abrir(pool)
        pools[nombre] = pool
    copias: dict[str, Any] = {}
    for nombre, host, puerto in config.copias:
        if nombre not in fragmentos:
            raise DirectorioInvalidoError(f"La copia de {nombre} no es de un fragmento conocido")
        copias[nombre] = fabrica_pool(replace(config, db_host=host, db_puerto=puerto))
        abrir(copias[nombre])
    nuevos = [p for p in pools.values() if p is not pool_inicial] + list(copias.values())
    base = BaseDistribuida(config, Enrutador(fragmentos, pools, config.fragmento_local), copias)
    try:
        base.recuperar_2pc()      # lo que haya quedado a medias si la API se cayó (#62)
    except psycopg.Error:
        log.exception("No se pudieron revisar las transacciones 2PC pendientes")
    return base, nuevos
