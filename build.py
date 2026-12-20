import shutil

import polars as pl

from src import causas, establecimientos
from src.bases import base_clinica, base_operacional, codigos_origen, procesar_year
from src.config import BDC, BDO, CODIGOS_ORIGEN, ESTABLECIMIENTOS, FDB, FINAL_DIR, PARQUET_DIR
from src.io import a_parquet


def main() -> None:
    print("\n:: conversión a parquet")
    a_parquet()

    print("\n:: referencias")
    est = establecimientos.load()
    mapa = establecimientos.mapa_ids(est)
    etiquetas = causas.load()

    print("\n:: lectura por año")
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    tmp = FINAL_DIR / "_tmp"
    tmp.mkdir(exist_ok=True)
    try:
        partes, origen = [], []
        for archivo in sorted(PARQUET_DIR.glob("AtencionesUrgencia*.parquet")):
            parte = tmp / archivo.name
            # Un año a la vez para no cargar los ~55M de registros en memoria.
            procesar_year(archivo, est, mapa, etiquetas).write_parquet(parte)
            partes.append(parte)
            origen.append(codigos_origen(archivo, mapa))
        pl.scan_parquet(partes).sink_parquet(FDB)
        pl.concat(origen).write_parquet(CODIGOS_ORIGEN)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n:: salidas")
    lf = pl.scan_parquet(FDB)
    base_clinica(lf).sink_parquet(BDC)
    base_operacional(lf).sink_parquet(BDO)
    usados = lf.select("IdEstablecimiento").unique().collect()
    est.join(usados, on="IdEstablecimiento", how="semi").sort("IdEstablecimiento").write_parquet(
        ESTABLECIMIENTOS
    )
    for salida in (FDB, BDC, BDO, ESTABLECIMIENTOS, CODIGOS_ORIGEN):
        filas = pl.scan_parquet(salida).select(pl.len()).collect().item()
        print(f"  {salida.name:<26} {filas:>12,} filas  {salida.stat().st_size / 1e6:>7.1f} MB")


if __name__ == "__main__":
    main()
