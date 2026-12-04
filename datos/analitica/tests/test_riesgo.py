"""Pruebas de la alerta temprana de riesgo con datos falsos (sin MongoDB real)."""

import csv

import matplotlib.pyplot as plt
import mongomock
import pandas as pd
import pytest
from matplotlib.colors import to_hex

from analitica import __main__ as cli
from analitica.graficas import COLOR_SEMAFORO, DispersionRiesgo, SemaforoPorCentro, SinDatosError
from analitica.repositorio import RepositorioMongo
from analitica.riesgo import (
    AMARILLO,
    FALTAS_AMARILLO,
    FALTAS_ROJO,
    INCUMPLIDAS_AMARILLO,
    PROMEDIO_AMARILLO,
    PROMEDIO_ROJO,
    ROJO,
    VERDE,
    AlertaRiesgo,
    AnalisisRiesgo,
    clasificar,
    resumen,
)

PERIODO = "2026-AGO-DIC"


class RepositorioFalso:
    """Cumple lo que AnalisisRiesgo usa del repositorio y anota las consultas."""

    def __init__(self, actividad, calificaciones) -> None:
        self.datos = {"actividad_alumno": actividad, "historico_calificaciones": calificaciones}
        self.pipelines: dict[str, list] = {}
        self.guardados: list = []

    def agregar(self, coleccion, pipeline):
        self.pipelines[coleccion] = pipeline
        return list(self.datos[coleccion])

    def guardar_lote(self, documentos):
        self.guardados = list(documentos)
        return len(self.guardados)


class RepositorioEnMemoria(RepositorioMongo):
    """mongomock no soporta bulk_write (igual que en test_analitica.py)."""

    def _escribir(self, coleccion, docs):
        self._db[coleccion].delete_many({"_id": {"$in": [d["_id"] for d in docs]}})
        self._db[coleccion].insert_many(docs)
        return len(docs)


def actividad(alumno_id, a_tiempo, tardias, no_entregadas, faltas, periodo=PERIODO):
    return {"alumno_id": alumno_id, "periodo": periodo, "centro_academico_id": 1, "centro": "CCB",
            "entregas_a_tiempo": a_tiempo, "entregas_tardias": tardias,
            "no_entregadas": no_entregadas, "faltas": faltas}


def calificaciones(alumno_id, *valores, periodo=PERIODO):
    return [{"alumno_id": alumno_id, "periodo": periodo, "valor": v} for v in valores]


@pytest.fixture
def datos():
    """Un alumno de cada color, más uno sin calificaciones y uno sin tareas vencidas."""
    act = [
        actividad(1, 5, 2, 3, 1),     # 50 % incumplidas, promedio 5.0 -> rojo
        actividad(2, 9, 1, 0, 0),     # 10 %, promedio 6.5 -> amarillo (promedio)
        actividad(3, 10, 0, 0, 1),    # 0 %, promedio 9.0 -> verde
        actividad(4, 6, 2, 2, 0),     # 40 %, sin calificaciones -> amarillo (entregas)
        actividad(5, 0, 0, 0, 0),     # sin tareas vencidas -> 0 %
    ]
    cal = (calificaciones(1, 4.0, 6.0) + calificaciones(2, 6.0, 7.0)
           + calificaciones(3, 9.0, 9.0) + calificaciones(5, 8.0))
    return act, cal


# -- clasificar (función pura) -------------------------------------------------

@pytest.mark.parametrize(("promedio", "pct", "faltas", "esperado"), [
    (5.0, 50.0, 0, ROJO),                       # reprobando y sin entregar
    (5.0, 0.0, 0, ROJO),                        # reprobando aunque entregue todo: rojo por sí solo
    (9.0, 90.0, 0, AMARILLO),                   # muchas entregas incumplidas solas no dan rojo
    (9.0, 0.0, FALTAS_ROJO, ROJO),              # muchas faltas, aunque vaya bien
    (6.5, 0.0, 0, AMARILLO),                    # promedio bajo
    (9.0, 20.0, 0, AMARILLO),                   # entrega tarde con frecuencia
    (9.0, 0.0, FALTAS_AMARILLO, AMARILLO),      # algunas faltas
    (9.0, 0.0, 0, VERDE),
    (None, 50.0, 0, AMARILLO),                  # sin calificaciones: no puede ser rojo por promedio
    (None, 0.0, 0, VERDE),
])
def test_clasificar(promedio, pct, faltas, esperado):
    assert clasificar(promedio, pct, faltas)[0] == esperado


