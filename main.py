"""Ponto de entrada do executável gerado pelo PyInstaller.

Existe separado de ``src/ccsd_abordagens/__main__.py`` porque o PyInstaller
executa o arquivo indicado como script solto, sem pacote-pai, e aí os imports
relativos (``from .app import main``) não funcionam.
"""

from __future__ import annotations

import sys

from ccsd_abordagens.app import main

if __name__ == "__main__":
    sys.exit(main())
