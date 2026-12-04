from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description="Gera o pacote Windows do sheet-happens")
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    dist_dir = args.dist_dir.resolve()
    if dist_dir == ROOT or not dist_dir.is_relative_to(ROOT):
        raise SystemExit("O destino do pacote deve ficar dentro do projeto.")
    if os.name != "nt":
        raise SystemExit("Gere este executável em Windows x64.")
    run("tools/build/criar_icone.py")
    run("tools/build/baixar_sumatra.py")
    run("-m", "pytest", "-q")
    # Os destinos ficam dentro do repositório; nunca limpamos caminhos recebidos do usuário.
    for folder in ("dist", "build"):
        if (ROOT / folder).resolve().parent != ROOT:
            raise SystemExit("Destino de build fora do projeto.")
    run("-m", "PyInstaller", "--noconfirm", "--distpath", dist_dir, "tools/build/sheet-happens.spec")
    output = dist_dir / "AtualizarAlugueis"
    shutil.copy2(ROOT / "README.md", output / "README.md")
    shutil.copy2(ROOT / "config" / "config.exemplo.json", output / "config.exemplo.json")
    for file in ("configuracao.md", "desenvolvimento.md"):
        destination = output / "docs" / file
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "docs" / file, destination)
    shutil.copytree(ROOT / "docs" / "images", output / "docs" / "images", dirs_exist_ok=True)
    guide = ROOT / "docs" / "local" / "GUIA_DO_PAI.pdf"
    if guide.is_file():
        shutil.copy2(guide, output / "GUIA_DO_PAI.pdf")
    for file in ("criar-atalho.ps1", "instalar.ps1"):
        shutil.copy2(ROOT / "tools" / "windows" / file, output / file)
    licenses = output / "licencas"
    licenses.mkdir(exist_ok=True)
    for file in ("SumatraPDF-3.6.1-source.zip", "SumatraPDF-LICENSE.txt"):
        shutil.copy2(ROOT / "vendor" / file, licenses / file)
    # Licenças das distribuições Python efetivamente utilizadas no pacote.
    for distribution in metadata.distributions():
        name = distribution.metadata["Name"]
        for file in distribution.files or []:
            if ".dist-info/" in str(file).replace("\\", "/") and any(
                part in file.name.lower() for part in ("license", "copying", "notice")
            ):
                source = Path(distribution.locate_file(file))
                if source.is_file():
                    dest = licenses / name / Path(*file.parts[1:])
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, dest)
    run_result = ROOT / "build" / "exe-smoke.json"
    subprocess.run([str(output / "AtualizarAlugueis.exe"), "--smoke-test", str(run_result)],
                   cwd=output, check=True, timeout=120)
    import json
    if not json.loads(run_result.read_text(encoding="utf-8"))["ok"]:
        raise SystemExit("O teste do executável falhou.")
    shutil.copy2(run_result, output / "VALIDACAO_EXECUTAVEL.json")
    print(f"Executável e pacote prontos em {output}")


if __name__ == "__main__":
    main()