def test_los_limites_son_estrictos_en_promedio_y_porcentaje():
    # Exactamente 6.0 no es rojo ("menor a 6"); exactamente 15 % no es amarillo ("más del 15 %")
    assert clasificar(PROMEDIO_ROJO, 50.0, 0)[0] == AMARILLO
    assert clasificar(PROMEDIO_ROJO - 0.01, 0.0, 0)[0] == ROJO
    assert clasificar(9.0, INCUMPLIDAS_AMARILLO, 0)[0] == VERDE
    # Las faltas sí cuentan desde el umbral
    assert clasificar(9.0, 0.0, FALTAS_ROJO - 1)[0] == AMARILLO


def test_motivos_explican_el_color():
    semaforo, motivos = clasificar(5.0, 50.0, FALTAS_ROJO)
    assert semaforo == ROJO
    assert "promedio 5.00" in motivos and f"{FALTAS_ROJO} faltas" in motivos
    assert clasificar(9.0, 0.0, 0) == (VERDE, "")


# -- calcular (pandas) ---------------------------------------------------------

def test_calcula_promedio_porcentaje_y_semaforo(datos):
    df = AnalisisRiesgo.calcular(pd.DataFrame(datos[0]), pd.DataFrame(datos[1]))
    fila = df.set_index("alumno_id")
    assert fila.loc[1, "promedio"] == 5.0
    assert fila.loc[1, "pct_incumplidas"] == 50.0
    assert fila.loc[1, "semaforo"] == ROJO
    assert fila.loc[2, "semaforo"] == AMARILLO
    assert fila.loc[3, "semaforo"] == VERDE


def test_alumno_sin_calificaciones_queda_sin_promedio(datos):
    df = AnalisisRiesgo.calcular(pd.DataFrame(datos[0]), pd.DataFrame(datos[1]))
    fila = df.set_index("alumno_id").loc[4]
    assert pd.isna(fila["promedio"])
    assert fila["pct_incumplidas"] == 40.0
    assert fila["semaforo"] == AMARILLO


def test_sin_tareas_vencidas_no_divide_entre_cero(datos):
    df = AnalisisRiesgo.calcular(pd.DataFrame(datos[0]), pd.DataFrame(datos[1]))
    assert df.set_index("alumno_id").loc[5, "pct_incumplidas"] == 0.0


def test_ordena_rojo_primero_y_solo_trae_alumno_id(datos):
    df = AnalisisRiesgo.calcular(pd.DataFrame(datos[0]), pd.DataFrame(datos[1]))
    assert list(df["semaforo"]) == sorted(df["semaforo"], key=[ROJO, AMARILLO, VERDE].index)
    assert df.iloc[0]["alumno_id"] == 1
    assert not {"nombre", "apellidos", "matricula", "correo"} & set(df.columns)


def test_no_mezcla_periodos():
    act = [actividad(1, 10, 0, 0, 0, "2026-ENE-JUN"), actividad(1, 10, 0, 0, 0)]
    cal = calificaciones(1, 3.0, periodo="2026-ENE-JUN") + calificaciones(1, 9.0)
    df = AnalisisRiesgo.calcular(pd.DataFrame(act), pd.DataFrame(cal)).set_index("periodo")
    assert df.loc["2026-ENE-JUN", "promedio"] == 3.0
    assert df.loc[PERIODO, "promedio"] == 9.0


# -- leer, guardar y exportar -----------------------------------------------------

def test_leer_filtra_periodo_y_pide_solo_lo_necesario(datos):
    repo = RepositorioFalso(*datos)
    AnalisisRiesgo(repo, PERIODO).ejecutar()
    for pipeline in repo.pipelines.values():
        assert pipeline[0] == {"$match": {"periodo": PERIODO}}
        proyeccion = pipeline[-1]["$project"]
        assert proyeccion["_id"] == 0
        assert not {"nombre", "apellidos", "matricula", "correo"} & set(proyeccion)


def test_sin_actividad_avisa():
    with pytest.raises(SinDatosError):
        AnalisisRiesgo(RepositorioFalso([], [])).ejecutar()


