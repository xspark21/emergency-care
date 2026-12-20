"""Cifras que citan el README y el informe: resultados/resumen.json y resumen.md."""

import json

import polars as pl

from scripts.alertas import codigos_2019, dias_identicos, valores_extremos
from src import establecimientos
from src.config import (
    BDC,
    BDO,
    CONTEOS,
    ESTABLECIMIENTOS,
    EXCEPCIONES_ID,
    FDB,
    MAESTRO_COMUNAS,
    PARQUET_DIR,
    RESULTADOS,
    ROOT,
)
from src.io import scan_year

SALIDA = RESULTADOS
AÑO = pl.col("fecha").dt.year().alias("año")


def por_año(fdb: pl.LazyFrame, bdc: pl.LazyFrame) -> pl.DataFrame:
    dias = fdb.filter(pl.col("IdCausa") == 1).select("IdEstablecimiento", "fecha", "Total")
    rango = (pl.col("fecha").max() - pl.col("fecha").min()).dt.total_days() + 1
    cobertura = (
        dias.group_by("IdEstablecimiento", AÑO)
        .agg(
            pl.len().cast(pl.Int64).alias("dias"),
            (rango - pl.len()).alias("dias_faltantes"),
            (pl.col("Total") == 0).sum().cast(pl.Int64).alias("dias_en_cero"),
            pl.col("Total").sum().alias("total_formulario"),
        )
        .group_by("año")
        .agg(pl.len().alias("establecimientos"), pl.exclude("año", "IdEstablecimiento").sum())
    )
    hosp = fdb.filter(pl.col("IdCausa") == 25)
    hosp = hosp.group_by(AÑO).agg(pl.col("Total").sum().alias("hospitalizaciones"))
    registros = fdb.group_by(AÑO).agg(pl.len().alias("registros"))
    atenciones = bdc.group_by(AÑO).agg(pl.col("Total").sum().alias("atenciones"))
    out = registros
    for tabla in (cobertura, atenciones, hosp):
        out = out.join(tabla, on="año")
    return out.sort("año").collect()


def por_mes(fdb: pl.LazyFrame) -> list[dict]:
    dias = fdb.filter(pl.col("IdCausa") == 1).select("IdEstablecimiento", "fecha", "Total").collect()
    esperados = (
        dias.group_by("IdEstablecimiento", AÑO)
        .agg(pl.date_range(pl.col("fecha").min(), pl.col("fecha").max()).alias("fecha"))
        .explode("fecha")
        .join(dias, on=["IdEstablecimiento", "fecha"], how="left")
    )
    return (
        esperados.group_by(pl.col("fecha").dt.strftime("%Y-%m").alias("mes"))
        .agg(
            pl.col("Total").sum().alias("atenciones"),
            pl.col("IdEstablecimiento").filter(pl.col("Total").is_not_null()).n_unique().alias("codigos"),
            (100 * (pl.col("Total") == 0).fill_null(False).mean()).round(2).alias("pct_en_cero"),
            (100 * pl.col("Total").is_null().mean()).round(2).alias("pct_sin_registro"),
        )
        .sort("mes")
        .to_dicts()
    )


def por_tipo(fdb: pl.LazyFrame) -> list[dict]:
    return (
        fdb.filter(pl.col("IdCausa") == 1)
        .group_by(AÑO, pl.col("GLOSATIPOESTABLECIMIENTO").str.to_uppercase().alias("tipo"))
        .agg(
            pl.col("IdEstablecimiento").n_unique().alias("codigos"),
            pl.len().alias("dias"),
            (pl.col("Total") == 0).sum().alias("dias_en_cero"),
        )
        .sort("año", "tipo")
        .collect()
        .to_dicts()
    )


