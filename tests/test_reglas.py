import os
from datetime import date
from io import BytesIO
from itertools import chain
from urllib.error import URLError

import polars as pl
import pytest

from scripts import alertas, descargar
from src import causas, io
from src.bases import base_clinica, base_operacional, codigos_origen, procesar_year
from src.config import CONTEOS, CSV_SCHEMA, EXCEPCIONES_ID, SECCIONES
from src.establecimientos import completar, mapa_ids


@pytest.fixture
def etiquetas():
    return causas.load()


@pytest.fixture
def est():
    ids = [200910, 113823, *EXCEPCIONES_ID.values()]
    return pl.DataFrame(
        {
            "IdEstablecimiento": ids,
            "IdAntiguo": ["03-931", "13-823", *[None] * len(EXCEPCIONES_ID)],
            "NEstablecimiento": [f"E{i}" for i in ids],
        }
    ).with_columns(
        *[pl.lit(1).alias(c) for c in ("CodigoRegion", "CodigoComuna", "CodigoDependencia")],
        *[pl.lit("x").alias(c) for c in ("NombreRegion", "NombreComuna", "NombreDependencia")],
    )


def procesar(tmp_path, est, etiquetas, filas):
    """filas: (código, nombre, IdCausa, total)"""
    csv, parquet = tmp_path / "AtencionesUrgencia2023.csv", tmp_path / "AtencionesUrgencia2023.parquet"
    lineas = [";".join(CSV_SCHEMA)]
    for codigo, nombre, causa, total in filas:
        lineas.append(f"{codigo};{nombre};{causa};x;{total};0;0;0;{total};0;18/09/2023;38;SAPU;X;Ninguna")
    csv.write_text("\n".join(lineas), encoding="latin-1")
    io.convertir(csv, parquet)
    return procesar_year(parquet, est, mapa_ids(est), etiquetas)


def test_elimina_copias_publicadas_con_dos_nombres(tmp_path, est, etiquetas):
    df = procesar(
        tmp_path, est, etiquetas, [("13-823", "SAR Haydee", 1, 50), ("13-823", "SAPU Laura", 1, 50)]
    )
    assert df["Total"].to_list() == [50]


def test_une_dos_codigos_del_mismo_establecimiento(tmp_path, est, etiquetas):
    df = procesar(tmp_path, est, etiquetas, [("03-931", "a", 1, 46), ("200910", "a", 1, 4)])
    assert df.select("IdEstablecimiento", "Total").rows() == [(200910, 50)]


def test_covid_hospitalizado_no_se_mezcla_con_atenciones(tmp_path, est, etiquetas):
    filas = [
        ("13-823", "a", 1, 100),
        ("13-823", "a", 2, 30),
        ("13-823", "a", 4, 30),
        ("13-823", "a", 21, 60),
        ("13-823", "a", 30, 10),
        ("13-823", "a", 32, 3),
        ("13-823", "a", 8, 7),
    ]
    lf = procesar(tmp_path, est, etiquetas, filas).lazy()
    bdc, bdo = base_clinica(lf).collect(), base_operacional(lf).collect()
    assert sorted(bdc["IdCausa"]) == [4, 21, 30]
    assert bdc["Total"].sum() == 100
    assert sorted(bdo["IdCausa"]) == [1, 2, 8, 21, 32]


def test_falla_con_establecimiento_desconocido(tmp_path, est, etiquetas):
    with pytest.raises(ValueError, match="99-999"):
        procesar(tmp_path, est, etiquetas, [("99-999", "a", 1, 1)])


def test_falla_con_causa_desconocida(tmp_path, est, etiquetas):
    with pytest.raises(ValueError, match="no están en deis-cie11"):
        procesar(tmp_path, est, etiquetas, [("13-823", "a", 99, 1)])


def test_falla_si_una_causa_no_tiene_seccion(monkeypatch):
    monkeypatch.setattr(causas, "SECCIONES", SECCIONES | {"espera": [27]})
    with pytest.raises(ValueError, match="28"):
        causas.load()


def test_secciones_y_deis_cie11_tienen_las_mismas_causas(etiquetas):
    assert sorted(etiquetas["IdCausa"]) == sorted(chain.from_iterable(SECCIONES.values()))


def test_codigo_antiguo_con_dos_destinos_falla(est):
    doble = est.with_columns(pl.lit("13-823").alias("IdAntiguo"))
    with pytest.raises(ValueError, match="más de un destino"):
        mapa_ids(doble)


