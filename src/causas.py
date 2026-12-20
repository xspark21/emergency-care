import polars as pl

from src.config import CAUSAS_CIE11, SECCIONES


def load() -> pl.DataFrame:
    """Sección del formulario y etiquetas CIE-11 de deis-cie11: una fila por IdCausa."""
    seccion = {i: nombre for nombre, ids in SECCIONES.items() for i in ids}
    causas = pl.read_csv(CAUSAS_CIE11).select(
        "IdCausa",
        pl.col("IdCausa").replace_strict(seccion, default=None, return_dtype=pl.String).alias("seccion"),
        pl.col("glosa").alias("glosa_original"),
        pl.col("codigo_cie11").alias("CausaCIE11"),
        pl.col("descripcion_cie11").alias("DescripcionCIE11"),
        pl.col("capitulo").alias("nombre_capitulo"),
        pl.col("precision").alias("precision_semantica"),
        "es_total",
        "es_residual",
    )
    if sin_seccion := causas.filter(pl.col("seccion").is_null())["IdCausa"].to_list():
        raise ValueError(f"causas sin sección en src/config.py: {sin_seccion}")
    return causas