def construccion() -> dict:
    """Qué traían los CSV y por qué vía se ubicó cada fila."""
    catalogo = establecimientos.load()
    antiguos = catalogo["IdAntiguo"].drop_nulls().to_list()
    codigo = pl.col("IdEstablecimiento")
    geo = ["CodigoComuna", "CodigoDependencia"]
    años, codigos = [], []
    for archivo in sorted(PARQUET_DIR.glob("AtencionesUrgencia*.parquet")):
        lf = pl.scan_parquet(archivo).with_columns(codigo.str.strip_chars())
        columnas = lf.collect_schema().names()
        presentes = [c for c in geo if c in columnas]
        por_codigo = lf.group_by("IdEstablecimiento", *presentes).agg(pl.len().alias("filas")).collect()
        por_codigo = por_codigo.with_columns(
            pl.lit(None, pl.String).alias(c) for c in geo if c not in presentes
        )
        unicas = lf.select("IdEstablecimiento", "fecha", "IdCausa", *CONTEOS).unique().select(pl.len())
        filas = por_codigo["filas"].sum()
        años.append(
            {
                "año": int(archivo.stem[-4:]),
                "columnas": len(columnas),
                "filas": filas,
                "sin_comuna": por_codigo.filter(pl.col("CodigoComuna").is_null())["filas"].sum(),
                "copias": filas - unicas.collect().item(),
            }
        )
        codigos.append(por_codigo.select("IdEstablecimiento", *geo, "filas"))

    df = pl.concat(codigos).with_columns(
        pl.when(codigo.is_in(list(EXCEPCIONES_ID)))
        .then(pl.lit("manual"))
        .when(codigo.is_in(antiguos))
        .then(pl.lit("antiguo"))
        .otherwise(pl.lit("vigente"))
        .alias("via")
    )
    sin_comuna = pl.col("CodigoComuna").is_null()
    vias = df.group_by("via").agg(
        codigo.n_unique().alias("codigos"),
        pl.col("filas").sum(),
        pl.col("filas").filter(sin_comuna).sum().alias("filas_sin_comuna"),
    )
    nunca = df.filter(sin_comuna.all().over("IdEstablecimiento"))
    con_comuna = df.filter(~sin_comuna).join(
        establecimientos.mapa_ids(catalogo).rename({"IdEstablecimiento": "vigente"}),
        left_on="IdEstablecimiento",
        right_on="_id",
    )
    contrastados = con_comuna["vigente"].unique()
    sin_contraste = (
        pl.scan_parquet(FDB)
        .filter((pl.col("IdCausa") == 1) & ~pl.col("IdEstablecimiento").is_in(contrastados.to_list()))
        .select(pl.col("Total").sum())
        .collect()
        .item()
    )
    discrepan = con_comuna.join(
        catalogo, left_on="vigente", right_on="IdEstablecimiento", suffix="_cat"
    ).filter(
        (pl.col("CodigoComuna").cast(pl.Int64) != pl.col("CodigoComuna_cat"))
        | (pl.col("CodigoDependencia").cast(pl.Int64) != pl.col("CodigoDependencia_cat"))
    )
    return {
        "por_año": años,
        "contraste": {"codigos": contrastados.len(), "atenciones_sin_contraste": sin_contraste},
        "vias": {f.pop("via"): f for f in vias.to_dicts()},
        "nunca_con_comuna": {"codigos": nunca["IdEstablecimiento"].n_unique(), "filas": nunca["filas"].sum()},
        "discrepan_con_catalogo": sorted(discrepan["IdEstablecimiento"].unique().to_list()),
    }


def por_region(bdc: pl.LazyFrame, est: pl.DataFrame) -> tuple[pl.DataFrame, list[dict]]:
    comunas = pl.read_csv(MAESTRO_COMUNAS).select(
        pl.col("Código Región").alias("CodigoRegion"),
        pl.col("Nombre Región").alias("region"),
        pl.col("Código Comuna").alias("CodigoComuna"),
        pl.col("Nombre Comuna").alias("comuna"),
    )
    con_datos = pl.col("CodigoComuna").is_in(est["CodigoComuna"].unique().to_list())
    regiones = (
        comunas.group_by("CodigoRegion", "region")
        .agg(pl.len().alias("comunas"), con_datos.sum().alias("comunas_con_datos"))
        .join(est.group_by("CodigoRegion").agg(pl.len().alias("establecimientos")), on="CodigoRegion")
        .join(
            bdc.group_by("CodigoRegion").agg(pl.col("Total").sum().alias("atenciones")).collect(),
            on="CodigoRegion",
        )
        .sort("CodigoRegion")
    )
    sin_datos = comunas.filter(~con_datos).group_by("CodigoRegion", "region").agg(pl.col("comuna").sort())
    return regiones, sin_datos.sort("CodigoRegion").to_dicts()


def glosas_deis() -> pl.DataFrame:
    """Texto de cada causa tal como lo publica el DEIS, con sus rangos CIE-10."""
    ultimo = max(PARQUET_DIR.glob("AtencionesUrgencia*.parquet"))
    return (
        scan_year(ultimo)
        .select("IdCausa", pl.col("GlosaCausa").str.strip_chars(" \u00a0-").alias("glosa_deis"))
        .unique("IdCausa")
        .collect()
    )


