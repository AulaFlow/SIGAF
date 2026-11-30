"""Validación con pandera: esquemas, reporte y que el ETL se detenga sin escribir."""

from collections.abc import Iterator

import mongomock
import pytest

from analitica import ActividadAlumno, ProcesoETL, RegistroCalificacion, ResumenGrupo
from analitica.etl import ETLError, ValidacionETLError
from analitica.validacion import (
    ESQUEMAS,
    DatosInvalidosError,
    a_dataframe,
    describir_check,
    exigir_validos,
    validar,
)
from tests.test_analitica import FuenteFalsa, RepositorioEnMemoria

P = "2026-AGO-DIC"


def cal(cid: int, valor: float = 8.0, tipo: str = "parcial1", periodo: str = P) -> RegistroCalificacion:
    return RegistroCalificacion(cid, 10, periodo, 1, "ISC-701", tipo, valor)


def datos(calificaciones=(), resumen=(), actividad=()):
    return {"resumen_grupo": list(resumen), "actividad_alumno": list(actividad),
            "historico_calificaciones": list(calificaciones)}


# --- esquemas -------------------------------------------------------------------

def test_hay_un_esquema_por_coleccion_con_las_columnas_del_modelo():
    for modelo in (ResumenGrupo, ActividadAlumno, RegistroCalificacion):
        assert set(ESQUEMAS[modelo.coleccion].columns) == set(a_dataframe(modelo.coleccion, []).columns)


def test_datos_validos_pasan():
    r = validar("A", datos([cal(1, 0.0), cal(2, 10.0)],
                           [ResumenGrupo(1, P, 1, "M", "Mat", 0, None, None, None)],
                           [ActividadAlumno(1, P, 1, "CCB", 0, 0, 0, 0)]))
    assert r.valido and r.filas_por_coleccion["historico_calificaciones"] == 2
    assert "datos válidos" in str(r)


def test_colecciones_vacias_son_validas():
    assert validar("A", datos()).valido


@pytest.mark.parametrize("valor", [-0.5, 10.01, 11.0])
def test_calificacion_fuera_de_0_a_10(valor):
    r = validar("A", datos([cal(1), cal(2, valor)]))
    [p] = r.problemas
    assert p.columna == "valor" and "fuera de rango" in p.regla and p.filas == 1
    assert "calificacion_id=2" in p.ejemplos[0]


def test_calificacion_nula_y_tipo_desconocido():
    r = validar("A", datos([cal(1, None), cal(2, tipo="extra")]))   # type: ignore[arg-type]
    reglas = {(p.columna, p.regla.split(" [")[0]) for p in r.problemas}
    assert ("valor", "valor nulo") in reglas and ("tipo", "valor no permitido") in reglas


def test_id_repetido():
    r = validar("A", datos([cal(7), cal(7, 9.0)]))
    [p] = r.problemas
    assert p.columna == "calificacion_id" and "repetido" in p.regla and p.filas == 2


def test_alumno_repetido_en_el_mismo_periodo():
    a = ActividadAlumno(5, P, 1, "CCB", 1, 0, 0, 0)
    r = validar("A", datos(actividad=[a, a, ActividadAlumno(5, "2027-ENE-JUN", 1, "CCB", 0, 0, 0, 0)]))
    [p] = r.problemas
    assert "combinación repetida" in p.regla and p.filas == 2


def test_resumen_con_porcentajes_promedio_y_conteos_invalidos():
    r = validar("A", datos(resumen=[ResumenGrupo(1, P, 1, "M", "Mat", -1, 10.5, 101.0, -3.0)]))
    columnas = {p.columna for p in r.problemas}
    assert columnas == {"alumnos", "promedio", "pct_aprobados", "pct_asistencia"}


def test_periodo_con_formato_invalido_y_texto_vacio():
    r = validar("A", datos([RegistroCalificacion(1, 10, "agosto", 1, "", "final", 8.0)]))
    assert {p.columna for p in r.problemas} == {"periodo", "materia_clave"}


def test_tipo_de_dato_incorrecto():
    r = validar("A", datos([RegistroCalificacion(1, 10, P, 1, "M", "final", "ocho")]))  # type: ignore[arg-type]
    assert any(p.columna == "valor" and "tipo de dato" in p.regla for p in r.problemas)


def test_reporte_junta_todos_los_errores_y_limita_ejemplos():
    r = validar("B", datos([cal(i, 20.0) for i in range(1, 11)] + [cal(1)]))
    texto = str(r)
    assert "fragmento B" in texto and "No se escribió nada" in texto
    assert "historico_calificaciones (11 filas)" in texto
    [rango] = [p for p in r.problemas if p.columna == "valor"]
    assert rango.filas == 10 and len(rango.ejemplos) == 3      # 3 ejemplos aunque fallen 10


def test_exigir_validos_lanza_con_reporte():
    with pytest.raises(DatosInvalidosError) as e:
        exigir_validos("A", datos([cal(1, 12.0)]))
    assert not e.value.reporte.valido


def test_describir_check_desconocido():
    assert describir_check("algo_raro") == "algo_raro"


# --- el ETL se detiene ----------------------------------------------------------

class FuenteConCalificacionMala(FuenteFalsa):
    def calificaciones(self) -> Iterator[RegistroCalificacion]:
        yield from super().calificaciones()
        yield RegistroCalificacion(999_999, 1, P, self.c, "M0", "final", 10.5)


def test_etl_se_detiene_y_no_escribe_el_fragmento_invalido():
    repo = RepositorioEnMemoria(mongomock.MongoClient()["v"])
    with pytest.raises(ValidacionETLError) as e:
        ProcesoETL(repo).ejecutar([FuenteFalsa("A", 1, "CCB"), FuenteConCalificacionMala("B", 2, "CCEA", 1000)])
    assert isinstance(e.value, ETLError)                    # el CLI ya atrapa ETLError
    assert "fragmento B" in str(e.value) and "valor" in str(e.value)
    assert e.value.reporte.fragmento == "B"
    # A quedó cargado; de B no se escribió NADA (ni las colecciones que sí eran válidas)
    assert repo.contar("resumen_grupo") == 3
    assert repo.contar("historico_calificaciones") == 50


def test_etl_sin_validar_carga_aunque_haya_errores():
    repo = RepositorioEnMemoria(mongomock.MongoClient()["v"])
    ProcesoETL(repo, validar=False).ejecutar([FuenteConCalificacionMala("A", 1, "CCB")])
    assert repo.contar("historico_calificaciones") == 51


def test_cli_muestra_el_reporte(monkeypatch, capsys):
    import analitica.__main__ as cli

    class FuenteCtx(FuenteConCalificacionMala):
        def __init__(self, nombre, dsn):
            super().__init__(nombre, 1, "CCB")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return None

    monkeypatch.setattr(cli, "FuentePostgres", FuenteCtx)
    monkeypatch.setattr(cli, "MongoClient", lambda *a, **k: mongomock.MongoClient())
    monkeypatch.setattr(cli, "RepositorioMongo", RepositorioEnMemoria)
    assert cli.main(["etl"]) == 1
    err = capsys.readouterr().err
    assert "Validación de datos FALLÓ" in err and "fuera de rango" in err