def test_sin_calificaciones_en_todo_el_periodo(datos):
    df = AnalisisRiesgo(RepositorioFalso(datos[0], [])).ejecutar()
    assert df["promedio"].isna().all()
    assert len(df) == len(datos[0])


def test_guarda_documentos_con_id_estable(datos):
    repo = RepositorioFalso(*datos)
    analisis = AnalisisRiesgo(repo)
    assert analisis.guardar(analisis.ejecutar()) == 5
    docs = {d.alumno_id: d for d in repo.guardados}
    assert isinstance(docs[1], AlertaRiesgo)
    assert docs[1].id == f"{PERIODO}:1"
    assert docs[4].promedio is None        # NaN de pandas -> None en MongoDB


def test_guardar_en_mongo_en_memoria_es_idempotente(datos):
    db = mongomock.MongoClient()["prueba"]
    db["actividad_alumno"].insert_many([dict(d) for d in datos[0]])
    db["historico_calificaciones"].insert_many([dict(d) for d in datos[1]])
    analisis = AnalisisRiesgo(RepositorioEnMemoria(db), PERIODO)
    for _ in range(2):
        analisis.guardar(analisis.ejecutar())
    assert db["riesgo_alumno"].count_documents({}) == 5
    rojo = db["riesgo_alumno"].find_one({"_id": f"{PERIODO}:1"})
    assert rojo["semaforo"] == ROJO and "actualizado_en" in rojo


def test_exporta_csv(datos, tmp_path):
    df = AnalisisRiesgo.calcular(pd.DataFrame(datos[0]), pd.DataFrame(datos[1]))
    ruta = AnalisisRiesgo.exportar_csv(df, tmp_path / "sub" / "riesgo.csv")
    with open(ruta, newline="", encoding="utf-8-sig") as archivo:
        filas = list(csv.DictReader(archivo))
    assert list(filas[0]) == list(df.columns)
    assert len(filas) == 5
    assert filas[0]["semaforo"] == ROJO


def test_resumen_cuenta_todos_los_colores(datos):
    df = AnalisisRiesgo.calcular(pd.DataFrame(datos[0]), pd.DataFrame(datos[1]))
    assert resumen(df) == {ROJO: 1, AMARILLO: 2, VERDE: 2}


# -- subcomando ------------------------------------------------------------------

def test_subcomando_riesgo(datos, tmp_path, monkeypatch, capsys):
    cliente = mongomock.MongoClient()
    db = cliente["sigaf_analitica"]
    db["actividad_alumno"].insert_many([dict(d) for d in datos[0]])
    db["historico_calificaciones"].insert_many([dict(d) for d in datos[1]])
    monkeypatch.setattr(cli, "MongoClient", lambda *a, **k: cliente)
    monkeypatch.setattr(cli, "RepositorioMongo", RepositorioEnMemoria)
    monkeypatch.setattr(cliente, "close", lambda: None)

    assert cli.main(["riesgo", "--periodo", PERIODO, "--salida", str(tmp_path)]) == 0
    assert (tmp_path / f"riesgo_{PERIODO}.csv").exists()
    assert db["riesgo_alumno"].count_documents({}) == 5
    assert "'rojo': 1" in capsys.readouterr().out


def test_subcomando_riesgo_sin_datos(tmp_path, monkeypatch, capsys):
    cliente = mongomock.MongoClient()
    monkeypatch.setattr(cli, "MongoClient", lambda *a, **k: cliente)
    monkeypatch.setattr(cliente, "close", lambda: None)
    assert cli.main(["riesgo", "--salida", str(tmp_path)]) == 1
    assert "actividad_alumno" in capsys.readouterr().err


# -- gráficas de riesgo (graficas.py) -------------------------------------------

def repo_con_riesgo(alertas) -> RepositorioEnMemoria:
    """MongoDB en memoria con riesgo_alumno ya calculado."""
    repo = RepositorioEnMemoria(mongomock.MongoClient()["prueba"])
    repo.guardar_lote(alertas)
    return repo


def alerta(alumno_id, centro, semaforo, promedio=7.0, pct=10.0, periodo=PERIODO):
    return AlertaRiesgo(alumno_id, periodo, 1 if centro == "CCB" else 2, centro, promedio, pct, 0, semaforo, "")


