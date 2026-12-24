DATOS   := $(addprefix data/final/,fdb.parquet bdc.parquet bdo.parquet establecimientos.parquet codigos_origen.parquet)
RESUMEN := resultados/resumen.json resultados/resumen.md
CATALOGO := data/reference/Base\ de\ Establecimientos\ 2025.xlsx
NUEVOS   := data/reference/establecimientos.csv
COMUNAS  := data/reference/Maestro\ de\ comunas,\ provincias\ y\ regiones\ con\ su\ respectivo\ código.csv

.DEFAULT_GOAL := ayuda
.PHONY: ayuda instalar descargar actualizar publicar origen datos validar alertas resumen informe test lint formato todo limpiar

ayuda:
	@awk -v color="$$(test -t 1 && echo si)" -F':.*## ' ' \
		BEGIN { if (color) { orden = "\033[1;36m"; fin = "\033[0m" }; print "" } \
		/^[a-z]+:.*## / { printf "    %s%-12s%s %s\n", orden, $$1, fin, $$2 } \
		END { print "" }' $(MAKEFILE_LIST)

instalar:  ## dependencias y submódulo
	git submodule update --init
	uv sync

origen:  ## compara los años cerrados con sus huellas
	sha256sum -c resultados/origen.sha256

descargar:  ## baja el año en curso, el anterior y el catálogo
	uv run python -m scripts.descargar

actualizar: descargar  ## descarga, construye y valida
	$(MAKE) datos
	$(MAKE) validar

NOTA = Bases construidas con los datos del DEIS. El contenido, la forma de uso y la licencia están en el [README](https://github.com/xspark21/emergency-care\#readme).

publicar: validar  ## sube las bases a un release de GitHub
	dia=$$(uv run python -c "import polars as pl; print(pl.scan_parquet('data/final/bdc.parquet').select(pl.col('fecha').max()).collect().item())") && \
	gh release create datos-$$dia $(addprefix data/final/,bdc.parquet bdo.parquet establecimientos.parquet) --title "Datos al $$dia" --notes "$(NOTA)"

datos: $(DATOS)  ## construye las bases
resumen: $(RESUMEN)  ## cifras del informe
informe: docs/informe.pdf  ## compila el PDF

validar: $(DATOS)  ## compara las bases con los CSV
	uv run python -m scripts.validar

alertas: $(DATOS)  ## lista los casos por revisar
	uv run python -m scripts.alertas

test:  ## pruebas
	uv run pytest -q

lint:  ## revisa estilo
	uv run ruff check .
	uv run ruff format --check .

formato:  ## corrige estilo
	uv run ruff check --fix .
	uv run ruff format .

todo: lint test datos validar resumen informe  ## lint, pruebas, bases, validación, resumen e informe

limpiar:  ## borra lo generado
	rm -rf data/parquet
	rm -f $(DATOS) data/final/alertas_*.csv

$(DATOS) &: build.py $(wildcard src/*.py data/raw/*.csv) deis-cie11/causas.csv $(CATALOGO) $(NUEVOS) $(COMUNAS)
	uv run build.py

$(RESUMEN) &: scripts/resumen.py scripts/alertas.py $(DATOS)
	uv run python -m scripts.resumen

docs/informe.pdf: docs/informe.typ resultados/resumen.json
	typst compile --root . docs/informe.typ $@
