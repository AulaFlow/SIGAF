"""Fechas con zona en exámenes y tareas (#93): mismo instante con -06:00 o con Z."""
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.esquemas.examenes import ExamenNuevo
from app.esquemas.tareas import TareaNueva

PREGUNTA = {"enunciado": "2+2", "puntos": 1, "opciones": [
    {"texto": "4", "es_correcta": True}, {"texto": "5", "es_correcta": False}]}


def examen(abre: str, cierra: str) -> ExamenNuevo:
    return ExamenNuevo(titulo="E", abre_en=abre, cierra_en=cierra, preguntas=[PREGUNTA])


@pytest.mark.parametrize("valor", ["2026-12-05T23:59:00-06:00", "2026-12-06T05:59:00Z",
                                   "2026-12-06T05:59:00.000Z", "2026-12-06T05:59:00+00:00"])
def test_tarea_mismo_instante_con_cualquier_zona(valor):
    limite = TareaNueva(titulo="T", fecha_limite=valor).fecha_limite
    assert limite == datetime(2026, 12, 6, 5, 59, tzinfo=UTC)


@pytest.mark.parametrize("valor", ["2026-12-05T23:59:00", "2026-12-05 23:59", "2026-12-05"])
def test_tarea_sin_zona_se_rechaza(valor):
    with pytest.raises(ValidationError):
        TareaNueva(titulo="T", fecha_limite=valor)


@pytest.mark.parametrize(("abre", "cierra"), [
    ("2026-12-05T17:34:00-06:00", "2026-12-05T23:34:00Z"),      # mismo instante, zonas distintas
    ("2026-12-05T23:34:00Z", "2026-12-05T17:34:00-06:00"),
    ("2026-12-05T17:34:00-06:00", "2026-12-05T00:58:00-06:00"),  # el caso de la demo
])
def test_examen_cierre_no_posterior_se_rechaza(abre, cierra):
    with pytest.raises(ValidationError, match="cierra_en debe ser posterior"):
        examen(abre, cierra)


@pytest.mark.parametrize(("abre", "cierra"), [
    ("2026-12-05T17:34:00-06:00", "2026-12-05T23:35:00Z"),
    ("2026-12-05T23:30:00-06:00", "2026-12-06T00:30:00-06:00"),  # cruza la medianoche de México
    ("2026-12-06T05:30:00.000Z", "2026-12-06T06:30:00.000Z"),     # lo que manda la app
])
def test_examen_ventana_valida(abre, cierra):
    e = examen(abre, cierra)
    assert e.cierra_en > e.abre_en


@pytest.mark.parametrize(("abre", "cierra"), [
    ("2026-12-05T17:34:00", "2026-12-05T18:34:00Z"),
    ("2026-12-05T17:34:00Z", "2026-12-05T18:34:00"),
])
def test_examen_sin_zona_se_rechaza(abre, cierra):
    with pytest.raises(ValidationError):
        examen(abre, cierra)