def cambios_2019(fdb: pl.LazyFrame, pares: pl.DataFrame) -> dict:
    """Pares de códigos por tipo de cambio, con el de mayor volumen como ejemplo (enero y febrero)."""

    def promedio(año: int, codigo: str, alias: str) -> pl.DataFrame:
        return (
            fdb.filter(
                (pl.col("IdCausa") == 1)
                & (pl.col("fecha").dt.year() == año)
                & (pl.col("fecha").dt.month() <= 2)
            )
            .group_by(pl.col("IdEstablecimiento").alias(codigo))
            .agg(pl.col("Total").mean().alias(alias))
            .collect()
        )

    def tipo(nombre: str) -> pl.Expr:
        inicio = pl.col(nombre).str.replace("^Centro de Salud Familiar", "CESFAM")
        return inicio.str.extract(r"^(CESFAM|SAPU|SAR|SUR|Posta)")

    casos = (
        pares.join(promedio(2019, "codigo_anterior", "diario_2019"), on="codigo_anterior", how="left")
        .join(promedio(2020, "codigo_posterior", "diario_2020"), on="codigo_posterior", how="left")
        .with_columns(tipo("nombre_anterior").alias("antes"), tipo("nombre_posterior").alias("despues"))
        .sort("diario_2019", descending=True, nulls_last=True)
    )
    similares = casos.filter(
        (pl.col("diario_2020") - pl.col("diario_2019")).abs() <= 0.25 * pl.col("diario_2019")
    )
    cambios = (
        casos.group_by("antes", "despues", maintain_order=True)
        .agg(
            pl.len().alias("pares"),
            pl.col("nombre_posterior", "comuna").first(),
            pl.col("diario_2019", "diario_2020").first().round(0).cast(pl.Int64),
        )
        .sort("pares", "antes", "despues", descending=[True, False, False])
        .to_dicts()
    )
    return {"cambios": cambios, "volumen_similar": similares.height}


def alertas(fdb: pl.LazyFrame, bdc: pl.LazyFrame, est: pl.DataFrame) -> dict:
    iguales = dias_identicos(bdc)
    extremos = valores_extremos(fdb)
    mayor = extremos.sort("atenciones").tail(1).join(est, on="IdEstablecimiento")
    pares = codigos_2019(fdb, est)
    anteriores = pares["codigo_anterior"].unique().to_list()
    tipo_2019 = (
        fdb.filter(pl.col("IdEstablecimiento").is_in(anteriores) & (pl.col("IdCausa") == 1))
        .filter(pl.col("fecha").dt.year() == 2019)
        .select("IdEstablecimiento", "GLOSATIPOESTABLECIMIENTO")
        .unique()
        .collect()
    )
    de_cesfam = est.filter(
        pl.col("IdEstablecimiento").is_in(anteriores) & pl.col("TipoEstablecimiento").str.contains("CESFAM")
    )
    return {
        "dias_identicos": {"dias": iguales.height, "atenciones": iguales["atenciones"].sum()},
        "valores_extremos": {
            "dias": extremos.height,
            "mayor": mayor.select(
                pl.col("NEstablecimiento").alias("nombre"),
                pl.col("fecha").cast(pl.String),
                "atenciones",
                pl.col("mediana").cast(pl.Int64),
            ).to_dicts()[0],
        },
        "codigos_2019": {
            "codigos": len(anteriores),
            "informados_como_sapu": tipo_2019.filter(pl.col("GLOSATIPOESTABLECIMIENTO") == "Sapu").height,
            "codigo_de_cesfam": de_cesfam.height,
            **cambios_2019(fdb, pares),
            "pares_hacia_sur": pares.filter(pl.col("nombre_posterior").str.starts_with("SUR")).height,
        },
    }


