"""Errores comunes del análisis (en su propio módulo para que graficas.py y
riesgo.py los usen sin importarse entre sí)."""


class SinDatosError(Exception):
    """MongoDB no tiene datos para la gráfica o el reporte (¿ya corrió el ETL?)."""
