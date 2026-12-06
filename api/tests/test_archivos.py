"""Almacén de los archivos de las entregas (#29), contra una carpeta temporal."""

from __future__ import annotations

import io

import pytest

from app.datos.archivos import AlmacenDeArchivos, tipo_por_firma
from app.dominio.excepciones import ArchivoMuyGrandeError, TipoDeArchivoNoPermitidoError

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 100
PDF = b"%PDF-1.7\n" + b"x" * 100


@pytest.mark.parametrize(("contenido", "tipo", "ext"), [
    (JPEG, "image/jpeg", "jpg"), (PNG, "image/png", "png"), (PDF, "application/pdf", "pdf")])
def test_detecta_el_tipo_por_los_primeros_bytes(contenido, tipo, ext):
    assert tipo_por_firma(contenido[:8]) == (tipo, ext)


@pytest.mark.parametrize("contenido", [
    b"", b"MZ\x90\x00 ejecutable de Windows", b"<html><script>", b"GIF89a", b"hola"])
def test_rechaza_lo_que_no_es_jpeg_png_ni_pdf(contenido):
    with pytest.raises(TipoDeArchivoNoPermitidoError):
        tipo_por_firma(contenido)


def test_guarda_con_nombre_de_la_api(tmp_path):
    almacen = AlmacenDeArchivos(tmp_path)
    guardado = almacen.guardar("5", io.BytesIO(PNG))
    carpeta, nombre = guardado.ruta.split("/")
    assert carpeta == "5" and nombre.endswith(".png") and len(nombre) == 32 + 4   # uuid4.hex
    assert (guardado.tamano_bytes, guardado.tipo) == (len(PNG), "image/png")
    assert (tmp_path / guardado.ruta).read_bytes() == PNG
    assert [p.name for p in (tmp_path / "5").iterdir()] == [nombre]   # sin temporales


def test_dos_archivos_iguales_no_se_pisan(tmp_path):
    almacen = AlmacenDeArchivos(tmp_path)
    assert almacen.guardar("5", io.BytesIO(PDF)).ruta != almacen.guardar("5", io.BytesIO(PDF)).ruta


def test_copia_por_bloques_un_archivo_mas_grande_que_un_bloque(tmp_path, monkeypatch):
    monkeypatch.setattr("app.datos.archivos.TAMANO_BLOQUE", 16)
    guardado = AlmacenDeArchivos(tmp_path).guardar("1", io.BytesIO(JPEG))
    assert (tmp_path / guardado.ruta).read_bytes() == JPEG


def test_tipo_invalido_no_deja_nada(tmp_path):
    with pytest.raises(TipoDeArchivoNoPermitidoError):
        AlmacenDeArchivos(tmp_path).guardar("5", io.BytesIO(b"MZ ejecutable"))
    assert list((tmp_path / "5").iterdir()) == []


def test_muy_grande_no_deja_nada(tmp_path, monkeypatch):
    monkeypatch.setattr("app.datos.archivos.TAMANO_BLOQUE", 16)
    almacen = AlmacenDeArchivos(tmp_path, tamano_maximo=50)
    with pytest.raises(ArchivoMuyGrandeError):
        almacen.guardar("5", io.BytesIO(JPEG))          # 104 bytes > 50
    assert list((tmp_path / "5").iterdir()) == []


def test_justo_en_el_maximo_si_se_acepta(tmp_path):
    almacen = AlmacenDeArchivos(tmp_path, tamano_maximo=len(PDF))
    assert almacen.guardar("5", io.BytesIO(PDF)).tamano_bytes == len(PDF)


def test_borrar_y_abrir(tmp_path):
    almacen = AlmacenDeArchivos(tmp_path)
    guardado = almacen.guardar("5", io.BytesIO(PDF))
    assert almacen.abrir(guardado.ruta) == (tmp_path / guardado.ruta).resolve()
    almacen.borrar(guardado.ruta)
    assert almacen.abrir(guardado.ruta) is None
    almacen.borrar(guardado.ruta)                       # ya no existe: no falla


@pytest.mark.parametrize("ruta", ["../fuera.pdf", "5/../../fuera.pdf", "/etc/passwd", ".", ""])
def test_abrir_no_sale_de_la_carpeta(tmp_path, ruta):
    (tmp_path.parent / "fuera.pdf").write_bytes(PDF)
    assert AlmacenDeArchivos(tmp_path / "entregas").abrir(ruta) is None


def test_abrir_una_ruta_vieja_que_nunca_se_subio(tmp_path):
    # Entregas de antes del #29: la app mandaba solo la ruta (p. ej. "entregas/7/foto.jpg").
    assert AlmacenDeArchivos(tmp_path).abrir("entregas/7/foto.jpg") is None


def test_guardar_fuera_de_la_carpeta_es_un_error_de_programa(tmp_path):
    with pytest.raises(ValueError, match="fuera de la carpeta"):
        AlmacenDeArchivos(tmp_path).guardar("../x", io.BytesIO(PDF))
