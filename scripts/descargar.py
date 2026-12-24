"""Baja los archivos que el DEIS sigue cambiando: el año en curso, el anterior y el catálogo."""

import json
import re
import shutil
import sys
import time
import zipfile
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from src.config import ESTABLECIMIENTOS_NUEVOS, RAW_DIR

ATENCIONES = "https://repositoriodeis.minsal.cl/SistemaAtencionesUrgencia/AtencionesUrgencia{}.zip"
# La página y no la API, porque datos.gob.cl pide en su robots.txt que los programas no usen /api/ y que
# esperen 10 segundos entre visitas.
CATALOGO = "https://datos.gob.cl/dataset/3bf4cf7c-f638-4735-9a01-f65faae4beca"
ESPERA = 10
IDENTIDAD = "descarga-datos-abiertos/1.0"
REGISTRO = RAW_DIR / "descargas.json"  # versión y fecha de lo que se bajó
MIN_TAMAÑO = 0.9  # un archivo bastante más chico que el anterior probablemente viene incompleto
INTENTOS = 3


def abrir(url: str, metodo: str = "GET"):
    return urlopen(Request(url, method=metodo, headers={"User-Agent": IDENTIDAD}), timeout=60)


def bajar(url: str, destino: Path) -> None:
    for intento in range(1, INTENTOS + 1):
        try:
            with abrir(url) as r, open(destino, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
                esperado = int(r.headers.get("Content-Length") or 0)
            if esperado and destino.stat().st_size != esperado:
                raise URLError(f"llegaron {destino.stat().st_size:,} de {esperado:,} bytes")
            return
        except (URLError, TimeoutError, ConnectionError) as error:
            if intento == INTENTOS:
                raise
            print(f"  {error}, se intenta de nuevo")


def reemplazar(nuevo: Path, destino: Path) -> None:
    if destino.exists() and nuevo.stat().st_size < MIN_TAMAÑO * destino.stat().st_size:
        raise ValueError(f"{destino.name}: el archivo nuevo es mucho más chico que el anterior")
    nuevo.replace(destino)


def atenciones(año: int, registro: dict) -> None:
    destino = RAW_DIR / f"AtencionesUrgencia{año}.csv"
    url = ATENCIONES.format(año)
    try:
        with abrir(url, "HEAD") as r:
            version = r.headers.get("ETag") or r.headers.get("Last-Modified")
    except HTTPError as error:
        if error.code == 404 and año == date.today().year:
            print(f"  {año}: todavía no se publica")
            return
        raise
    if destino.exists() and version and registro.get(destino.name, {}).get("version") == version:
        print(f"  {año}: sin cambios")
        return
    comprimido, tmp = destino.with_suffix(".zip.tmp"), destino.with_suffix(".csv.tmp")
    try:
        bajar(url, comprimido)
        with zipfile.ZipFile(comprimido) as z:
            [csv] = [n for n in z.namelist() if n.lower().endswith(".csv")]
            with z.open(csv) as entrada, open(tmp, "wb") as salida:
                shutil.copyfileobj(entrada, salida, 1 << 20)  # comprueba también la suma de control
        reemplazar(tmp, destino)
    finally:
        comprimido.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)
    registro[destino.name] = {"version": version, "descarga": date.today().isoformat()}
    print(f"  {año}: {destino.stat().st_size / 1e6:,.0f} MB")


def catalogo(registro: dict) -> None:
    # El archivo cambia de nombre con cada versión, así que se busca cuál es el vigente.
    with abrir(CATALOGO) as r:
        enlaces = set(re.findall(r'https?://[^"\s]+\.csv', r.read().decode()))
    if len(enlaces) != 1:
        raise ValueError(f"se esperaba un CSV en la página del catálogo y hay {len(enlaces)}")
    [url] = enlaces
    destino = ESTABLECIMIENTOS_NUEVOS
    if destino.exists() and registro.get(destino.name, {}).get("version") == url:
        print("  catálogo: sin cambios")
        return
    tmp = destino.with_suffix(".tmp")
    time.sleep(ESPERA)
    try:
        bajar(url, tmp)
        reemplazar(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)
    registro[destino.name] = {"version": url, "descarga": date.today().isoformat()}
    print(f"  catálogo: {url.rsplit('/', 1)[1]}")


def main() -> None:
    print("\n:: descarga")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ESTABLECIMIENTOS_NUEVOS.parent.mkdir(parents=True, exist_ok=True)
    registro = json.loads(REGISTRO.read_text()) if REGISTRO.exists() else {}
    try:
        catalogo(registro)
        for año in (date.today().year - 1, date.today().year):
            atenciones(año, registro)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        sys.exit(f"no se pudo descargar: {error}")
    finally:
        REGISTRO.write_text(json.dumps(registro, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
