DATOS   := $(addprefix data/final/,fdb.parquet bdc.parquet bdo.parquet establecimientos.parquet codigos_origen.parquet)
RESUMEN := resultados/resumen.json resultados/resumen.md
CATALOGO := data/reference/Base\ de\ Establecimientos\ 2025.xlsx
COMUNAS  := data/reference/Maestro\ de\ comunas,\ provincias\ y\ regiones\ con\ su\ respectivo\ código.csv

.DEFAULT_GOAL := ayuda
.PHONY: ayuda instalar origen datos validar alertas resumen informe test lint formato todo limpiar

ayuda:
	@grep -hE '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

instalar:  ## dependencias y submódulo
	git submodule update --init
	uv sync

origen:  ## compara los archivos con sus huellas
	sha256sum -c resultados/origen.sha256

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

$(DATOS) &: build.py $(wildcard src/*.py data/raw/*.csv) deis-cie11/causas.csv $(CATALOGO) $(COMUNAS)
	uv run build.py

$(RESUMEN) &: scripts/resumen.py scripts/alertas.py $(DATOS)
	uv run python -m scripts.resumen

docs/informe.pdf: docs/informe.typ resultados/resumen.json
	typst compile --root . docs/informe.typ $@
