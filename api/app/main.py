"""Punto de entrada de la API.

Se arranca con la fábrica (lee la configuración del entorno al crear la app):
    uvicorn app.main:crear_app --factory --env-file .env
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from psycopg_pool import ConnectionPool
from pymongo import MongoClient

from .config import Configuracion
from .datos.disponibilidad import ENCABEZADOS_EXPUESTOS, middleware_disponibilidad
from .datos.enrutador import crear_base_distribuida, recuperar_cada
from .datos.mongo import crear_cliente_mongo
from .datos.postgres import crear_pool
from .errores_http import registrar_manejadores
from .rutas import ROUTERS
from .rutas.admin import router as router_admin

TIEMPO_ESPERA_POOL = 10   # segundos para conectar al arrancar


def crear_app(
    config: Configuracion | None = None,
    fabrica_pool: Callable[[Configuracion], ConnectionPool] = crear_pool,
    fabrica_mongo: Callable[[Configuracion], MongoClient] = crear_cliente_mongo,
) -> FastAPI:
    config = config or Configuracion.desde_entorno()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        def abrir(pool: ConnectionPool) -> None:
            pool.open(wait=True, timeout=TIEMPO_ESPERA_POOL)   # si la base no responde, no arranca

        pool = fabrica_pool(config)
        abrir(pool)
        abiertos = [pool]
        mongo = fabrica_mongo(config)                     # analítica (no conecta aún)
        app.state.mongo_db = mongo[config.mongo_db]
        abiertos.append(mongo)
        try:
            # Lee directorio_fragmento y abre un pool por fragmento (issue #6) y por
            # copia (D20). Esos NO esperan: si la otra máquina no responde, la API
            # arranca igual con su fragmento local y lee lo demás de la copia.
            app.state.bd, nuevos = crear_base_distribuida(
                config, pool, fabrica_pool, lambda otro: otro.open(wait=False))
            abiertos.extend(nuevos)
            # 2PC a medias por un corte: se resuelve solo cada minuto (D20).
            recuperacion = asyncio.create_task(recuperar_cada(app.state.bd))
            try:
                yield
            finally:
                recuperacion.cancel()
        finally:
            for abierto in abiertos:
                abierto.close()

    app = FastAPI(title="SIGAF API", version="0.1.0", lifespan=lifespan)
    app.state.config = config   # seguridad.py lee de aquí la llave del JWT (#11)

    # CORS para el cliente web de Flutter: solo los orígenes listados (nunca "*").
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.origenes_cors),
        allow_credentials=False,                # el token va en el encabezado Authorization
        allow_methods=["GET", "POST", "PUT", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
        # Para que la app web pueda leer "este dato viene de la copia" (D20).
        expose_headers=list(ENCABEZADOS_EXPUESTOS),
    )
    # Lectura o escritura y si se leyó de una copia (D20). Se registra después de
    # CORS para quedar por dentro: así los encabezados de CORS cubren también los suyos.
    app.middleware("http")(middleware_disponibilidad)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    # Rutas de alumno, profesor y estadísticas (issue #23).
    for router in ROUTERS:
        app.include_router(router)
    app.include_router(router_admin)   # rutas del administrador (#7)
    registrar_manejadores(app)         # excepciones de negocio -> 403/404/409/422/503 (#7)

    return app
