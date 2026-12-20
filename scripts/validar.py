"""Verifica las salidas contra los CSV de origen. Termina con error si algo no cuadra."""

import sys

import polars as pl

from src import causas
from src.config import BDC, BDO, CODIGOS_ORIGEN, CONTEOS, ESTABLECIMIENTOS, FDB, PARQUET_DIR
from src.io import scan_year

errores = 0


def check(nombre: str, ok: bool, detalle: object = "") -> None:
    global errores
    errores += not ok
    print(f"  {'ok' if ok else '!!'}  {nombre}" + ("" if ok else f"\n{detalle}"))


def totales(lf: pl.LazyFrame) -> pl.DataFrame:
    return (
        lf.group_by(pl.col("fecha").dt.year().alias("año"), "IdCausa")
        .agg(pl.col(CONTEOS).sum())
        .sort("año", "IdCausa")
        .collect()
    )


def leer_origen(origen: pl.DataFrame) -> tuple[pl.DataFrame, int, int]:
    """De los CSV: totales sin copias, copias exactas y filas unidas por tener dos códigos."""
    vigente = origen.select("codigo_origen", "IdEstablecimiento").unique()
    # Solo pueden unirse los códigos que comparten destino.
    compartidos = vigente.filter(pl.col("IdEstablecimiento").is_duplicated())
    partes, copias, unidas = [], 0, 0
    for archivo in sorted(PARQUET_DIR.glob("AtencionesUrgencia*.parquet")):
        filas = (
            scan_year(archivo)
            .select(
                pl.col("IdEstablecimiento").str.strip_chars().alias("codigo_origen"),
                pl.col("fecha").str.to_date("%d/%m/%Y"),
                "IdCausa",
                *CONTEOS,
            )
            .collect()
        )
        unicas = filas.unique()
        dobles = unicas.join(compartidos, on="codigo_origen")
        copias += filas.height - unicas.height
        unidas += dobles.height - dobles.select("IdEstablecimiento", "fecha", "IdCausa").n_unique()
        partes.append(totales(unicas.lazy()))
    suma = pl.concat(partes).group_by("año", "IdCausa").agg(pl.col(CONTEOS).sum()).sort("año", "IdCausa")
    return suma, copias, unidas


