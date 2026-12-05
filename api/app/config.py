"""Configuración de la API, leída SOLO de variables de entorno.

Ninguna contraseña ni llave vive en el código (Lineamientos IV-e.2). Si falta
algo obligatorio, la API no arranca: es mejor fallar al inicio que a media
petición. Ver .env.example para la lista de variables.

La API siempre entra como sigaf_api_svc (cuenta de servicio con mínimo
privilegio) y SIEMPRE con TLS: decisión del equipo, también en desarrollo.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from psycopg.conninfo import make_conninfo

USUARIO_API = "sigaf_api_svc"
LARGO_MINIMO_LLAVE = 32
LARGO_MINIMO_CONTRASENA = 12          # el mismo mínimo que exige db/06_credenciales.sql
JWT_MINUTOS_DEFECTO = 60              # vida del token de sesión (issue #11)
JWT_MINUTOS_MIN, JWT_MINUTOS_MAX = 5, 1440
DIR_ENTREGAS_DEFECTO = "/datos/entregas"
SSLMODES_PERMITIDOS = ("require", "verify-ca", "verify-full")   # nunca disable/allow/prefer
DB_TIMEOUT_DEFECTO = 3   # segundos: detectar rápido que un fragmento no responde (D20)
DB_STATEMENT_TIMEOUT_DEFECTO = 10   # segundos que puede tardar una sentencia (D20)
# Si la VPN se corta a media transacción (incluso en el PREPARE), el socket no se
# entera solo: keepalives revisa una conexión quieta (5 s + 3 intentos cada 2 s) y
# tcp_user_timeout corta si lo enviado no se confirma en 10 s. Así da 503 y no se cuelga.
TCP_USER_TIMEOUT_MS = 10_000
KEEPALIVES = {"keepalives": 1, "keepalives_idle": 5, "keepalives_interval": 2,
              "keepalives_count": 3}
API_ID_DEFECTO = "api"
PATRON_API_ID = re.compile(r"[a-z0-9]{1,20}")


class ConfiguracionError(RuntimeError):
    """Falta o es inválida una variable de entorno obligatoria."""


@dataclass(frozen=True)
class Configuracion:
    db_host: str
    db_puerto: int
    db_nombre: str
    db_contrasena: str = field(repr=False)
    db_sslmode: str
    db_sslrootcert: str | None
    db_pool_max: int
    llave_datos: str = field(repr=False)
    llave_seudonimo: str = field(repr=False)
    jwt_llave: str = field(repr=False)       # firma los tokens de sesión (HS256)
    jwt_minutos: int
    mongo_uri: str = field(repr=False)
    mongo_db: str
    origenes_cors: tuple[str, ...]
    # Carpeta de los archivos de las entregas (#29); en Docker es el volumen "entregas".
    dir_entregas: str = DIR_ENTREGAS_DEFECTO
    # Un fragmento por máquina (D20, issue #27). Sin estas variables, como antes.
    db_timeout: int = DB_TIMEOUT_DEFECTO      # conectar y esperar al pool, en segundos
    fragmento_local: str | None = None        # login, catálogos y bitácora de accesos
    copias: tuple[tuple[str, str, int], ...] = ()   # (fragmento, host, puerto) de cada copia
    db_statement_timeout: int = DB_STATEMENT_TIMEOUT_DEFECTO   # segundos (statement_timeout)
    api_id: str = API_ID_DEFECTO             # va en el gid del 2PC: cada API recupera las suyas

    @property
    def dsn(self) -> str:
        """Cadena de conexión. make_conninfo pone las comillas, así una contraseña
        con espacios o comillas no puede romper ni 'comerse' el sslmode."""
        extra = {"sslrootcert": self.db_sslrootcert} if self.db_sslrootcert else {}
        return make_conninfo(
            host=self.db_host,
            port=self.db_puerto,
            dbname=self.db_nombre,
            user=USUARIO_API,
            password=self.db_contrasena,
            sslmode=self.db_sslmode,
            application_name="sigaf_api",
            connect_timeout=self.db_timeout,
            tcp_user_timeout=TCP_USER_TIMEOUT_MS,
            **KEEPALIVES,
            **extra,
        )

    @classmethod
    def desde_entorno(cls, entorno: Mapping[str, str] | None = None) -> Configuracion:
        env = os.environ if entorno is None else entorno

        def leer(nombre: str, defecto: str = "") -> str:
            return env.get(nombre, "").strip() or defecto

        llaves = ("SIGAF_LLAVE_DATOS", "SIGAF_LLAVE_SEUDONIMO", "SIGAF_JWT_LLAVE")
        obligatorias = ("SIGAF_PASS_API", *llaves)
        faltan = [nombre for nombre in obligatorias if not env.get(nombre)]
        if faltan:
            raise ConfiguracionError(f"Faltan variables de entorno: {', '.join(faltan)}")

        if len(env["SIGAF_PASS_API"]) < LARGO_MINIMO_CONTRASENA:
            raise ConfiguracionError(
                f"SIGAF_PASS_API debe tener al menos {LARGO_MINIMO_CONTRASENA} caracteres"
            )
        for nombre in llaves:
            if len(env[nombre]) < LARGO_MINIMO_LLAVE:
                raise ConfiguracionError(
                    f"{nombre} debe tener al menos {LARGO_MINIMO_LLAVE} caracteres"
                )

        sslmode = leer("SIGAF_DB_SSLMODE", "require")
        if sslmode not in SSLMODES_PERMITIDOS:
            raise ConfiguracionError(
                f"SIGAF_DB_SSLMODE debe ser {', '.join(SSLMODES_PERMITIDOS)} (TLS obligatorio)"
            )
        sslrootcert = leer("SIGAF_DB_SSLROOTCERT") or None
        if sslmode.startswith("verify") and sslrootcert is None:
            raise ConfiguracionError(f"sslmode={sslmode} necesita SIGAF_DB_SSLROOTCERT (ca.crt)")

        origenes = tuple(o.strip() for o in leer("SIGAF_CORS_ORIGENES").split(",") if o.strip())
        if "*" in origenes:
            raise ConfiguracionError("SIGAF_CORS_ORIGENES no puede ser '*': lista los orígenes")

        return cls(
            db_host=leer("SIGAF_DB_HOST", "localhost"),
            db_puerto=_entero(leer("SIGAF_DB_PORT", "5432"), "SIGAF_DB_PORT", 1, 65535),
            db_nombre=leer("SIGAF_DB_NOMBRE", "postgres"),
            db_contrasena=env["SIGAF_PASS_API"],
            db_sslmode=sslmode,
            db_sslrootcert=sslrootcert,
            db_pool_max=_entero(leer("SIGAF_DB_POOL_MAX", "10"), "SIGAF_DB_POOL_MAX", 1, 50),
            llave_datos=env["SIGAF_LLAVE_DATOS"],
            llave_seudonimo=env["SIGAF_LLAVE_SEUDONIMO"],
            jwt_llave=env["SIGAF_JWT_LLAVE"],
            jwt_minutos=_entero(leer("SIGAF_JWT_MINUTOS", str(JWT_MINUTOS_DEFECTO)),
                                "SIGAF_JWT_MINUTOS", JWT_MINUTOS_MIN, JWT_MINUTOS_MAX),
            mongo_uri=leer("SIGAF_MONGO_URI", "mongodb://localhost:27017"),
            mongo_db=leer("SIGAF_MONGO_DB", "sigaf_analitica"),
            origenes_cors=origenes,
            dir_entregas=leer("SIGAF_DIR_ENTREGAS", DIR_ENTREGAS_DEFECTO),
            db_timeout=_entero(leer("SIGAF_DB_TIMEOUT", str(DB_TIMEOUT_DEFECTO)),
                               "SIGAF_DB_TIMEOUT", 1, 30),
            fragmento_local=_fragmento(leer("SIGAF_FRAGMENTO_LOCAL"), "SIGAF_FRAGMENTO_LOCAL"),
            copias=_copias(leer("SIGAF_DB_COPIAS")),
            db_statement_timeout=_entero(
                leer("SIGAF_DB_STATEMENT_TIMEOUT", str(DB_STATEMENT_TIMEOUT_DEFECTO)),
                "SIGAF_DB_STATEMENT_TIMEOUT", 1, 300),
            api_id=_api_id(leer("SIGAF_API_ID", API_ID_DEFECTO)),
        )


def _entero(texto: str, nombre: str, minimo: int, maximo: int) -> int:
    try:
        valor = int(texto)
    except ValueError:
        raise ConfiguracionError(f"{nombre} debe ser un número entero") from None
    if not minimo <= valor <= maximo:
        raise ConfiguracionError(f"{nombre} debe estar entre {minimo} y {maximo}")
    return valor


def _api_id(texto: str) -> str:
    """Nombre corto de esta API (mac, fedora...): minúsculas y dígitos, hasta 20."""
    if not PATRON_API_ID.fullmatch(texto):
        raise ConfiguracionError("SIGAF_API_ID debe ser de 1 a 20 minúsculas o dígitos")
    return texto


def _fragmento(texto: str, nombre: str) -> str | None:
    """'A', 'B'... (como en directorio_fragmento). Vacío: no hay fragmento local."""
    if not texto:
        return None
    if not (texto.isascii() and texto.isalpha() and len(texto) <= 4):
        raise ConfiguracionError(f"{nombre} debe ser el nombre de un fragmento, p. ej. A")
    return texto.upper()


def _copias(texto: str) -> tuple[tuple[str, str, int], ...]:
    """SIGAF_DB_COPIAS = "B=haproxy:5437" (varias separadas por coma)."""
    copias = []
    for parte in (p.strip() for p in texto.split(",") if p.strip()):
        fragmento, igual, direccion = parte.partition("=")
        host, dos_puntos, puerto = direccion.strip().rpartition(":")
        if not igual or not dos_puntos or not host or not fragmento.strip():
            raise ConfiguracionError("SIGAF_DB_COPIAS debe ser como B=haproxy:5437")
        nombre = _fragmento(fragmento.strip(), "SIGAF_DB_COPIAS") or ""
        copias.append((nombre, host, _entero(puerto, "SIGAF_DB_COPIAS (puerto)", 1, 65535)))
    return tuple(copias)
