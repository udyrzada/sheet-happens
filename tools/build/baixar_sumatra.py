"""Baixa o SumatraPDF portátil oficial e seu código-fonte correspondente."""
from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
URL = "https://www.sumatrapdfreader.org/dl/rel/3.6.1/SumatraPDF-3.6.1-64.zip"
SHA256 = "98b33a518d42986856d225064b0cd2d3643ecf78cbf84ab873d26cc51877a544"
SOURCE_URL = "https://codeload.github.com/sumatrapdfreader/sumatrapdf/zip/refs/tags/3.6.1rel"


def main():
    vendor = ROOT / "vendor"
    vendor.mkdir(exist_ok=True)
    cache = vendor / "sumatra.zip"
    if not cache.is_file():
        response = requests.get(URL, timeout=(10, 180))
        response.raise_for_status()
        cache.write_bytes(response.content)
    data = cache.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise RuntimeError("O download do SumatraPDF não confere com o SHA256 esperado.")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # Sem extractall: o único arquivo aceito tem nome conhecido.
        (vendor / "SumatraPDF.exe").write_bytes(archive.read("SumatraPDF-3.6.1-64.exe"))
    source = vendor / "SumatraPDF-3.6.1-source.zip"
    if not source.is_file():
        response = requests.get(SOURCE_URL, timeout=(10, 180))
        response.raise_for_status()
        source.write_bytes(response.content)
    with zipfile.ZipFile(source) as archive:
        license_file = next(n for n in archive.namelist() if n.endswith("/COPYING") and n.count("/") == 1)
        (vendor / "SumatraPDF-LICENSE.txt").write_bytes(archive.read(license_file))
    print("SumatraPDF 3.6.1 portátil pronto; SHA256 verificado; fonte e licença incluídos.")


if __name__ == "__main__":
    main()
