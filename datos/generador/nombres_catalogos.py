"""Nombres de carreras y materias para la demo (#103).

Inspirados en planes de estudio reales; no son el plan oficial de ninguna universidad.
Una carrera por cada clave "<centro>-<n>" (3 por centro) y 12 materias por carrera,
en el orden en que el generador numera sus claves (M<carrera>-01 ... -12): dos por semestre,
del 1.º al 6.º. De aquí salen el generador y db/19_nombres_catalogos.sql.
"""

from __future__ import annotations

CARRERAS: dict[str, tuple[str, tuple[str, ...]]] = {
    "CCB-1": ("Licenciatura en Matemáticas Aplicadas", (
        "Cálculo Diferencial", "Álgebra Superior",
        "Cálculo Integral", "Geometría Analítica",
        "Cálculo Vectorial", "Álgebra Lineal",
        "Ecuaciones Diferenciales", "Probabilidad",
        "Análisis Numérico", "Estadística Matemática",
        "Optimización", "Modelación Matemática",
    )),
    "CCB-2": ("Ingeniería en Sistemas Computacionales", (
        "Cálculo Diferencial", "Programación I",
        "Cálculo Integral", "Programación II",
        "Álgebra Lineal", "Estructuras de Datos",
        "Bases de Datos", "Sistemas Operativos",
        "Redes de Computadoras", "Bases de Datos Distribuidas",
        "Ingeniería de Datos", "Seguridad en Sistemas",
    )),
    "CCB-3": ("Ingeniería en Computación Inteligente", (
        "Fundamentos de Programación", "Matemáticas Discretas",
        "Programación Orientada a Objetos", "Cálculo",
        "Probabilidad y Estadística", "Estructuras de Datos",
        "Aprendizaje Automático", "Bases de Datos",
        "Redes Neuronales", "Visión por Computadora",
        "Procesamiento de Lenguaje Natural", "Ética de la Inteligencia Artificial",
    )),
    "CCEA-1": ("Licenciatura en Contaduría Pública", (
        "Contabilidad Básica", "Matemáticas Financieras",
        "Contabilidad Intermedia", "Derecho Mercantil",
        "Costos I", "Microeconomía",
        "Costos II", "Derecho Fiscal",
        "Auditoría", "Contribuciones de Personas Morales",
        "Finanzas Corporativas", "Contabilidad Gubernamental",
    )),
    "CCEA-2": ("Licenciatura en Administración de Empresas", (
        "Fundamentos de Administración", "Contabilidad General",
        "Matemáticas para los Negocios", "Microeconomía",
        "Estadística para los Negocios", "Comportamiento Organizacional",
        "Mercadotecnia", "Administración de Recursos Humanos",
        "Administración Financiera", "Administración de Operaciones",
        "Planeación Estratégica", "Emprendimiento",
    )),
    "CCEA-3": ("Licenciatura en Mercadotecnia", (
        "Fundamentos de Mercadotecnia", "Introducción a la Economía",
        "Comportamiento del Consumidor", "Estadística",
        "Investigación de Mercados", "Comunicación Publicitaria",
        "Precios y Distribución", "Mercadotecnia Digital",
        "Ventas", "Mercadotecnia Internacional",
        "Plan de Mercadotecnia", "Gestión de Marca",
    )),
    "CCA-1": ("Médico Veterinario Zootecnista", (
        "Anatomía Veterinaria I", "Bioquímica",
        "Anatomía Veterinaria II", "Histología",
        "Fisiología Veterinaria", "Microbiología",
        "Farmacología Veterinaria", "Nutrición Animal",
        "Patología General", "Parasitología",
        "Clínica de Pequeñas Especies", "Producción de Bovinos",
    )),
    "CCA-2": ("Ingeniería Agronómica", (
        "Botánica", "Química General",
        "Edafología", "Matemáticas para la Agronomía",
        "Fisiología Vegetal", "Agrometeorología",
        "Fitopatología", "Entomología Agrícola",
        "Sistemas de Riego", "Fitomejoramiento",
        "Manejo Poscosecha", "Administración Agropecuaria",
    )),
    "CCA-3": ("Ingeniería en Industrias Alimentarias", (
        "Química General", "Cálculo",
        "Química Orgánica", "Microbiología General",
        "Bioquímica de Alimentos", "Fisicoquímica",
        "Microbiología de Alimentos", "Operaciones Unitarias I",
        "Operaciones Unitarias II", "Tecnología de Lácteos",
        "Control de Calidad", "Desarrollo de Productos",
    )),
    "CCS-1": ("Médico Cirujano", (
        "Anatomía Humana", "Bioquímica Médica",
        "Histología", "Embriología",
        "Fisiología", "Microbiología Médica",
        "Farmacología", "Patología",
        "Propedéutica Médica", "Epidemiología",
        "Medicina Interna", "Cirugía General",
    )),
    "CCS-2": ("Licenciatura en Enfermería", (
        "Fundamentos de Enfermería", "Anatomía y Fisiología",
        "Bioquímica", "Enfermería Comunitaria",
        "Farmacología", "Enfermería Médico-Quirúrgica I",
        "Enfermería Médico-Quirúrgica II", "Enfermería Materno-Infantil",
        "Enfermería Pediátrica", "Salud Mental",
        "Gestión de Servicios de Enfermería", "Enfermería Geriátrica",
    )),
    "CCS-3": ("Licenciatura en Nutrición", (
        "Química General", "Anatomía y Fisiología",
        "Bioquímica de la Nutrición", "Alimentos y Cultura",
        "Nutrición Humana", "Bromatología",
        "Evaluación del Estado de Nutrición", "Dietética",
        "Nutrición Clínica", "Nutrición Comunitaria",
        "Nutrición Deportiva", "Administración de Servicios de Alimentos",
    )),
    "CCSH-1": ("Licenciatura en Derecho", (
        "Introducción al Estudio del Derecho", "Derecho Romano",
        "Teoría del Estado", "Derecho Civil I",
        "Derecho Constitucional", "Derecho Penal I",
        "Derecho Civil II", "Derecho Administrativo",
        "Derecho Procesal Civil", "Derecho Mercantil",
        "Derecho Laboral", "Amparo",
    )),
    "CCSH-2": ("Licenciatura en Psicología", (
        "Introducción a la Psicología", "Bases Biológicas de la Conducta",
        "Psicología del Desarrollo", "Estadística Aplicada",
        "Teorías de la Personalidad", "Psicología Social",
        "Evaluación Psicológica", "Psicopatología",
        "Psicología Clínica", "Psicología Educativa",
        "Psicología Organizacional", "Intervención en Crisis",
    )),
    "CCSH-3": ("Licenciatura en Trabajo Social", (
        "Introducción al Trabajo Social", "Sociología",
        "Antropología Social", "Metodología de la Investigación",
        "Trabajo Social de Casos", "Política Social",
        "Trabajo Social de Grupos", "Desarrollo Comunitario",
        "Trabajo Social en Salud", "Planeación Social",
        "Evaluación de Proyectos Sociales", "Trabajo Social Familiar",
    )),
    "CCDC-1": ("Arquitectura", (
        "Taller de Diseño Arquitectónico I", "Dibujo Arquitectónico",
        "Taller de Diseño Arquitectónico II", "Historia de la Arquitectura",
        "Estructuras I", "Instalaciones",
        "Estructuras II", "Urbanismo",
        "Taller de Diseño Arquitectónico III", "Procedimientos Constructivos",
        "Administración de Obra", "Diseño Sustentable",
    )),
    "CCDC-2": ("Licenciatura en Diseño Gráfico", (
        "Dibujo", "Teoría del Color",
        "Tipografía", "Fotografía",
        "Diseño Editorial", "Ilustración",
        "Identidad Corporativa", "Diseño Web",
        "Animación", "Diseño de Empaque",
        "Diseño de Interfaces", "Portafolio Profesional",
    )),
    "CCDC-3": ("Ingeniería Civil", (
        "Cálculo Diferencial", "Dibujo Técnico",
        "Cálculo Integral", "Estática",
        "Mecánica de Materiales", "Topografía",
        "Análisis Estructural", "Mecánica de Suelos",
        "Hidráulica", "Concreto Reforzado",
        "Vías Terrestres", "Costos y Presupuestos",
    )),
}