def test_completar_agrega_los_que_faltan_y_conserva_los_demas():
    def catalogo(*filas):
        columnas = ["IdEstablecimiento", "TipoEstablecimiento", "CodigoDependencia", "NombreDependencia"]
        return pl.DataFrame(filas, schema=columnas, orient="row")

    base = catalogo((1, "CEAR", 24, "Servicio de Salud Del Reloncaví"), (2, "SAR", 24, "SEREMI de Salud"))
    nuevos = catalogo((1, "Otro", 24, "x"), (3, "SAPU", 24, "Servicio de Salud Reloncaví"))
    assert completar(base, nuevos).rows() == [
        *base.rows(),
        (3, "SAPU", 24, "Servicio de Salud Del Reloncaví"),
    ]


def test_una_descarga_cortada_no_se_acepta(tmp_path, monkeypatch):
    class Respuesta(BytesIO):
        headers = {"Content-Length": "100"}

    monkeypatch.setattr(descargar, "abrir", lambda url: Respuesta(b"x" * 40))
    with pytest.raises(URLError, match="40 de 100"):
        descargar.bajar("", tmp_path / "a.zip")


def test_no_reemplaza_por_un_archivo_incompleto(tmp_path):
    antes, nuevo = tmp_path / "a.csv", tmp_path / "a.tmp"
    antes.write_text("x" * 100)
    nuevo.write_text("x" * 50)
    with pytest.raises(ValueError, match="más chico"):
        descargar.reemplazar(nuevo, antes)
    assert antes.stat().st_size == 100


def test_cada_causa_tiene_una_sola_seccion():
    ids = list(chain.from_iterable(SECCIONES.values()))
    assert len(ids) == len(set(ids))


def test_convierte_latin1_y_detecta_csv_actualizado(tmp_path, monkeypatch):
    raw, parquet = tmp_path / "raw", tmp_path / "parquet"
    raw.mkdir()
    monkeypatch.setattr(io, "RAW_DIR", raw)
    monkeypatch.setattr(io, "PARQUET_DIR", parquet)

    def publicar(nombre):
        fila = f"1;{nombre};1;x;5;0;0;0;5;0;18/09/2023;38;SAPU;X;Ninguna"
        (raw / "a.csv").write_text(";".join(CSV_SCHEMA) + "\n" + fila, encoding="latin-1")

    publicar("Ñuñoa")
    io.a_parquet()
    assert pl.read_parquet(parquet / "a.parquet")["NEstablecimiento"].to_list() == ["Ñuñoa"]
    assert [p.name for p in parquet.iterdir()] == ["a.parquet"]

    publicar("Aysén")
    os.utime(raw / "a.csv", (4e9, 4e9))
    io.a_parquet()
    assert pl.read_parquet(parquet / "a.parquet")["NEstablecimiento"].to_list() == ["Aysén"]


def test_conteos_son_columnas_del_csv():
    assert set(CONTEOS) <= set(CSV_SCHEMA)


def test_sapu_gustavo_molina_sigue_en_su_codigo_de_2020():
    assert EXCEPCIONES_ID["10-852"] == 200124


def test_codigos_origen_conserva_codigo_y_nombre_del_csv(tmp_path, est, etiquetas):
    procesar(tmp_path, est, etiquetas, [("13-823", "SAR Haydee", 1, 50), ("13-823", "SAPU Laura", 1, 50)])
    origen = codigos_origen(tmp_path / "AtencionesUrgencia2023.parquet", mapa_ids(est))
    assert origen.rows() == [
        (2023, "13-823", "SAPU Laura", 113823, 1),
        (2023, "13-823", "SAR Haydee", 113823, 1),
    ]


def dia(codigo, total, fecha=date(2021, 3, 1)):
    edades = {c: 0 for c in CONTEOS} | {"Total": total, "De_15_a_64": total}
    return {"IdEstablecimiento": codigo, "fecha": fecha, "IdCausa": 1, **edades}


def test_dias_identicos_marca_dias_iguales_y_omite_los_pequeños():
    filas = [dia(1, 50), dia(2, 50), dia(3, 51)]
    filas += [dia(i, 5, date(2021, 3, 2)) for i in (1, 2)]
    assert alertas.dias_identicos(pl.LazyFrame(filas)).rows() == [(1, 2, date(2021, 3, 1), 50)]


def test_picos_compara_con_la_mediana_del_año():
    filas = [dia(1, 15, date(2025, 9, d)) for d in range(1, 10)] + [dia(1, 5211, date(2025, 9, 13))]
    assert alertas.valores_extremos(pl.LazyFrame(filas))["atenciones"].to_list() == [5211]


def test_nombres_equivalentes_ignoran_tipo_y_tildes():
    assert alertas.palabras("SAPU-Garín") == alertas.palabras("Centro de Salud Familiar Garin")
    assert alertas.palabras("SAPU Centro Sur de Antofagasta") == {"centro", "sur", "antofagasta"}
