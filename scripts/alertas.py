"""Casos por revisar a mano. Se guardan en data/final/alertas_*.csv con `make alertas`."""

import re
import unicodedata
from datetime import date

import polars as pl

from src.config import BDC, CONTEOS, ESTABLECIMIENTOS, FDB, FINAL_DIR

MIN_IDENTICOS = 20  # atenciones en el día
MIN_EXTREMO = 200  # atenciones en el día
VECES_MEDIANA = 6

TIPO = re.compile(r"^(sapu|sar|sur|cear|cesfam|centro de salud familiar|posta de salud rural)\b")
GENERICAS = set("de del la el las los y dr dra".split())


def palabras(nombre: str) -> frozenset[str]:
    # "SAPU-Garín" y "Centro de Salud Familiar Garin" -> {"garin"}
    plano = unicodedata.normalize("NFKD", nombre.lower())
    plano = "".join(c if c.isalnum() else " " for c in plano if not unicodedata.combining(c))
    return frozenset(TIPO.sub("", plano).split()) - GENERICAS


def dias_identicos(bdc: pl.LazyFrame) -> pl.DataFrame:
    # Con bdc y no fdb: en las copias a veces cambian las hospitalizaciones.
    dias = (
        bdc.filter(pl.col("Total") > 0)
        .group_by("IdEstablecimiento", "fecha")
        .agg(
            pl.struct("IdCausa", *CONTEOS).hash().sort().implode().hash().first().alias("huella"),
            pl.col("Total").sum().alias("atenciones"),
        )
        .filter(pl.col("atenciones") >= MIN_IDENTICOS)
        .collect()
    )
    return (
        dias.join(dias, on=["fecha", "huella", "atenciones"], suffix="_b")
        .filter(pl.col("IdEstablecimiento") < pl.col("IdEstablecimiento_b"))
        .select(
            pl.col("IdEstablecimiento").alias("codigo_a"),
            pl.col("IdEstablecimiento_b").alias("codigo_b"),
            "fecha",
            "atenciones",
        )
        .sort("codigo_a", "codigo_b", "fecha")
    )


def valores_extremos(fdb: pl.LazyFrame) -> pl.DataFrame:
    mediana = pl.col("Total").median().over("IdEstablecimiento", pl.col("fecha").dt.year())
    return (
        fdb.filter(pl.col("IdCausa") == 1)
        .select("IdEstablecimiento", "fecha", pl.col("Total").alias("atenciones"), mediana.alias("mediana"))
        .filter(
            (pl.col("atenciones") > MIN_EXTREMO) & (pl.col("atenciones") > VECES_MEDIANA * pl.col("mediana"))
        )
        .sort("IdEstablecimiento", "fecha")
        .collect()
    )


def codigos_2019(fdb: pl.LazyFrame, est: pl.DataFrame) -> pl.DataFrame:
    tramos = (
        fdb.filter(pl.col("IdCausa") == 1)
        .group_by("IdEstablecimiento")
        .agg(
            pl.col("fecha").min().alias("inicio"),
            pl.col("fecha").max().alias("fin"),
            pl.col("Total").filter(pl.col("fecha").dt.year() <= 2020).mean().round(1).alias("promedio"),
        )
        .collect()
        .join(est.select("IdEstablecimiento", "NEstablecimiento", "NombreComuna"), on="IdEstablecimiento")
    )
    terminan = tramos.filter(pl.col("fin").is_between(date(2019, 12, 1), date(2019, 12, 31)))
    empiezan = tramos.filter(pl.col("inicio").is_between(date(2020, 1, 1), date(2020, 1, 31)))
    filas = []
    for a, b in (
        terminan.join(empiezan, on="NombreComuna", suffix="_b")
        .select(
            pl.struct("IdEstablecimiento", "NEstablecimiento", "NombreComuna", "fin", "promedio"),
            pl.struct("IdEstablecimiento_b", "NEstablecimiento_b", "inicio_b", "promedio_b").alias("b"),
        )
        .iter_rows()
    ):
        pa, pb = palabras(a["NEstablecimiento"]), palabras(b["NEstablecimiento_b"])
        if not pa or not pb or not (pa <= pb or pb <= pa):
            continue
        filas.append(
            {
                "codigo_anterior": a["IdEstablecimiento"],
                "nombre_anterior": a["NEstablecimiento"],
                "codigo_posterior": b["IdEstablecimiento_b"],
                "nombre_posterior": b["NEstablecimiento_b"],
                "comuna": a["NombreComuna"],
                "ultimo_dia": a["fin"],
                "primer_dia": b["inicio_b"],
                "promedio_diario_2019": a["promedio"],
                "promedio_diario_2020": b["promedio_b"],
                "evidencia": "mismo nombre" if pa == pb else "nombre parcial",
            }
        )
    return pl.DataFrame(filas).sort("codigo_anterior", "codigo_posterior")


def main() -> None:
    pl.Config.set_engine_affinity("streaming")  # por partes, para no agotar la memoria
    fdb, est = pl.scan_parquet(FDB), pl.read_parquet(ESTABLECIMIENTOS)
    for nombre, df in (
        ("dias_identicos", dias_identicos(pl.scan_parquet(BDC))),
        ("valores_extremos", valores_extremos(fdb)),
        ("codigos_2019", codigos_2019(fdb, est)),
    ):
        archivo = FINAL_DIR / f"alertas_{nombre}.csv"
        df.write_csv(archivo)
        print(f"  {archivo.name:<30} {df.height:>5} filas")


if __name__ == "__main__":
    main()
