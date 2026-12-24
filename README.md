# Emergency Care

El DEIS publica cada año las atenciones de urgencia del sistema público chileno, pero los archivos desde 2019 no se pueden leer como una sola serie, ya que hasta 2022 no traen la comuna, algunos establecimientos cambian de código y las causas están mezcladas con subtotales y hospitalizaciones. Esta base los reúne en una fila por establecimiento, día y causa, con región y comuna en todos los años y un código de la CIE-11 para cada causa.

| Fecha | Establecimiento | Comuna | `IdCausa` | Causa | CIE-11 | Atenciones |
|---|---|---|---|---|---|---|
| 2023-06-05 | Complejo Hospitalario Dr. Sótero del Río | Puente Alto | 10 | IRA alta | `CA07.0` | 45 |
| 2023-06-05 | Complejo Hospitalario Dr. Sótero del Río | Puente Alto | 5 | Neumonía | `CA40` | 5 |
| 2023-06-05 | Complejo Hospitalario Dr. Sótero del Río | Puente Alto | 14 | Accidente vascular encefálico | `8B20` | 2 |

Son más de 139 millones de atenciones entre 2019 y 2026, y sus conteos coinciden con los que publicó el DEIS por año, causa y grupo de edad, descontadas las filas repetidas. El método y las limitaciones están en el [informe](docs/informe.pdf), y las cifras en el [resumen](resultados/resumen.md), ambos con los datos de 2019 a 2025 de la versión 0.2.0, aunque cabe aclarar que los códigos de la CIE-11 son una asignación propia, documentada en [deis-cie11](https://github.com/xspark21/deis-cie11), y están pendientes de revisión clínica.

## Uso

Las bases ya construidas se pueden bajar de la [última publicación de datos](https://github.com/xspark21/emergency-care/releases/latest): son `bdc.parquet`, `bdo.parquet` y `establecimientos.parquet`, unos 100 MB en total. Al construirlas se obtienen los cinco archivos en `data/final/`:

| Archivo | Contenido |
|---|---|
| `bdc.parquet` | Base clínica: atenciones por causa, sin subtotales |
| `bdo.parquet` | Base operacional: totales, hospitalizaciones y cirugías |
| `fdb.parquet` | Base completa, de la que salen las dos anteriores |
| `establecimientos.parquet` | Catálogo de establecimientos con coordenadas |
| `codigos_origen.parquet` | Código y nombre en los archivos del DEIS, junto al código asignado |

Por ejemplo, para las atenciones por influenza de una comuna en cada año:

```python
import polars as pl

influenza = (
    pl.scan_parquet("bdc.parquet")
    .filter(pl.col("IdCausa") == 4, pl.col("NombreComuna") == "Puente Alto")
    .group_by(pl.col("fecha").dt.year().alias("año"))
    .agg(pl.col("Total").sum())
    .sort("año")
    .collect()
)
```

La base clínica se puede sumar directamente, mientras que en la operacional hay que elegir antes la línea del formulario, `IdCausa`; si no, las mismas atenciones se cuentan más de una vez. Tampoco se debe sumar una con otra, porque "Total demás causas", la línea 21, está en ambas. Al comparar años hay que considerar además que los establecimientos con registros aumentan de 475 en 2019 a 691 en 2026, y que entre febrero y agosto de 2026 las atenciones por causas externas (líneas 19 y 20) bajan de golpe en unas regiones y no en otras, mientras aumenta la línea 21, "Total demás causas". Así viene en los archivos del DEIS, y lo más probable es que se trate de un cambio en el registro.

## Funcionamiento

```mermaid
flowchart LR
    csv[("Archivos anuales<br/>del DEIS")]:::fuente
    catalogo[("Catálogo de<br/>establecimientos<br/>y comunas")]:::fuente
    cie[("Causas en CIE-11<br/>deis-cie11")]:::fuente

    csv --> copias["Lectura por año,<br/>sin filas repetidas"]:::paso
    copias --> conocido{{"¿Están todos los<br/>establecimientos<br/>y causas?"}}:::pregunta
    catalogo --> conocido
    cie --> conocido
    conocido -->|no| falta["Se interrumpe e indica<br/>cuál falta"]:::paso
    conocido -->|sí| union["Código vigente,<br/>ubicación<br/>y CIE-11"]:::paso
    union --> fdb(["fdb<br/>base completa"]):::fuente
    fdb -->|causas| bdc(["bdc<br/>base clínica"]):::fuente
    fdb -->|"totales y<br/>hospitalizaciones"| bdo(["bdo<br/>base operacional"]):::fuente

    classDef fuente fill:#0b2a4a,stroke:#8b8377,color:#ffffff
    classDef paso fill:#1c2530,stroke:#8b8377,color:#ffffff
    classDef pregunta fill:#1c2530,stroke:#e6e0d5,color:#ffffff
```

La región y la comuna salen del catálogo en todos los años, también desde 2023, cuando los archivos ya las traen, para que una diferencia entre años no se deba a un cambio de fuente. Se usan dos catálogos: la Base de Establecimientos 2025, que es la principal, y el que el ministerio mantiene al día en datos.gob.cl, del que se toman solo los establecimientos que faltan en la primera, como los que abrieron en 2026.

## Construcción

Para usar los datos basta con la descarga anterior. Construirlos permite comprobar el proceso completo, y requiere [uv](https://github.com/astral-sh/uv), make, [typst](https://typst.app) y unos 16 GB de memoria disponible.

```bash
git clone https://github.com/xspark21/emergency-care.git
cd emergency-care
make instalar
```

Los años cerrados, la base de establecimientos y el maestro de comunas se descargan a mano una vez, y se guardan en estas carpetas:

| Carpeta | Archivos | Fuente |
|---|---|---|
| `data/raw/` | `AtencionesUrgencia2019.csv` … `AtencionesUrgencia2024.csv` | [DEIS, datos abiertos](https://deis.minsal.cl/#datosabiertos) |
| `data/reference/` | `Base de Establecimientos 2025.xlsx` | [DEIS, sistemas](https://deis.minsal.cl/sistemas/) |
| `data/reference/` | `Maestro de comunas, provincias y regiones con su respectivo código.csv` | [Observatorio Logístico](https://www.observatoriologistico.cl/datos/maestro-de-comunas-provincias-y-regiones-con-su-respectivo-codigo) |

Con los archivos en su lugar, se comprueba que sean los mismos que se usaron aquí y se construye la base:

```bash
make origen
make actualizar
```

Con `make actualizar` se bajan además el año en curso, el anterior y el catálogo de datos.gob.cl, que el DEIS y el ministerio siguen cambiando, y se validan las cifras. El mismo comando sirve después para poner la base al día, y la fecha de cada descarga queda en `data/raw/descargas.json`.

## Estructura

```bash
emergency-care/
├── deis-cie11/
├── docs/
│   ├── informe.pdf
│   └── informe.typ
├── resultados/
│   ├── origen.sha256
│   ├── resumen.json
│   └── resumen.md
├── scripts/
│   ├── alertas.py
│   ├── descargar.py
│   ├── resumen.py
│   └── validar.py
├── src/
│   ├── bases.py
│   ├── causas.py
│   ├── config.py
│   ├── establecimientos.py
│   └── io.py
├── tests/
├── build.py
├── LICENSE
├── Makefile
└── pyproject.toml
```

## Fuentes

- Departamento de Estadísticas e Información de Salud (DEIS). *Atenciones de urgencia: datos abiertos*, desde 2019, y *Base de Establecimientos 2025*. Ministerio de Salud de Chile.
- Ministerio de Salud de Chile. *Establecimientos de salud*. <https://datos.gob.cl/dataset/3bf4cf7c-f638-4735-9a01-f65faae4beca>
- Observatorio Logístico. *Maestro de comunas, provincias y regiones con su respectivo código*.
- International Classification of Diseases, Eleventh Revision (ICD-11), World Health Organization (WHO) 2019, <https://icd.who.int/browse11>. Licensed under the Creative Commons Attribution-NoDerivatives 3.0 IGO licence (CC BY-ND 3.0 IGO).

## Licencia

El código está bajo licencia [MIT](LICENSE), que no cubre los datos del DEIS ni los códigos y títulos de la CIE-11, que son de la OMS. Los datos figuran en [datos.gob.cl](https://datos.gob.cl/dataset/atenciones-de-urgencia) con licencia [CC BY-NC 2.0](https://creativecommons.org/licenses/by-nc/2.0/), de modo que la base se puede usar citando la fuente y sin fines comerciales. Esta base no es una fuente oficial del Ministerio de Salud.