@pytest.fixture
def repo_riesgo():
    alertas = ([alerta(i, "CCB", ROJO, 4.0, 60.0) for i in range(2)]
               + [alerta(i, "CCB", AMARILLO) for i in range(2, 5)]
               + [alerta(i, "CCB", VERDE, 9.0, 0.0) for i in range(5, 10)]
               + [alerta(i, "CCEA", VERDE, 8.0, 5.0) for i in range(10, 14)]
               + [alerta(14, "CCEA", AMARILLO, None, 40.0)])           # sin calificaciones
    return repo_con_riesgo(alertas)


def test_semaforo_por_centro_cuenta_cada_color(repo_riesgo):
    g = SemaforoPorCentro(repo_riesgo)
    datos = repo_riesgo.agregar(g.coleccion, g.pipeline())
    assert datos == [{"_id": "CCB", ROJO: 2, AMARILLO: 3, VERDE: 5},
                     {"_id": "CCEA", ROJO: 0, AMARILLO: 1, VERDE: 4}]


def test_semaforo_por_centro_dibuja_porcentajes_apilados(repo_riesgo):
    g = SemaforoPorCentro(repo_riesgo)
    fig = g.generar()
    try:
        ax = fig.axes[0]
        # 3 colores x 2 centros; rojo abajo (y = 0) y las alturas de cada centro suman 100 %
        barras = ax.patches
        assert len(barras) == 6
        assert [b.get_y() for b in barras[:2]] == [0, 0]
        assert barras[0].get_height() == pytest.approx(20.0)        # 2 de 10 en CCB
        for i in range(2):
            assert sum(b.get_height() for b in barras[i::2]) == pytest.approx(100.0)
        # CCEA no tiene rojos: el segmento de 0 % no lleva número
        assert "0 %" not in [t.get_text() for t in ax.texts]
        assert [t.get_text() for t in ax.get_legend().get_texts()] == ["Rojo", "Amarillo", "Verde"]
    finally:
        plt.close(fig)


def test_dispersion_colorea_por_semaforo_y_dibuja_umbrales(repo_riesgo):
    fig = DispersionRiesgo(repo_riesgo).generar()
    try:
        ax = fig.axes[0]
        etiquetas = [t.get_text() for t in ax.get_legend().get_texts()]
        assert etiquetas == ["Verde (9)", "Amarillo (3)", "Rojo (2)"]    # el de sin promedio no se dibuja
        # rojo encima de todo (se dibuja al final) y con su color
        assert to_hex(ax.collections[-1].get_facecolor()[0], keep_alpha=False) == COLOR_SEMAFORO[ROJO]
        horizontales = {ln.get_ydata()[0] for ln in ax.lines if ln.get_ydata()[0] == ln.get_ydata()[1]}
        verticales = {ln.get_xdata()[0] for ln in ax.lines if ln.get_xdata()[0] == ln.get_xdata()[1]}
        assert {PROMEDIO_ROJO, PROMEDIO_AMARILLO} <= horizontales
        assert verticales == {INCUMPLIDAS_AMARILLO}          # las entregas ya no tienen umbral de rojo
        [zona] = [p for p in ax.patches if p.get_width() == 100]
        assert (zona.get_x(), zona.get_y(), zona.get_height()) == (0, 0, PROMEDIO_ROJO)
        assert any("1 alumnos sin calificaciones" in t.get_text() for t in ax.texts)
    finally:
        plt.close(fig)


def test_las_graficas_de_riesgo_filtran_periodo(repo_riesgo):
    for cls in (SemaforoPorCentro, DispersionRiesgo):
        g = cls(repo_riesgo, periodo="2025-ENE-JUN")
        assert repo_riesgo.agregar(g.coleccion, g.pipeline()) == []


def test_graficas_de_riesgo_sin_datos_piden_correr_riesgo(tmp_path):
    vacio = RepositorioEnMemoria(mongomock.MongoClient()["vacio"])
    for cls in (SemaforoPorCentro, DispersionRiesgo):
        with pytest.raises(SinDatosError, match="analitica riesgo"):
            cls(vacio).guardar(tmp_path)


def test_graficas_de_riesgo_en_png(repo_riesgo, tmp_path):
    for cls in (SemaforoPorCentro, DispersionRiesgo):
        ruta = cls(repo_riesgo).guardar(tmp_path)
        assert ruta.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and ruta.stat().st_size > 10_000