def _texto(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


def sql_de_nombres() -> str:
    """El script que pone estos nombres en una base ya cargada (solo nombres; nada de ids ni claves)."""
    carreras = ",\n".join(f"    ({_texto(clave)}, {_texto(nombre)})" for clave, (nombre, _) in CARRERAS.items())
    materias = ",\n".join(
        f"    ({_texto(f'M{i:02d}-{n:02d}')}, {_texto(materia)})"
        for i, (_, lista) in enumerate(CARRERAS.values(), start=1)
        for n, materia in enumerate(lista, start=1)
    )
    return PLANTILLA_SQL.format(carreras=carreras, materias=materias)


PLANTILLA_SQL = """\
-- =====================================================================
-- SIGAF · db/19_nombres_catalogos.sql  (generado: datos/generador/nombres_catalogos.py)
-- Nombres reales en carrera y materia para la demo. Solo cambia "nombre":
-- ids, claves, créditos y semestre_sugerido se quedan. Son tablas replicadas:
-- se corre en el primario de A y en el de B. Re-ejecutable (solo toca lo que
-- tenga otro nombre). Falla si falta alguna clave, para no dejar la mitad.
-- Se aplica en una sola transacción: psql -1 -v ON_ERROR_STOP=1 -f ...
-- Inspirados en planes reales; no son el plan oficial de ninguna universidad.
-- =====================================================================
SET search_path TO sigaf;

CREATE TEMP TABLE nuevo_nombre_carrera (clave text PRIMARY KEY, nombre text NOT NULL);
INSERT INTO nuevo_nombre_carrera VALUES
{carreras};

CREATE TEMP TABLE nuevo_nombre_materia (clave text PRIMARY KEY, nombre text NOT NULL);
INSERT INTO nuevo_nombre_materia VALUES
{materias};

DO $$
BEGIN
    IF (SELECT count(*) FROM carrera c JOIN nuevo_nombre_carrera n USING (clave)) <> 18
       OR (SELECT count(*) FROM materia m JOIN nuevo_nombre_materia n USING (clave)) <> 216 THEN
        RAISE EXCEPTION 'Faltan claves de carrera o materia: no se cambia nada';
    END IF;
END $$;

WITH cambio AS (
    UPDATE carrera c SET nombre = n.nombre FROM nuevo_nombre_carrera n
     WHERE c.clave = n.clave AND c.nombre IS DISTINCT FROM n.nombre RETURNING 1)
SELECT 'carreras cambiadas: ' || count(*) FROM cambio;
WITH cambio AS (
    UPDATE materia m SET nombre = n.nombre FROM nuevo_nombre_materia n
     WHERE m.clave = n.clave AND m.nombre IS DISTINCT FROM n.nombre RETURNING 1)
SELECT 'materias cambiadas: ' || count(*) FROM cambio;

SELECT 'con el nombre nuevo: carreras ' || (SELECT count(*) FROM carrera c JOIN nuevo_nombre_carrera n
                                            ON n.clave = c.clave AND n.nombre = c.nombre)
    || ' de 18, materias ' || (SELECT count(*) FROM materia m JOIN nuevo_nombre_materia n
                                 ON n.clave = m.clave AND n.nombre = m.nombre) || ' de 216';
SELECT 'huella de los catálogos: ' || md5((SELECT string_agg(carrera_id || clave || nombre, ',' ORDER BY carrera_id) FROM carrera)
    || (SELECT string_agg(materia_id || clave || nombre || creditos || coalesce(semestre_sugerido, 0), ',' ORDER BY materia_id)
        FROM materia));
"""


if __name__ == "__main__":
    print(sql_de_nombres(), end="")