def main() -> None:
    pl.Config.set_engine_affinity("streaming")  # por partes, para no agotar la memoria
    for salida in (FDB, BDC, BDO, ESTABLECIMIENTOS, CODIGOS_ORIGEN):
        if not salida.exists():
            sys.exit(f"no existe {salida} — ejecuta make datos")

    fdb, bdc, bdo = (pl.scan_parquet(p) for p in (FDB, BDC, BDO))
    est = pl.read_parquet(ESTABLECIMIENTOS)

    print("\n:: estructura")
    nulos = fdb.null_count().collect().unpivot().filter(pl.col("value") > 0)
    check("fdb sin nulos", nulos.is_empty(), nulos)
    n_llaves = 0
    for año in fdb.select(pl.col("fecha").dt.year().unique()).collect().to_series():
        n_llaves += (
            fdb.filter(pl.col("fecha").dt.year() == año)
            .select(pl.struct("IdEstablecimiento", "fecha", "IdCausa").n_unique())
            .collect()
            .item()
        )
    n_fdb = fdb.select(pl.len()).collect().item()
    check("una fila por establecimiento, fecha y causa", n_llaves == n_fdb, n_fdb - n_llaves)
    fuera = fdb.filter((pl.col("Total") < 0) | ~pl.col("semana").is_between(1, 53))
    rango = fuera.select(pl.len()).collect().item()
    check("Total >= 0 y semana entre 1 y 53", rango == 0, rango)

    print("\n:: establecimientos")
    nombres = fdb.select("IdEstablecimiento", "NEstablecimiento").unique().collect()
    varios = nombres.filter(pl.col("IdEstablecimiento").is_duplicated()).sort("IdEstablecimiento")
    check("cada código tiene un solo nombre", varios.is_empty(), varios)
    origen = pl.read_parquet(CODIGOS_ORIGEN)
    distintos = set(origen["IdEstablecimiento"]) ^ set(nombres["IdEstablecimiento"])
    check("codigos_origen y fdb tienen los mismos establecimientos", not distintos, distintos)
    totales_csv, copias, unidas = leer_origen(origen)
    sobra = origen["filas"].sum() - copias - unidas - n_fdb
    check("filas de los CSV - copias - unidas = filas de fdb", sobra == 0, sobra)

    print("\n:: geografía")
    for cod, nom in [
        ("CodigoRegion", "NombreRegion"),
        ("CodigoComuna", "NombreComuna"),
        ("CodigoDependencia", "NombreDependencia"),
    ]:
        pares = est.select(cod, nom).unique()
        malos = pares.filter(pl.col(cod).is_duplicated() | pl.col(nom).is_duplicated()).sort(cod)
        check(f"{cod} <-> {nom} uno a uno", malos.is_empty(), malos)

    print("\n:: conteos")
    t = totales(fdb)
    check("fdb conserva los conteos de los CSV (por año, causa y edad)", t.equals(totales_csv))

    formulario = t.filter(pl.col("IdCausa") == 1).select("año", pl.col("Total").alias("formulario"))
    clinica = bdc.group_by(pl.col("fecha").dt.year().alias("año")).agg(pl.col("Total").sum().alias("bdc"))
    cuadre = (
        formulario.join(clinica.collect(), on="año")
        .sort("año")
        .with_columns((pl.col("bdc") - pl.col("formulario")).alias("diferencia"))
    )
    # El propio DEIS trae descuadres mínimos entre el total y sus causas.
    ok = cuadre.select((pl.col("diferencia").abs() / pl.col("formulario")).max()).item() < 0.001
    check("bdc suma el total de atenciones (tolerancia 0,1%)", ok)
    print(cuadre)

    edades = fdb.filter(pl.col("Total") != pl.sum_horizontal(CONTEOS[1:])).select(pl.len()).collect().item()
    print(f"  --  filas donde Total difiere de la suma de edades (viene del origen): {edades:,}")

    total = pl.col("IdCausa") == 25
    hosp = (
        bdo.filter(pl.col("seccion") == "hospitalizaciones")
        .group_by("IdEstablecimiento", "fecha")
        .agg(
            pl.col("Total").filter(total).sum().alias("total"),
            pl.col("Total").filter(~total).sum().alias("causas"),
        )
        .collect()
    )
    dif = hosp.filter(pl.col("total") != pl.col("causas"))
    exceso = abs(hosp["causas"].sum() - hosp["total"].sum())
    check(
        "las hospitalizaciones por causa suman la línea 25 (tolerancia 0,1%)",
        exceso < 0.001 * hosp["total"].sum(),
    )
    print(f"  --  días en que no coinciden: {dif.height:,} de {hosp.height:,}, {exceso:,} casos")

    print("\n:: CIE-11")
    tabla = causas.load().sort("IdCausa")
    etiquetas = tabla.columns[1:]
    en_fdb = (
        fdb.group_by("IdCausa")
        .agg(pl.col(etiquetas).min(), pl.col(etiquetas).max().name.suffix("_max"))
        .sort("IdCausa")
        .collect()
    )
    maximos = en_fdb.select("IdCausa", *[pl.col(f"{c}_max").alias(c) for c in etiquetas])
    iguales = en_fdb.select(tabla.columns).equals(tabla) and maximos.equals(tabla)
    check("cada causa tiene las etiquetas de deis-cie11/causas.csv", iguales, en_fdb)

    if errores:
        sys.exit(f"\n:: {errores} verificaciones fallaron\n")
    print("\n:: ok\n")


if __name__ == "__main__":
    main()
