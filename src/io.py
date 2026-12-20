import csv
from pathlib import Path

import polars as pl

from src.config import CSV_SCHEMA, PARQUET_DIR, RAW_DIR


def convertir(origen: Path, destino: Path) -> None:
    # Los CSV del DEIS vienen en latin-1 y con líneas mal formadas que polars no lee
    # y el módulo csv sí, por lo que se pasa antes por una copia en UTF-8.
    utf8, tmp = destino.with_suffix(".utf8"), destino.with_suffix(".tmp")
    try:
        with (
            open(origen, encoding="iso-8859-1") as entrada,
            open(utf8, "w", encoding="utf-8", newline="") as salida,
        ):
            csv.writer(salida, delimiter=";").writerows(csv.reader(entrada, delimiter=";"))
        pl.scan_csv(utf8, separator=";", schema_overrides=CSV_SCHEMA, infer_schema_length=0).sink_parquet(tmp)
        tmp.replace(destino)
    finally:
        utf8.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)


def a_parquet() -> None:
    PARQUET_DIR.mkdir(parents=True, exist_ok=True)
    archivos = sorted(RAW_DIR.glob("*.csv"))
    if not archivos:
        raise FileNotFoundError(f"no hay CSV en {RAW_DIR}")

    for origen in archivos:
        destino = PARQUET_DIR / f"{origen.stem}.parquet"
        if destino.exists() and destino.stat().st_mtime >= origen.stat().st_mtime:
            print(f"  [skip] {origen.name}")
            continue
        print(f"  {origen.name}")
        convertir(origen, destino)


def scan_year(path: Path) -> pl.LazyFrame:
    return pl.scan_parquet(path).select(list(CSV_SCHEMA))
