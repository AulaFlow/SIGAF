"""Las gráficas de SIGAF, con datos de MongoDB y Matplotlib: las 3 que eligió
el equipo más 2 de la alerta de riesgo (``riesgo_alumno``, ver riesgo.py).

Cada gráfica es una subclase de ``Grafica`` (polimorfismo): define su
consulta a MongoDB (``pipeline``) y cómo dibujar el resultado (``dibujar``);
la clase base se encarga de pedir los datos, armar la figura y guardarla.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")   # sin ventana: genera archivos PNG
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .errores import SinDatosError
from .repositorio import RepositorioAnalitico
from .riesgo import (
    AMARILLO,
    INCUMPLIDAS_AMARILLO,
    PROMEDIO_AMARILLO,
    PROMEDIO_ROJO,
    ROJO,
    VERDE,
)

log = logging.getLogger(__name__)

# Paleta validada (contraste y daltonismo) para fondo claro
FONDO = "#fcfcfb"
TEXTO = "#0b0b0b"
TEXTO_2 = "#52514e"
REJILLA = "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]   # azul, naranja, aqua
APROBATORIA = 6.0
# Colores de ESTADO (no de serie) para el semáforo: rojo, ámbar y verde de la paleta
# validada. Nunca van solos: llevan etiqueta y, en la dispersión, una forma distinta.
COLOR_SEMAFORO = {ROJO: "#dc3c3d", AMARILLO: "#fbb315", VERDE: "#0aac23"}
TEXTO_SOBRE = {ROJO: "white", AMARILLO: "#0b0b0b", VERDE: "white"}   # etiqueta dentro de la barra
FORMA_SEMAFORO = {ROJO: "^", AMARILLO: "s", VERDE: "o"}
NOMBRE_SEMAFORO = {ROJO: "Rojo", AMARILLO: "Amarillo", VERDE: "Verde"}


class Grafica(ABC):
    """Plantilla común de las gráficas."""

    titulo: str
    coleccion: str
    archivo: str
    pista = "¿ya corrió el ETL?"
    # True: la colección la llena otro comando (no el ETL); si no existe, generar_todas
    # se salta la gráfica con un aviso en lugar de fallar.
    opcional = False

    def __init__(self, repositorio: RepositorioAnalitico, periodo: str | None = None) -> None:
        self._repo = repositorio
        self._periodo = periodo

    def _filtro_periodo(self) -> list[dict[str, Any]]:
        return [{"$match": {"periodo": self._periodo}}] if self._periodo else []

    @abstractmethod
    def pipeline(self) -> list[dict[str, Any]]:
        """Consulta de agregación en MongoDB."""

    @abstractmethod
    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        """Dibuja los datos en los ejes."""

    def generar(self) -> Figure:
        datos = self._repo.agregar(self.coleccion, self.pipeline())
        if not datos:
            raise SinDatosError(f"No hay datos en {self.coleccion} para '{self.titulo}' ({self.pista})")
        fig, ax = plt.subplots(figsize=(9, 5.2), dpi=150, facecolor=FONDO)
        ax.set_facecolor(FONDO)
        for lado in ("top", "right"):
            ax.spines[lado].set_visible(False)
        for lado in ("left", "bottom"):
            ax.spines[lado].set_color(REJILLA)
        ax.tick_params(colors=TEXTO_2, labelsize=9)
        ax.set_axisbelow(True)
        self.dibujar(ax, datos)
        sub = f" · periodo {self._periodo}" if self._periodo else ""
        ax.set_title(self.titulo + sub, loc="left", fontsize=13, color=TEXTO, pad=14)
        fig.tight_layout()
        return fig

    def guardar(self, carpeta: str | Path) -> Path:
        ruta = Path(carpeta) / self.archivo
        ruta.parent.mkdir(parents=True, exist_ok=True)
        fig = self.generar()
        try:
            fig.savefig(ruta, facecolor=FONDO)
        finally:
            plt.close(fig)   # libera memoria aunque falle el guardado
        return ruta


class DistribucionCalificaciones(Grafica):
    """Histograma de calificaciones de 0 a 10 con la línea de aprobación."""

    titulo = "Distribución de calificaciones"
    coleccion = "historico_calificaciones"
    archivo = "1_distribucion_calificaciones.png"

    def __init__(self, repositorio: RepositorioAnalitico, periodo: str | None = None,
                 tipo: str | None = None) -> None:
        super().__init__(repositorio, periodo)
        self._tipo = tipo          # parcial1, parcial2, parcial3, final o None (todas)

    def pipeline(self) -> list[dict[str, Any]]:
        por_tipo = [{"$match": {"tipo": self._tipo}}] if self._tipo else []
        return [*self._filtro_periodo(), *por_tipo, {"$project": {"_id": 0, "valor": 1}}]

    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        valores = [d["valor"] for d in datos]
        ax.hist(valores, bins=[i / 2 for i in range(21)], color=SERIES[0],
                edgecolor=FONDO, linewidth=2)
        ax.axvline(APROBATORIA, color=TEXTO_2, linestyle="--", linewidth=1.2)
        reprobadas = sum(v < APROBATORIA for v in valores) / len(valores) * 100
        ax.annotate(f"Aprobatoria 6.0 · {reprobadas:.1f} % por debajo", xy=(APROBATORIA, 1),
                    xycoords=("data", "axes fraction"), xytext=(6, -14), textcoords="offset points",
                    color=TEXTO_2, fontsize=9)
        ax.set_xlim(0, 10)
        ax.set_xticks(range(11))
        ax.set_xlabel("Calificación", color=TEXTO_2)
        ax.set_ylabel(f"Calificaciones registradas (total {len(valores):,})", color=TEXTO_2)
        ax.grid(axis="y", color=REJILLA, linewidth=0.8)


class PromedioPorMateria(Grafica):
    """Barras horizontales: las materias con el promedio más bajo."""

    titulo = "Materias con el promedio más bajo"
    coleccion = "resumen_grupo"
    archivo = "2_promedio_por_materia.png"

    def __init__(self, repositorio: RepositorioAnalitico, periodo: str | None = None,
                 cuantas: int = 12) -> None:
        super().__init__(repositorio, periodo)
        self._cuantas = cuantas

    def pipeline(self) -> list[dict[str, Any]]:
        return [
            *self._filtro_periodo(),
            {"$match": {"promedio": {"$ne": None}}},
            {"$group": {"_id": "$materia_clave", "materia": {"$first": "$materia"},
                        "promedio": {"$avg": "$promedio"}, "alumnos": {"$sum": "$alumnos"}}},
            {"$sort": {"promedio": 1}},
            {"$limit": self._cuantas},
        ]

    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        datos = list(reversed(datos))          # la más baja queda arriba
        etiquetas = [f"{d['_id']} · {d['materia']}"[:42] for d in datos]
        promedios = [d["promedio"] for d in datos]
        barras = ax.barh(etiquetas, promedios, color=SERIES[0], height=0.6)
        for barra, d in zip(barras, datos):
            ax.text(barra.get_width() + 0.08, barra.get_y() + barra.get_height() / 2,
                    f"{d['promedio']:.2f}  ({d['alumnos']} alumnos)", va="center", fontsize=8, color=TEXTO_2)
        ax.axvline(APROBATORIA, color=TEXTO_2, linestyle="--", linewidth=1.2)
        ax.set_xlim(0, 10)
        ax.set_xlabel("Promedio de parciales", color=TEXTO_2)
        ax.grid(axis="x", color=REJILLA, linewidth=0.8)


class EntregasPorCentro(Grafica):
    """Barras apiladas: entregas a tiempo, tardías y no entregadas por centro."""

    titulo = "Entregas a tiempo vs tardías por centro académico"
    coleccion = "actividad_alumno"
    archivo = "3_entregas_a_tiempo_vs_tardias.png"
    CATEGORIAS = (("a_tiempo", "A tiempo"), ("tardias", "Tardías"), ("no_entregadas", "No entregadas"))

    def pipeline(self) -> list[dict[str, Any]]:
        return [
            *self._filtro_periodo(),
            {"$group": {"_id": "$centro",
                        "a_tiempo": {"$sum": "$entregas_a_tiempo"},
                        "tardias": {"$sum": "$entregas_tardias"},
                        "no_entregadas": {"$sum": "$no_entregadas"}}},
            {"$sort": {"_id": 1}},
        ]

    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        centros = [d["_id"] for d in datos]
        totales = [sum(d[c] for c, _ in self.CATEGORIAS) or 1 for d in datos]
        base = [0.0] * len(datos)
        for (clave, nombre), color in zip(self.CATEGORIAS, SERIES):
            pct = [d[clave] / t * 100 for d, t in zip(datos, totales)]
            ax.bar(centros, pct, bottom=base, color=color, label=nombre, width=0.6,
                   edgecolor=FONDO, linewidth=2)
            if clave == "a_tiempo":
                for x, p in enumerate(pct):
                    ax.text(x, p / 2, f"{p:.0f} %", ha="center", va="center", fontsize=9, color="white")
            base = [b + p for b, p in zip(base, pct)]
        ax.set_ylim(0, 100)
        ax.set_ylabel("% de las tareas vencidas", color=TEXTO_2)
        ax.grid(axis="y", color=REJILLA, linewidth=0.8)
        ax.legend(frameon=False, ncols=3, loc="upper left", bbox_to_anchor=(0, -0.08), fontsize=9,
                  labelcolor=TEXTO)


class AsistenciaPorMateria(Grafica):
    """Barras horizontales: las materias con menor asistencia, ponderada por alumnos.

    La usa el tablero de Streamlit; no está en ``GRAFICAS`` (el CLI sigue generando las mismas)."""

    titulo = "Materias con menor asistencia"
    coleccion = "resumen_grupo"
    archivo = "asistencia_por_materia.png"

    def __init__(self, repositorio: RepositorioAnalitico, periodo: str | None = None,
                 cuantas: int = 15) -> None:
        super().__init__(repositorio, periodo)
        self._cuantas = cuantas

    def pipeline(self) -> list[dict[str, Any]]:
        # Ponderada: un grupo de 30 alumnos pesa más que uno de 10 (igual que tablero.asistencia_por_materia)
        return [
            *self._filtro_periodo(),
            {"$match": {"pct_asistencia": {"$ne": None}, "alumnos": {"$gt": 0}}},
            {"$group": {"_id": "$materia_clave", "materia": {"$first": "$materia"},
                        "alumnos": {"$sum": "$alumnos"},
                        "ponderado": {"$sum": {"$multiply": ["$pct_asistencia", "$alumnos"]}}}},
            {"$project": {"materia": 1, "alumnos": 1, "pct": {"$divide": ["$ponderado", "$alumnos"]}}},
            {"$sort": {"pct": 1, "_id": 1}},
            {"$limit": self._cuantas},
        ]

    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        datos = list(reversed(datos))          # la más baja queda arriba
        etiquetas = [f"{d['_id']} · {d['materia']}"[:42] for d in datos]
        barras = ax.barh(etiquetas, [d["pct"] for d in datos], color=SERIES[0], height=0.6)
        for barra, d in zip(barras, datos):
            ax.text(barra.get_width() + 0.8, barra.get_y() + barra.get_height() / 2,
                    f"{d['pct']:.1f} %  ({d['alumnos']} alumnos)", va="center", fontsize=8, color=TEXTO_2)
        ax.set_xlim(0, 115)                    # espacio para la etiqueta de la barra de 100 %
        ax.set_xticks(range(0, 101, 20))
        ax.set_xlabel("% de asistencia", color=TEXTO_2)
        ax.grid(axis="x", color=REJILLA, linewidth=0.8)


class SemaforoPorCentro(Grafica):
    """Barras apiladas al 100 %: qué parte de los alumnos de cada centro está en rojo,
    amarillo o verde. Rojo va abajo, pegado a la base, para comparar centros a simple vista."""

    titulo = "Semáforo de riesgo por centro académico"
    coleccion = "riesgo_alumno"
    archivo = "4_semaforo_por_centro.png"
    pista = "corre antes: python -m analitica riesgo"
    opcional = True
    ETIQUETA_MINIMA = 6.0    # % debajo del cual el segmento es muy bajo para escribirle el número

    def pipeline(self) -> list[dict[str, Any]]:
        def contar(color: str) -> dict[str, Any]:
            return {"$sum": {"$cond": [{"$eq": ["$semaforo", color]}, 1, 0]}}
        return [
            *self._filtro_periodo(),
            {"$group": {"_id": "$centro", ROJO: contar(ROJO), AMARILLO: contar(AMARILLO), VERDE: contar(VERDE)}},
            {"$sort": {"_id": 1}},
        ]

    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        totales = [sum(d[c] for c in COLOR_SEMAFORO) or 1 for d in datos]
        x = range(len(datos))
        base = [0.0] * len(datos)
        for color in (ROJO, AMARILLO, VERDE):
            pct = [d[color] / t * 100 for d, t in zip(datos, totales)]
            ax.bar(x, pct, bottom=base, color=COLOR_SEMAFORO[color], label=NOMBRE_SEMAFORO[color],
                   width=0.6, edgecolor=FONDO, linewidth=2)
            for i, (p, b) in enumerate(zip(pct, base)):
                if p >= self.ETIQUETA_MINIMA:
                    ax.text(i, b + p / 2, f"{p:.0f} %", ha="center", va="center", fontsize=9,
                            color=TEXTO_SOBRE[color])
            base = [b + p for b, p in zip(base, pct)]
        ax.set_xticks(list(x), [f"{d['_id']}\n{t:,} alumnos" for d, t in zip(datos, totales)])
        ax.set_ylim(0, 100)
        ax.set_ylabel("% de los alumnos del centro", color=TEXTO_2)
        ax.grid(axis="y", color=REJILLA, linewidth=0.8)
        ax.legend(frameon=False, ncols=3, loc="upper left", bbox_to_anchor=(0, -0.14), fontsize=9,
                  labelcolor=TEXTO)


class DispersionRiesgo(Grafica):
    """Un punto por alumno: promedio contra % de entregas incumplidas, con su color de
    semáforo y las líneas de los umbrales. La franja de abajo (promedio < 6) es la zona roja."""

    titulo = "Promedio contra entregas incumplidas"
    coleccion = "riesgo_alumno"
    archivo = "5_promedio_vs_incumplidas.png"
    pista = "corre antes: python -m analitica riesgo"
    opcional = True

    def pipeline(self) -> list[dict[str, Any]]:
        return [*self._filtro_periodo(),
                {"$project": {"_id": 0, "promedio": 1, "pct_incumplidas": 1, "semaforo": 1}}]

    def dibujar(self, ax: Axes, datos: list[dict[str, Any]]) -> None:
        con_promedio = [d for d in datos if d.get("promedio") is not None]
        # Zona roja por promedio (toda la franja de abajo), muy tenue: guía, no dato
        ax.add_patch(Rectangle((0, 0), 100, PROMEDIO_ROJO,
                               color=COLOR_SEMAFORO[ROJO], alpha=0.07, linewidth=0, zorder=0))
        # Umbrales: rojo con guiones, amarillo punteado (las entregas solo tienen umbral de amarillo)
        for valor, estilo in ((PROMEDIO_ROJO, "--"), (PROMEDIO_AMARILLO, ":")):
            ax.axhline(valor, color=TEXTO_2, linestyle=estilo, linewidth=1.1, zorder=1)
            ax.text(100, valor, f" {valor:g}", va="center", ha="left", fontsize=8, color=TEXTO_2)
        ax.axvline(INCUMPLIDAS_AMARILLO, color=TEXTO_2, linestyle=":", linewidth=1.1, zorder=1)
        ax.text(INCUMPLIDAS_AMARILLO, 10, f"{INCUMPLIDAS_AMARILLO:g} %", va="bottom", ha="center", fontsize=8,
                color=TEXTO_2)
        # Verde primero y rojo al final: los de riesgo quedan encima y no se tapan
        for color in (VERDE, AMARILLO, ROJO):
            puntos = [d for d in con_promedio if d["semaforo"] == color]
            ax.scatter([d["pct_incumplidas"] for d in puntos], [d["promedio"] for d in puntos],
                       s=22, marker=FORMA_SEMAFORO[color], color=COLOR_SEMAFORO[color], alpha=0.6,
                       edgecolors=FONDO, linewidths=0.5, zorder=2,
                       label=f"{NOMBRE_SEMAFORO[color]} ({len(puntos):,})")
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 10)
        ax.set_xlabel("% de entregas incumplidas (tardías + no entregadas)", color=TEXTO_2)
        ax.set_ylabel("Promedio", color=TEXTO_2)
        ax.grid(color=REJILLA, linewidth=0.6, zorder=0)
        ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.06, 1), fontsize=9, labelcolor=TEXTO,
                  handletextpad=0.3)
        nota = ("El color también cuenta las faltas:\nun punto rojo fuera de la zona\nsombreada tiene muchas faltas.")
        sin_promedio = len(datos) - len(con_promedio)
        if sin_promedio:
            nota += f"\n\n{sin_promedio:,} alumnos sin calificaciones\nno aparecen (no tienen promedio)."
        ax.text(1.06, 0.62, nota, transform=ax.transAxes, va="top", fontsize=8, color=TEXTO_2)


GRAFICAS: tuple[type[Grafica], ...] = (DistribucionCalificaciones, PromedioPorMateria, EntregasPorCentro,
                                       SemaforoPorCentro, DispersionRiesgo)


def generar_todas(repo: RepositorioAnalitico, carpeta: str | Path, periodo: str | None = None) -> list[Path]:
    """Genera las gráficas y devuelve sus rutas.

    Las opcionales (las de riesgo) se saltan con un aviso si su colección está vacía o no
    existe: así ``graficas`` funciona con solo haber corrido el ETL. Si la colección sí tiene
    datos pero no del periodo pedido, fallan con ``SinDatosError`` como las demás.
    """
    rutas = []
    for cls in GRAFICAS:
        if cls.opcional and repo.contar(cls.coleccion) == 0:
            log.warning("Se salta '%s': no hay datos en %s (%s)", cls.titulo, cls.coleccion, cls.pista)
            continue
        rutas.append(cls(repo, periodo).guardar(carpeta))
    return rutas
