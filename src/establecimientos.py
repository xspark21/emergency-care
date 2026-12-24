import polars as pl

from src.config import BASE_ESTABLECIMIENTOS, ESTABLECIMIENTOS_NUEVOS, EXCEPCIONES_ID, MAESTRO_COMUNAS


def _limpio(col: str) -> pl.Expr:
    return pl.col(col).str.replace_all(r"\s+", " ").str.strip_chars()


def _columnas(df: pl.DataFrame) -> pl.DataFrame:
    return df.select(
        pl.col("EstablecimientoCodigo").cast(pl.Int64).alias("IdEstablecimiento"),
        _limpio("EstablecimientoCodigoAntiguo").alias("IdAntiguo"),
        _limpio("EstablecimientoGlosa").alias("NEstablecimiento"),
        pl.col("ComunaCodigo").cast(pl.Int64).alias("CodigoComuna"),
        pl.col("SeremiSaludCodigo_ServicioDeSaludCodigo").cast(pl.Int64).alias("CodigoDependencia"),
        _limpio("SeremiSaludGlosa_ServicioDeSaludGlosa").alias("NombreDependencia"),
        _limpio("TipoEstablecimientoGlosa").alias("TipoEstablecimiento"),
        _limpio("EstadoFuncionamiento").alias("EstadoFuncionamiento"),
        pl.col("Latitud").cast(pl.Float64, strict=False),
        pl.col("Longitud").cast(pl.Float64, strict=False),
        "FechaCierre",
    )


def completar(base: pl.DataFrame, nuevos: pl.DataFrame) -> pl.DataFrame:
    """Agrega los códigos que no están en la base, sin cambiar los que ya tiene.

    El Servicio de Salud se nombra como en la base: en el otro catálogo es "Reloncaví" y no "Del Reloncaví".
    """
    de_servicio = pl.col("NombreDependencia").str.starts_with("Servicio de Salud")
    nombres = base.filter(de_servicio).select("CodigoDependencia", nombre="NombreDependencia").unique()
    faltan = (
        nuevos.join(base, on="IdEstablecimiento", how="anti")
        .join(nombres, on="CodigoDependencia", how="left", validate="m:1")
        .with_columns(
            pl.when(de_servicio)
            .then(pl.coalesce("nombre", "NombreDependencia"))
            .otherwise("NombreDependencia")
            .alias("NombreDependencia")
        )
    )
    return pl.concat([base, faltan.select(base.columns)])


def leer_nuevos() -> pl.DataFrame:
    return _columnas(
        pl.read_csv(ESTABLECIMIENTOS_NUEVOS, separator=";", infer_schema_length=0)
        .filter(pl.col("ComunaCodigo") != "None")  # dos centros privados sin comuna
        .with_columns(pl.col("FechaCierre").str.to_date("%d-%m-%Y"))
    )


def load() -> pl.DataFrame:
    """Catálogo: una fila por establecimiento (código vigente) con geografía oficial."""
    comunas = pl.read_csv(MAESTRO_COMUNAS).select(
        pl.col("Código Región").alias("CodigoRegion"),
        pl.col("Nombre Región").alias("NombreRegion"),
        pl.col("Código Comuna").alias("CodigoComuna"),
        pl.col("Nombre Comuna").alias("NombreComuna"),
    )
    est = completar(_columnas(pl.read_excel(BASE_ESTABLECIMIENTOS)), leer_nuevos())
    est = est.join(comunas, on="CodigoComuna", how="left", validate="m:1")
    if est["IdEstablecimiento"].is_duplicated().any():
        raise ValueError("el catálogo tiene códigos vigentes repetidos")
    if est["NombreComuna"].null_count():
        raise ValueError("hay comunas del catálogo que no están en el maestro")
    return est


def mapa_ids(est: pl.DataFrame) -> pl.DataFrame:
    """Código tal como aparece en los CSV -> código vigente. Una sola fila por código."""
    mapa = pl.concat(
        [
            est.select(pl.col("IdAntiguo").alias("_id"), "IdEstablecimiento").drop_nulls(),
            est.select(pl.col("IdEstablecimiento").cast(pl.String).alias("_id"), "IdEstablecimiento"),
            pl.DataFrame({"_id": list(EXCEPCIONES_ID), "IdEstablecimiento": list(EXCEPCIONES_ID.values())}),
        ]
    ).unique()
    repetidos = mapa.filter(pl.col("_id").is_duplicated())
    if repetidos.height:
        raise ValueError(f"códigos con más de un destino:\n{repetidos}")
    return mapa
