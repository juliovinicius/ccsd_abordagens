"""Empacota a automação num único arquivo ``dist/abordagens.pyz``.

Motivo: publicar o código como ~400 arquivos ``.py`` soltos na unidade de rede
é inviável. A cópia leva mais de dez minutos (latência por arquivo no SMB) e,
pior, cada execução pagaria essa latência de novo na hora dos ``import``. Num
zip, a publicação é um arquivo só e o Python importa direto dele (zipimport).

O pacote leva o código e as dependências (``openpyxl`` e ``et_xmlfile``, ambas
Python puro e sem acesso a arquivos em disco, portanto seguras no zip).

Uso::

    .venv\\Scripts\\python scripts\\empacotar.py
"""

from __future__ import annotations

import shutil
import sys
import zipapp
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "dist" / "abordagens.pyz"
DEPENDENCIAS = ("openpyxl", "et_xmlfile")

CONTEUDO_MAIN = '''"""Ponto de entrada do pacote (zipapp)."""

import sys

from ccsd_abordagens.app import main

if __name__ == "__main__":
    sys.exit(main())
'''


def _sem_cache(caminho: Path) -> bool:
    """Filtro do zipapp: deixa de fora bytecode e metadados."""
    partes = caminho.parts
    return not (
        "__pycache__" in partes
        or caminho.suffix in {".pyc", ".pyo"}
        or any(p.endswith((".dist-info", ".egg-info")) for p in partes)
    )


def main() -> int:
    pacotes = RAIZ / ".venv" / "Lib" / "site-packages"
    faltando = [d for d in DEPENDENCIAS if not (pacotes / d).is_dir()]
    if faltando:
        print(f"ERRO: dependência(s) não encontrada(s) em {pacotes}: {faltando}")
        print("Rode primeiro: .\\scripts\\setup_dev.ps1")
        return 1

    montagem = RAIZ / "build" / "pyz"
    if montagem.exists():
        shutil.rmtree(montagem)
    montagem.mkdir(parents=True)

    shutil.copytree(
        RAIZ / "src" / "ccsd_abordagens",
        montagem / "ccsd_abordagens",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    for dependencia in DEPENDENCIAS:
        shutil.copytree(
            pacotes / dependencia,
            montagem / dependencia,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    (montagem / "__main__.py").write_text(CONTEUDO_MAIN, encoding="utf-8")

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    if DESTINO.exists():
        DESTINO.unlink()
    zipapp.create_archive(
        montagem,
        target=DESTINO,
        interpreter=None,  # quem escolhe o Python é o .bat
        filter=_sem_cache,
        compressed=True,
    )
    shutil.rmtree(montagem)

    arquivos = len(
        [c for c in (RAIZ / "src" / "ccsd_abordagens").rglob("*.py")]
    )
    tamanho = DESTINO.stat().st_size / 1024 / 1024
    print(f"Pacote gerado: {DESTINO}")
    print(f"  {tamanho:.1f} MB, um único arquivo ({arquivos} módulos próprios + openpyxl)")
    print("\nTeste antes de publicar:")
    print(f'  py -I "{DESTINO}" --config config.ini.exemplo --simular --sem-pausa')
    return 0


if __name__ == "__main__":
    sys.exit(main())
