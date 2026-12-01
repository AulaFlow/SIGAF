from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.esquemas import asistencias
from app.esquemas.asistencias import FECHA_FUTURA, ListaDeAsistencia, hoy_escolar

REGISTRO = [{"alumno_id": 7, "estado": "presente"}]


def test_hoy_y_dias_pasados_se_aceptan():
    for fecha in (hoy_escolar(), hoy_escolar() - timedelta(days=30)):
        assert ListaDeAsistencia(fecha=fecha, registros=REGISTRO).fecha == fecha


def test_fecha_futura_se_rechaza():
    with pytest.raises(ValidationError, match=FECHA_FUTURA):
        ListaDeAsistencia(fecha=hoy_escolar() + timedelta(days=1), registros=REGISTRO)


def test_hoy_es_el_dia_en_mexico_y_no_el_del_servidor(monkeypatch):
    # 30 nov 2026, 02:00 UTC = 29 nov 2026, 20:00 en México: "hoy" es el 29.
    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 30, 2, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(asistencias, "datetime", Reloj)
    assert hoy_escolar() == date(2026, 11, 29)
    with pytest.raises(ValidationError, match=FECHA_FUTURA):
        ListaDeAsistencia(fecha=date(2026, 11, 30), registros=REGISTRO)
