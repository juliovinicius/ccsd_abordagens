"""Ponto de entrada: ``python -m ccsd_abordagens`` e o executável gerado."""

from __future__ import annotations

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
