"""Tablero de SIGAF en Streamlit, alimentado por las colecciones que llena el ETL.

    cd datos/analitica
    export SIGAF_MONGO_URI="mongodb://sigaf:<SIGAF_PASS_MONGO>@localhost:27017/?authSource=admin"
    streamlit run tablero_app.py

Solo LEE MongoDB (la copia analítica); no se conecta a PostgreSQL.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st
from pymongo.errors import PyMongoError

from analitica import tablero

AZUL, NARANJA = "#2a78d6", "#eb6834"     # misma paleta validada que graficas.py
GRIS = "#52514e"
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
    vista = asistencia.head(cuantas).assign(etiqueta=lambda d: d["materia_clave"] + " · " + d["materia"])
    barras = alt.Chart(vista).mark_bar(color=AZUL, cornerRadiusEnd=4, height=14).encode(
        x=alt.X("pct_asistencia:Q", title="% de asistencia", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("etiqueta:N", sort=None, title=None),
        tooltip=[alt.Tooltip("materia:N", title="Materia"), alt.Tooltip("pct_asistencia:Q", format=".1f", title="%"),
                 alt.Tooltip("grupos:Q", title="Grupos"), alt.Tooltip("alumnos:Q", title="Alumnos")],
    )
    etiquetas = barras.mark_text(align="left", dx=4, color=GRIS).encode(text=alt.Text("pct_asistencia:Q", format=".1f"))
    st.altair_chart((barras + etiquetas).properties(height=max(200, 24 * len(vista))), use_container_width=True)
    with st.expander("Ver tabla"):
        st.dataframe(asistencia, hide_index=True, use_container_width=True)

# --- Entregas tarde ----------------------------------------------------------------
st.subheader("Entregas tardías por centro académico")
st.caption("La colección actividad_alumno guarda entregas por alumno y centro, no por materia.")
if entregas.empty:
    st.info("Sin entregas para este filtro.")
else:
    largo = entregas.melt(id_vars="centro", value_vars=["a_tiempo", "tardias"], var_name="tipo", value_name="entregas")
    largo["tipo"] = largo["tipo"].map({"a_tiempo": "A tiempo", "tardias": "Tardías"})
    apiladas = alt.Chart(largo).mark_bar(width=40, stroke="white", strokeWidth=2).encode(
        x=alt.X("centro:N", title="Centro"),
        y=alt.Y("entregas:Q", stack="normalize", title="% de las entregas", axis=alt.Axis(format="%")),
        color=alt.Color("tipo:N", title=None, scale=alt.Scale(domain=["A tiempo", "Tardías"], range=[AZUL, NARANJA]),
                        legend=alt.Legend(orient="top")),
        order=alt.Order("tipo:N"),
        tooltip=["centro:N", "tipo:N", alt.Tooltip("entregas:Q", format=",")],
    )
    st.altair_chart(apiladas.properties(height=320), use_container_width=True)
    with st.expander("Ver tabla"):
        st.dataframe(entregas, hide_index=True, use_container_width=True)

# --- Distribución de calificaciones -------------------------------------------------
st.subheader("Distribución de calificaciones")
if kpi["calificaciones"] == 0:
    st.info("Sin calificaciones para este filtro.")
else:
    histo = alt.Chart(distribucion).mark_bar(color=AZUL, cornerRadiusEnd=4, binSpacing=2).encode(
        x=alt.X("desde:Q", bin=alt.Bin(step=0.5, extent=[0, 10]), title="Calificación"),
        y=alt.Y("calificaciones:Q", title="Calificaciones"),
        tooltip=[alt.Tooltip("rango:N", title="Rango"), alt.Tooltip("calificaciones:Q", format=",")],
    )
    regla = alt.Chart(pd.DataFrame({"x": [tablero.APROBATORIA]})).mark_rule(color=GRIS, strokeDash=[4, 4]).encode(x="x:Q")
    st.altair_chart((histo + regla).properties(height=320), use_container_width=True)
    st.caption(f"Línea punteada: aprobatoria 6.0 · {kpi['pct_reprobadas']:.1f} % por debajo.")
    with st.expander("Ver tabla"):
        st.dataframe(distribucion[["rango", "calificaciones"]], hide_index=True, use_container_width=True)
