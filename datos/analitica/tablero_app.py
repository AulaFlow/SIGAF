"""Tablero de SIGAF en Streamlit, alimentado por las colecciones que llena el ETL.

    cd datos/analitica
    export SIGAF_MONGO_URI="mongodb://sigaf:<SIGAF_PASS_MONGO>@localhost:27017/?authSource=admin"
    streamlit run tablero_app.py

Solo LEE MongoDB (la copia analítica); no se conecta a PostgreSQL.
Las gráficas son las mismas de ``analitica/graficas.py`` (matplotlib), así el
tablero y los PNG de ``python -m analitica graficas`` se ven igual.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from pymongo.errors import PyMongoError

from analitica import tablero
from analitica.graficas import (
    AsistenciaPorMateria,
    DispersionRiesgo,
    DistribucionCalificaciones,
    EntregasPorCentro,
    Grafica,
    SemaforoPorCentro,
    SinDatosError,
)
from analitica.riesgo import AMARILLO, ROJO, VERDE

TIPOS = {"Todas": None, "Parcial 1": "parcial1", "Parcial 2": "parcial2", "Parcial 3": "parcial3", "Final": "final"}

st.set_page_config(page_title="SIGAF · Tablero", layout="wide")


@st.cache_resource
def _repo():
    return tablero.repositorio_desde_entorno()


@st.cache_data(ttl=300, show_spinner="Consultando MongoDB…")
def _datos(periodo: str | None, tipo: str | None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    repo = _repo()
    return (tablero.asistencia_por_materia(repo, periodo),
            tablero.entregas_por_centro(repo, periodo),
            tablero.distribucion_calificaciones(repo, periodo, tipo))


@st.cache_data(ttl=300, show_spinner="Consultando alumnos en riesgo…")
def _riesgo(periodo: str | None, centro: str | None) -> pd.DataFrame:
    return tablero.alumnos_en_riesgo(_repo(), periodo, centro)


def mostrar(grafica: Grafica) -> None:
    """Dibuja una gráfica de graficas.py con st.pyplot y cierra la figura (si no, matplotlib
    la guarda en memoria en cada recarga del tablero)."""
    try:
        fig = grafica.generar()
    except SinDatosError:
        st.info("Sin datos para esta gráfica con el filtro elegido.")
        return
    try:
        st.pyplot(fig)
    finally:
        plt.close(fig)


st.title("SIGAF · Tablero académico")
st.caption("Datos de la copia analítica en MongoDB (se actualiza cada vez que corre el ETL).")

try:
    lista_periodos = tablero.periodos(_repo())
except PyMongoError as e:
    st.error(f"No se pudo leer MongoDB: {e}")
    st.stop()
if not lista_periodos:
    st.info("MongoDB todavía no tiene datos. Corre primero `python -m analitica etl`.")
    st.stop()

filtro1, filtro2, _ = st.columns([1, 1, 2])
periodo_txt = filtro1.selectbox("Periodo", ["Todos", *lista_periodos])
tipo_txt = filtro2.selectbox("Calificación", list(TIPOS))
periodo = None if periodo_txt == "Todos" else periodo_txt

asistencia, entregas, distribucion = _datos(periodo, TIPOS[tipo_txt])
kpi = tablero.indicadores(asistencia, entregas, distribucion)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Calificaciones", f"{kpi['calificaciones']:,}")
c2.metric("Por debajo de 6.0", f"{kpi['pct_reprobadas']:.1f} %")
c3.metric("Asistencia", f"{kpi['pct_asistencia']:.1f} %")
c4.metric("Entregas tardías", f"{kpi['pct_tardias']:.1f} %")

# --- Asistencia por materia -------------------------------------------------------
st.subheader("Asistencia por materia")
if asistencia.empty:
    st.info("Sin registros de asistencia para este filtro.")
else:
    cuantas = st.slider("Materias con menor asistencia", 5, max(5, len(asistencia)), min(15, len(asistencia)))
    mostrar(AsistenciaPorMateria(_repo(), periodo, cuantas=cuantas))
    with st.expander("Ver tabla"):
        st.dataframe(asistencia, hide_index=True, width="stretch")

# --- Entregas tarde ----------------------------------------------------------------
st.subheader("Entregas tardías por centro académico")
st.caption("La colección actividad_alumno guarda entregas por alumno y centro, no por materia.")
if entregas.empty:
    st.info("Sin entregas para este filtro.")
else:
    mostrar(EntregasPorCentro(_repo(), periodo))
    with st.expander("Ver tabla"):
        st.dataframe(entregas, hide_index=True, width="stretch")

# --- Distribución de calificaciones -------------------------------------------------
st.subheader("Distribución de calificaciones")
if kpi["calificaciones"] == 0:
    st.info("Sin calificaciones para este filtro.")
else:
    mostrar(DistribucionCalificaciones(_repo(), periodo, tipo=TIPOS[tipo_txt]))
    with st.expander("Ver tabla"):
        st.dataframe(distribucion[["rango", "calificaciones"]], hide_index=True, width="stretch")

# --- Alumnos en riesgo --------------------------------------------------------------
st.subheader("Alumnos en riesgo")
st.caption("Semáforo de `python -m analitica riesgo` (colección riesgo_alumno). Solo `alumno_id`: "
           "para saber quién es, hay que consultarlo en SIGAF con permisos de profesor o administrador.")
riesgo_todos = _riesgo(periodo, None)
if riesgo_todos.empty:
    st.info("No hay datos de riesgo para este periodo. Corre `python -m analitica riesgo`.")
else:
    filtro_centro, _ = st.columns([1, 3])
    centro_txt = filtro_centro.selectbox("Centro", ["Todos", *tablero.centros_en_riesgo(_repo(), periodo)])
    centro = None if centro_txt == "Todos" else centro_txt
    riesgo = riesgo_todos if centro is None else _riesgo(periodo, centro)

    conteo = riesgo["semaforo"].value_counts()
    r1, r2, r3 = st.columns(3)
    r1.metric("🔴 Rojo", f"{int(conteo.get(ROJO, 0)):,}")
    r2.metric("🟡 Amarillo", f"{int(conteo.get(AMARILLO, 0)):,}")
    r3.metric("🟢 Verde", f"{int(conteo.get(VERDE, 0)):,}")

    g1, g2 = st.columns(2)
    with g1:
        mostrar(SemaforoPorCentro(_repo(), periodo))
    with g2:
        mostrar(DispersionRiesgo(_repo(), periodo))
    st.caption("Las dos gráficas muestran todos los centros del periodo; el filtro de centro aplica a la tabla.")

    st.dataframe(
        riesgo, hide_index=True, width="stretch",
        column_config={
            "promedio": st.column_config.NumberColumn("Promedio", format="%.2f"),
            "pct_incumplidas": st.column_config.NumberColumn("% incumplidas", format="%.1f %%"),
            "semaforo": st.column_config.TextColumn("Semáforo"),
            "motivos": st.column_config.TextColumn("Motivos", width="large"),
        },
    )
    st.download_button(
        "Descargar CSV", data=tablero.csv_de_riesgo(riesgo), mime="text/csv",
        file_name=f"riesgo_{periodo or 'todos'}_{centro or 'todos'}.csv",
    )
