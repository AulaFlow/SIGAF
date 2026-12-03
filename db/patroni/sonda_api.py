"""SIGAF · sonda de la API para la prueba de partición (D20, issue #27).

Corre DENTRO del contenedor de la API (ahí están su configuración y la llave del
JWT, que nunca salen del contenedor):

    docker compose exec -T api python - B caido < patroni/sonda_api.py
    docker compose exec -T api python - B arriba < patroni/sonda_api.py

Toma un alumno del fragmento remoto (B en la Mac, A en la Fedora) de la copia de
esta máquina, firma un token de 5 minutos para él y llama a la API real:
    1. GET  /alumno/materias               lectura con dato
    2. GET  /alumno/tareas/999999999       lectura de algo que no existe
    3. POST /alumno/inscripciones          escritura (solo con el fragmento caído)
Con "caido" se espera: 1 -> 200 con X-SIGAF-Origen: copia; 2 -> 503
dato_no_en_copia; 3 -> 503 fragmento_no_disponible. Con "arriba": 1 -> 200 sin
copia y 2 -> 404. Sale con 1 si algo no es lo esperado.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from dataclasses import replace

import psycopg

from app.config import Configuracion
from app.dominio.personas import Alumno
from app.seguridad import crear_token

API = "http://127.0.0.1:8000"
SQL_ALUMNO = """
    SELECT a.alumno_id, a.usuario_id, u.correo, c.centro_academico_id
    FROM sigaf.alumno a
    JOIN sigaf.usuario u USING (usuario_id)
    JOIN sigaf.carrera c USING (carrera_id)
    JOIN sigaf.inscripcion i ON i.alumno_id = a.alumno_id
    ORDER BY a.alumno_id LIMIT 1
"""


def pedir(metodo: str, ruta: str, token: str, cuerpo: dict | None = None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(f"{API}{ruta}", data=datos, method=metodo, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:   # nosec B310: URL fija local
            return r.status, dict(r.headers), json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), json.loads(e.read() or b"null")


def main() -> int:
    remoto, modo = sys.argv[1].upper(), sys.argv[2]
    config = Configuracion.desde_entorno()
    copia = next(((h, p) for f, h, p in config.copias if f == remoto), None)
    if copia is None:
        print(f"Esta API no tiene copia de {remoto} (SIGAF_DB_COPIAS)")
        return 1
    with psycopg.connect(replace(config, db_host=copia[0], db_puerto=copia[1]).dsn) as con:
        alumno_id, usuario_id, correo, centro = con.execute(SQL_ALUMNO).fetchone()
    token = crear_token(Alumno(usuario_id, correo, alumno_id, centro), config.jwt_llave, 5)
    print(f"   alumno {alumno_id} del centro {centro} (fragmento {remoto})")

    ok = True

    def revisar(nombre: str, condicion: bool, detalle: str) -> None:
        nonlocal ok
        ok = ok and condicion
        print(f"   {'✔' if condicion else '✘'} {nombre}: {detalle}")

    estado, enc, cuerpo = pedir("GET", "/alumno/materias", token)
    origen = enc.get("x-sigaf-origen") or enc.get("X-SIGAF-Origen") or "fragmento"
    hasta = enc.get("x-sigaf-replicado-hasta") or enc.get("X-SIGAF-Replicado-Hasta") or "-"
    contacto = enc.get("x-sigaf-ultimo-contacto") or enc.get("X-SIGAF-Ultimo-Contacto") or "-"
    n = len(cuerpo) if isinstance(cuerpo, list) else cuerpo
    esperado = "copia" if modo == "caido" else "fragmento"
    revisar("lectura con dato", estado == 200 and origen == esperado,
            f"{estado}, origen={origen}, {n} materias, replicado_hasta={hasta}, "
            f"ultimo_contacto={contacto}")

    estado, enc, cuerpo = pedir("GET", "/alumno/tareas/999999999", token)
    if modo == "caido":
        revisar("lectura sin dato", estado == 503 and cuerpo["error"] == "dato_no_en_copia",
                f"{estado} {cuerpo}")
        estado, enc, cuerpo = pedir("POST", "/alumno/inscripciones", token, {"grupo_id": 1})
        revisar("escritura", estado == 503 and cuerpo["error"] == "fragmento_no_disponible",
                f"{estado} {cuerpo}")
    else:
        revisar("lectura sin dato", estado == 404, f"{estado} {cuerpo}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