def diferencias(fdb: pl.LazyFrame, bdc: pl.LazyFrame) -> dict:
    """Días en que el detalle por causa no suma el total del formulario."""
    dia = ["IdEstablecimiento", "fecha"]
    covid = pl.col("Total").filter(pl.col("IdCausa").is_in([30, 31])).sum().alias("covid")
    total = fdb.filter(pl.col("IdCausa") == 1).select(*dia, pl.col("Total").alias("total"))
    atenciones = (
        bdc.group_by(dia)
        .agg(pl.col("Total").sum().alias("causas"), covid)
        .join(total, on=dia)
        .filter(pl.col("causas") != pl.col("total"))
        .collect()
    )
    linea_25 = pl.col("IdCausa") == 25
    hospitalizaciones = (
        fdb.filter(pl.col("seccion") == "hospitalizaciones")
        .group_by(dia)
        .agg(
            pl.col("Total").filter(linea_25).sum().alias("total"),
            pl.col("Total").filter(~linea_25).sum().alias("causas"),
        )
        .filter(pl.col("causas") != pl.col("total"))
        .collect()
    )
    return {
        "atenciones": {
            "dias": atenciones.height,
            "iguales_a_covid": atenciones.filter(
                pl.col("causas") - pl.col("total") == pl.col("covid")
            ).height,
            "desde": str(atenciones["fecha"].min()),
            "hasta": str(atenciones["fecha"].max()),
        },
        "hospitalizaciones": {
            "dias": hospitalizaciones.height,
            "casos": (hospitalizaciones["causas"] - hospitalizaciones["total"]).abs().sum(),
            "años": sorted(hospitalizaciones["fecha"].dt.year().unique()),
        },
    }


def main() -> None:
    pl.Config.set_engine_affinity("streaming")  # por partes, para no agotar la memoria
    fdb, bdc = pl.scan_parquet(FDB), pl.scan_parquet(BDC)
    est = pl.read_parquet(ESTABLECIMIENTOS)
    años = por_año(fdb, bdc)
    glosas = fdb.group_by("IdCausa").agg(pl.col("glosa_original").first().alias("glosa"))
    causas = (
        bdc.group_by("IdCausa", "CausaCIE11", "DescripcionCIE11", "precision_semantica")
        .agg(pl.col("Total").sum().alias("atenciones"), pl.col("fecha").min().cast(pl.String).alias("desde"))
        .join(glosas, on="IdCausa")
        .sort("atenciones", descending=True)
        .collect()
    )
    formulario = (
        fdb.group_by("IdCausa")
        .agg(
            pl.col("glosa_original").first().alias("glosa"),
            pl.col("seccion", "CausaCIE11", "DescripcionCIE11", "precision_semantica", "es_total").first(),
            pl.col("fecha").min().dt.year().alias("desde"),
            pl.col("Total").sum().alias("total"),
        )
        .collect()
        .join(glosas_deis(), on="IdCausa", how="left")
        .sort("IdCausa")
    )
    regiones, comunas_sin_datos = por_region(bdc, est)
    resumen = {
        "registros": int(años["registros"].sum()),
        "atenciones": int(años["atenciones"].sum()),
        "total_formulario": int(años["total_formulario"].sum()),
        "hospitalizaciones": int(años["hospitalizaciones"].sum()),
        "establecimientos": est.height,
        "sin_coordenadas": est["Latitud"].null_count(),
        "dias": int(años["dias"].sum()),
        "dias_faltantes": int(años["dias_faltantes"].sum()),
        "dias_en_cero": int(años["dias_en_cero"].sum()),
        "por_año": años.to_dicts(),
        "causas": causas.to_dicts(),
        "formulario": formulario.to_dicts(),
        "por_region": regiones.to_dicts(),
        "comunas_sin_datos": comunas_sin_datos,
        "diferencias": diferencias(fdb, bdc),
        "alertas": alertas(fdb, bdc, est),
        "por_mes": por_mes(fdb),
        "por_tipo": por_tipo(fdb),
        "filas_bdc": bdc.select(pl.len()).collect().item(),
        "filas_bdo": pl.scan_parquet(BDO).select(pl.len()).collect().item(),
        "construccion": construccion(),
    }
    SALIDA.mkdir(exist_ok=True)
    (SALIDA / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1) + "\n")

    def tabla(df: pl.DataFrame) -> str:
        filas = [df.columns, ["---"] * df.width, *df.iter_rows()]
        return "\n".join("| " + " | ".join(str(v) for v in f) + " |" for f in filas)

    visibles = causas.select("IdCausa", "glosa", "CausaCIE11", "precision_semantica", "atenciones", "desde")
    (SALIDA / "resumen.md").write_text(
        "# Resumen de la base\n\nGenerado por `make resumen`. No editar a mano.\n\n"
        f"## Por año\n\n{tabla(años)}\n\n"
        f"## Por región\n\n{tabla(regiones)}\n\n"
        f"## Atenciones por causa (bdc)\n\n{tabla(visibles)}\n"
    )
    print(f"  -> {SALIDA.relative_to(ROOT)}/resumen.json y resumen.md")


if __name__ == "__main__":
    main()
