"""Validação contra gabarito usando os arquivos de exemplo.

Monta uma cópia da árvore da rede numa pasta temporária, roda a automação sobre
as bases de ``exemplos/crm_nao_preenchidas`` com os retornos de
``exemplos/retornos`` e compara, célula a célula, a coluna GRUPO resultante com
a base equivalente em ``exemplos/crm_preenchidas`` (o gabarito do analista).

Nada em ``exemplos/`` é alterado: tudo acontece em cópias.

Uso::

    .venv\\Scripts\\python scripts\\validar_exemplos.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from openpyxl import load_workbook  # noqa: E402

from ccsd_abordagens import app, config as configuracao  # noqa: E402
from ccsd_abordagens.arquivos import longo  # noqa: E402
from ccsd_abordagens.config import Config  # noqa: E402
from ccsd_abordagens.nomes import analisar, normalizar_cabecalho, normalizar_texto  # noqa: E402

EXEMPLOS = RAIZ / "exemplos"


def _coluna_grupo(caminho: Path) -> list[str]:
    planilha = load_workbook(longo(caminho), data_only=True)
    try:
        aba = planilha.worksheets[0]
        cabecalho = [normalizar_cabecalho(c.value) for c in aba[1]]
        if "GRUPO" not in cabecalho:
            raise SystemExit(f"{caminho.name}: não tem coluna GRUPO")
        coluna = cabecalho.index("GRUPO") + 1
        valores = []
        for linha in range(2, (aba.max_row or 1) + 1):
            if all(
                aba.cell(row=linha, column=c).value in (None, "")
                for c in range(1, len(cabecalho) + 1)
            ):
                continue
            valores.append(normalizar_texto(aba.cell(row=linha, column=coluna).value))
        return valores
    finally:
        planilha.close()


def main() -> int:
    nao_preenchidas = sorted(
        c for c in (EXEMPLOS / "crm_nao_preenchidas").glob("*.xls*") if not c.name.startswith("~$")
    )
    retornos = sorted(
        c
        for c in (EXEMPLOS / "retornos").glob("*")
        if c.is_file() and c.name not in {".gitkeep", "LEIA-ME.md"}
    )
    gabaritos = {
        c.name: c
        for c in (EXEMPLOS / "crm_preenchidas").glob("*.xls*")
        if not c.name.startswith("~$")
    }

    if not nao_preenchidas or not retornos:
        print("Coloque os arquivos de exemplo em exemplos/ antes de validar.")
        print(f"  crm_nao_preenchidas: {len(nao_preenchidas)} arquivo(s)")
        print(f"  retornos ..........: {len(retornos)} arquivo(s)")
        return 1

    temporaria = Path(tempfile.mkdtemp(prefix="ccsd_validacao_"))
    raiz = temporaria / "2. Disparo de Campanhas"
    automacao = raiz / "Automação - Abordagens"
    (automacao / "retornos").mkdir(parents=True)

    for base in nao_preenchidas:
        assinatura = analisar(base)
        if assinatura.data is None:
            print(f"AVISO: {base.name} não tem data no nome; usando 2026.11")
        pasta_mes = raiz / (
            f"{assinatura.data:%Y.%m}" if assinatura.data else "2026.11"
        )
        pasta_mes.mkdir(parents=True, exist_ok=True)
        shutil.copy2(longo(base), longo(pasta_mes / base.name))
    for arquivo in retornos:
        shutil.copy2(longo(arquivo), longo(automacao / "retornos" / arquivo.name))

    cfg = Config(
        raiz_disparos=raiz,
        pasta_retornos=automacao / "retornos",
        pasta_processados=automacao / "processados",
        pasta_nao_identificados=automacao / "nao_identificados",
        pasta_backups=automacao / "backups",
        pasta_logs=automacao / "logs",
    )
    configuracao.carregar = lambda caminho=None: cfg  # type: ignore[assignment]
    codigo = app.main(["--sem-confirmacao", "--sem-pausa"])

    print()
    print("=" * 78)
    print(" Comparação com o gabarito (exemplos/crm_preenchidas)")
    print("=" * 78)

    divergencias = 0
    comparadas = 0
    for base in nao_preenchidas:
        gabarito = gabaritos.get(base.name)
        processada = next(raiz.rglob(base.name), None)
        if gabarito is None:
            print(f"\n- {base.name}: sem gabarito correspondente (pulado)")
            continue
        if processada is None:
            print(f"\n- {base.name}: a base não foi encontrada na execução (pulado)")
            continue
        comparadas += 1
        obtido, esperado = _coluna_grupo(processada), _coluna_grupo(gabarito)
        if obtido == esperado:
            print(f"\n- {base.name}: OK ({len(obtido)} linha(s) idênticas)")
            continue
        divergencias += 1
        print(f"\n- {base.name}: DIVERGENTE")
        if len(obtido) != len(esperado):
            print(f"    linhas: obtido {len(obtido)} x gabarito {len(esperado)}")
        mostradas = 0
        for indice, (a, b) in enumerate(zip(obtido, esperado), start=2):
            if a != b and mostradas < 15:
                print(f"    linha {indice}: obtido {a!r} x gabarito {b!r}")
                mostradas += 1

    print()
    print(f" Bases comparadas: {comparadas} | divergentes: {divergencias}")
    print(f" Pasta da execução (para conferir): {temporaria}")
    print(f" Código de saída da aplicação: {codigo}")
    return 0 if comparadas and not divergencias else 2


if __name__ == "__main__":
    sys.exit(main())
