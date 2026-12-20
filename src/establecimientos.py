import polars as pl

from src.config import BASE_ESTABLECIMIENTOS, EXCEPCIONES_ID, MAESTRO_COMUNAS


def _limpio(col: str) -> pl.Expr:
    return pl.col(col).str.replace_all(r"\s+", " ").str.strip_chars()


def load() -> pl.DataFrame:
    """Catálogo: una fila por establecimiento (código vigente) con geografía oficial."""
    comunas = pl.read_csv(MAESTRO_COMUNAS).select(
        pl.col("Código Región").alias("CodigoRegion"),
        pl.col("Nombre Región").alias("NombreRegion"),
        pl.col("Código Comuna").alias("CodigoComuna"),
        pl.col("Nombre Comuna").alias("NombreComuna"),
    )
    est = (
        pl.read_excel(BASE_ESTABLECIMIENTOS)
        .select(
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
        .join(comunas, on="CodigoComuna", how="left", validate="m:1")
    )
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
