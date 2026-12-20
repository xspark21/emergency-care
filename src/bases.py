from pathlib import Path

import polars as pl

from src.config import CONTEOS
from src.io import scan_year

LLAVE = ["IdEstablecimiento", "fecha", "IdCausa"]
TIPOS = ["GLOSATIPOESTABLECIMIENTO", "GLOSATIPOATENCION", "GlosaTipoCampana"]

COLS_UBICACION = [
    "IdEstablecimiento",
    "NEstablecimiento",
    "CodigoRegion",
    "NombreRegion",
    "CodigoComuna",
    "NombreComuna",
    "CodigoDependencia",
    "NombreDependencia",
]
COLS_TIEMPO = ["fecha", "semana"]

COLS_FDB = [
    *COLS_UBICACION,
    "IdCausa",
    "seccion",
    "glosa_original",
    "CausaCIE11",
    "DescripcionCIE11",
    "nombre_capitulo",
    "precision_semantica",
    "es_total",
    "es_residual",
    *TIPOS,
    *CONTEOS,
    *COLS_TIEMPO,
]
COLS_BDC = [
    *COLS_UBICACION,
    "IdCausa",
    "CausaCIE11",
    "DescripcionCIE11",
    "nombre_capitulo",
    "precision_semantica",
    "es_residual",
    *CONTEOS,
    *COLS_TIEMPO,
]
COLS_BDO = [
    *COLS_UBICACION,
    "IdCausa",
    "seccion",
    "glosa_original",
    *TIPOS,
    "es_total",
    "es_residual",
    *CONTEOS,
    *COLS_TIEMPO,
]


def sin_copias(df: pl.DataFrame) -> pl.DataFrame:
    """Descarta filas repetidas con el mismo código, fecha, causa y conteos.

    El DEIS publicó 13-823 dos veces en todo 2019, con dos nombres distintos.
    """
    return df.unique(subset=LLAVE + CONTEOS, keep="first", maintain_order=True)


def leer_year(path: Path) -> pl.DataFrame:
    return (
        scan_year(path)
        .with_columns(
            pl.col("IdEstablecimiento", "GlosaCausa").str.strip_chars(),
            pl.col(TIPOS).str.strip_chars().str.to_titlecase(),
            pl.col("fecha").str.to_date("%d/%m/%Y"),
        )
        .collect()
    )


def codigos_origen(path: Path, mapa: pl.DataFrame) -> pl.DataFrame:
    """Código y nombre tal como vienen en el CSV, con el código asignado y sus filas."""
    return (
        scan_year(path)
        .select(pl.col("IdEstablecimiento").str.strip_chars().alias("_id"), "NEstablecimiento", "fecha")
        .group_by("_id", pl.col("NEstablecimiento").str.strip_chars())
        .agg(pl.len().alias("filas"), pl.col("fecha").first().str.slice(-4).cast(pl.Int32).alias("año"))
        .collect()
        .join(mapa, on="_id", how="left", validate="m:1")
        .select(
            "año",
            pl.col("_id").alias("codigo_origen"),
            pl.col("NEstablecimiento").alias("nombre_origen"),
            "IdEstablecimiento",
            "filas",
        )
        .sort("año", "codigo_origen", "nombre_origen")
    )


def procesar_year(path: Path, est: pl.DataFrame, mapa: pl.DataFrame, causas: pl.DataFrame) -> pl.DataFrame:
    df = leer_year(path)
    n_original = df.height
    df = sin_copias(df)
    n_unicas = df.height

    if nuevas := sorted(set(df["IdCausa"].unique()) - set(causas["IdCausa"])):
        raise ValueError(f"{path.name}: causas que no están en deis-cie11: {nuevas}")

    df = df.rename({"IdEstablecimiento": "_id"}).join(mapa, on="_id", how="left", validate="m:1")
    sin_codigo = df.filter(pl.col("IdEstablecimiento").is_null())["_id"].unique().to_list()
    if sin_codigo:
        raise ValueError(f"{path.name}: establecimientos fuera del catálogo: {sin_codigo}")

    # Lo que queda repetido son dos códigos del mismo establecimiento (03-931 y 200910).
    repetidas = pl.struct(LLAVE).is_duplicated()
    dup = df.filter(repetidas)
    if dup.height:
        unidas = dup.group_by(LLAVE, maintain_order=True).agg(
            pl.col(CONTEOS).sum(), pl.exclude([*LLAVE, *CONTEOS]).first()
        )
        df = pl.concat([df.filter(~repetidas), unidas.select(df.columns)])

    print(
        f"  {path.stem[-4:]}: {n_original:>10,} filas | {n_original - n_unicas:>6,} copias"
        f" | {n_unicas - df.height:>4,} unidas | {df.height:>10,} finales"
    )

    return (
        df.drop("_id", "NEstablecimiento", "GlosaCausa")
        .join(causas, on="IdCausa", how="left", validate="m:1")
        .join(est, on="IdEstablecimiento", how="left", validate="m:1")
        .select(COLS_FDB)
        .sort(LLAVE)
    )


def base_clinica(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Atenciones por causa, sin subtotales: sumarla equivale al total de atenciones.

    'TOTAL DEMÁS CAUSAS' (21) se conserva porque el formulario no la desagrega.
    """
    return lf.filter(
        (pl.col("seccion") == "atenciones")
        & (pl.col("CausaCIE11") != "OP00")
        & (~pl.col("es_total") | pl.col("es_residual"))
    ).select(COLS_BDC)


def base_operacional(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Totales, hospitalizaciones, cirugías, espera y demanda. No se debe sumar entera."""
    return lf.filter((pl.col("seccion") != "atenciones") | pl.col("es_total")).select(COLS_BDO)
