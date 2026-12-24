from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PARQUET_DIR = ROOT / "data" / "parquet"
FINAL_DIR = ROOT / "data" / "final"
REF_DIR = ROOT / "data" / "reference"
CAUSAS_CIE11 = ROOT / "deis-cie11" / "causas.csv"

BASE_ESTABLECIMIENTOS = REF_DIR / "Base de Establecimientos 2025.xlsx"
# El catálogo que el ministerio mantiene al día. Solo se usa para los establecimientos que faltan en la
# base de 2025, porque en él varios centros respiratorios figuran con tipo "Otro".
ESTABLECIMIENTOS_NUEVOS = REF_DIR / "establecimientos.csv"
MAESTRO_COMUNAS = REF_DIR / "Maestro de comunas, provincias y regiones con su respectivo código.csv"

FDB = FINAL_DIR / "fdb.parquet"  # base completa
BDC = FINAL_DIR / "bdc.parquet"  # base clínica
BDO = FINAL_DIR / "bdo.parquet"  # base operacional
ESTABLECIMIENTOS = FINAL_DIR / "establecimientos.parquet"
CODIGOS_ORIGEN = FINAL_DIR / "codigos_origen.parquet"

RESULTADOS = ROOT / "resultados"

CONTEOS = ["Total", "Menores_1", "De_1_a_4", "De_5_a_14", "De_15_a_64", "De_65_y_mas"]

# Columnas que se leen de los CSV. La geografía que traen desde 2023 se ignora:
# región, comuna y dependencia salen siempre del catálogo, igual para todos los años.
CSV_SCHEMA = {
    "IdEstablecimiento": pl.String,
    "NEstablecimiento": pl.String,
    "IdCausa": pl.Int64,
    "GlosaCausa": pl.String,
    **{c: pl.Int64 for c in CONTEOS},
    "fecha": pl.String,
    "semana": pl.Int64,
    "GLOSATIPOESTABLECIMIENTO": pl.String,
    "GLOSATIPOATENCION": pl.String,
    "GlosaTipoCampana": pl.String,
}

# Códigos antiguos ausentes del catálogo, revisados a mano.
EXCEPCIONES_ID = {
    "04-821": 200100,  # SAPU Dr. Bernardo Mellibovsky (Copiapó)
    "04-801": 200103,  # SAPU Rosario Corvalán (Caldera), hoy SAR
    "10-852": 200124,  # SAPU Dr. Gustavo Molina (Pudahuel), 10-906 desde 2020
}

# Sección del formulario SADU por IdCausa. Una misma glosa puede existir en dos
# secciones (COVID: 30/31 son atenciones, 32/33 hospitalizaciones), así que la
# sección se deduce del IdCausa y nunca del texto.
SECCIONES = {
    "atenciones": [
        1,
        2,
        3,
        4,
        5,
        6,
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        20,
        21,
        29,
        30,
        31,
        35,
        36,
        37,
        38,
        39,
        40,
        41,
        43,
    ],
    "hospitalizaciones": [7, 8, 22, 23, 25, 32, 33, 42],
    "espera": [27, 28],
    "otros": [24, 34],  # cirugías de urgencia, total demanda
}
