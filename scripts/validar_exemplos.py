"""Validação da automação contra os arquivos de exemplo.

Duas aferições, ambas sem olhar o conteúdo dos arquivos para decidir nada:

1. **Preenchimento** — monta uma cópia da árvore da rede, roda a automação
   sobre as bases de ``exemplos/crm_nao_preenchidas`` com os retornos de
   ``exemplos/retornos`` e compara a coluna GRUPO, célula a célula, com a base
   equivalente em ``exemplos/crm_preenchidas`` (o gabarito do analista).
2. **Pareamento** — se existir ``exemplos/pares_esperados.csv``
   (``retorno;base``), confere, para cada par conhecido, se o nome do arquivo
   leva à base certa: como par automático, como primeira opção do menu, ou
   errado.

Nada em ``exemplos/`` é alterado: tudo acontece em cópias.

Uso::

    .venv\\Scripts\\python scripts\\validar_exemplos.py
"""

from __future__ import annotations

import csv
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from openpyxl import load_workbook  # noqa: E402

from ccsd_abordagens import app, config as configuracao, pareamento  # noqa: E402
from ccsd_abordagens.arquivos import longo  # noqa: E402
from ccsd_abordagens.config import Config  # noqa: E402
from ccsd_abordagens.nomes import analisar, normalizar_cabecalho, normalizar_texto  # noqa: E402

EXEMPLOS = RAIZ / "exemplos"
ARQUIVO_PARES = EXEMPLOS / "pares_esperados.csv"


def titulo(texto: str) -> None:
    print()
    print("=" * 94)
    print(f" {texto}")
    print("=" * 94)


def coluna_grupo(caminho: Path) -> list[str]:
    """Valores normalizados da coluna GRUPO, só das linhas com dados."""
    planilha = load_workbook(longo(caminho), read_only=True, data_only=True)
    try:
        aba = planilha.worksheets[0]
        linhas = aba.iter_rows(values_only=True)
        cabecalho = [normalizar_cabecalho(c) for c in next(linhas, ())]
        if "GRUPO" not in cabecalho:
            raise SystemExit(f"{caminho.name}: não tem coluna GRUPO")
        indice = cabecalho.index("GRUPO")
        return [
            normalizar_texto(registro[indice])
            for registro in linhas
            if registro is not None and not all(c is None for c in registro)
        ]
    finally:
        planilha.close()


def listar(pasta: Path, padrao: str) -> list[Path]:
    return sorted(
        c for c in pasta.glob(padrao) if c.is_file() and not c.name.startswith("~$")
    )


def montar_sandbox(bases: list[Path], retornos: list[Path]) -> tuple[Path, Config]:
    """Replica a árvore da rede numa pasta temporária, com cópias."""
    temporaria = Path(tempfile.mkdtemp(prefix="ccsd_validacao_"))
    raiz = temporaria / "2. Disparo de Campanhas"
    automacao = raiz / "Automação - Abordagens"
    (automacao / "retornos").mkdir(parents=True)

    for base in bases:
        data = analisar(base).data
        pasta_mes = raiz / (f"{data:%Y.%m}" if data else "sem_data")
        pasta_mes.mkdir(parents=True, exist_ok=True)
        shutil.copy2(longo(base), longo(pasta_mes / base.name))
    for arquivo in retornos:
        shutil.copy2(longo(arquivo), longo(automacao / "retornos" / arquivo.name))

    config = Config(
        raiz_disparos=raiz,
        pasta_retornos=automacao / "retornos",
        pasta_processados=automacao / "processados",
        pasta_nao_identificados=automacao / "nao_identificados",
        pasta_backups=automacao / "backups",
        pasta_logs=automacao / "logs",
    )
    return temporaria, config


def aferir_preenchimento(bases: list[Path], gabaritos: dict[str, Path], raiz: Path) -> int:
    """Compara cada base processada com o gabarito. Devolve o nº de divergências."""
    titulo("Preenchimento: resultado x gabarito")
    identicas = divergentes = nao_processadas = sem_gabarito = 0

    for base in bases:
        processada = next(raiz.rglob(base.name), None)
        if processada is None:
            print(f"\n- {base.name}: não encontrada na execução")
            continue
        obtido = coluna_grupo(processada)
        if not any(obtido):
            nao_processadas += 1
            print(f"\n- {base.name}: NÃO PROCESSADA (sem par exato; iria ao menu)")
            continue
        gabarito = gabaritos.get(base.name)
        if gabarito is None:
            sem_gabarito += 1
            print(f"\n- {base.name}: preenchida, mas sem gabarito para comparar")
            continue
        esperado = coluna_grupo(gabarito)
        if obtido == esperado:
            identicas += 1
            print(f"\n- {base.name}: IDÊNTICO ao gabarito ({len(obtido)} linhas)")
            continue
        divergentes += 1
        print(f"\n- {base.name}: DIVERGENTE")
        if len(obtido) != len(esperado):
            print(f"    linhas: obtido {len(obtido)} x gabarito {len(esperado)}")
        mostradas = 0
        for indice, (a, b) in enumerate(zip(obtido, esperado), start=2):
            if a != b and mostradas < 15:
                print(f"    linha {indice}: obtido {a!r} x gabarito {b!r}")
                mostradas += 1
        total = sum(1 for a, b in zip(obtido, esperado) if a != b)
        print(f"    células divergentes: {total}")

    print()
    print(
        f" idênticas: {identicas} | divergentes: {divergentes} | "
        f"não processadas: {nao_processadas} | sem gabarito: {sem_gabarito}"
    )
    return divergentes


def aferir_pareamento(config: Config) -> int:
    """Confere os pares conhecidos. Devolve o nº de pares errados."""
    if not ARQUIVO_PARES.exists():
        return 0
    with ARQUIVO_PARES.open(encoding="utf-8-sig", newline="") as fluxo:
        # linhas iniciadas por "#" sao comentario (o modelo .exemplo usa isso
        # para explicar o formato, e o analista pode anotar no arquivo real)
        uteis = [linha for linha in fluxo if not linha.lstrip().startswith("#")]
    esperados = [
        (linha["retorno"].strip(), linha["base"].strip())
        for linha in csv.DictReader(uteis, delimiter=";")
        if linha.get("retorno") and linha.get("base")
    ]
    if not esperados:
        return 0

    titulo(f"Pareamento pelo nome: {len(esperados)} par(es) conhecido(s)")
    automaticos = primeiros = errados = ausentes = 0
    cache: dict = {}

    for nome_retorno, nome_base in esperados:
        caminho = config.pasta_retornos / nome_retorno
        if not caminho.exists():
            ausentes += 1
            print(f"\n- {nome_retorno[:80]}: retorno não está em exemplos/retornos")
            continue
        resultado = pareamento.procurar(caminho, config, cache)
        automatico = resultado.automatico
        if automatico is not None and automatico.caminho.name == nome_base:
            automaticos += 1
            print(f"\n- {nome_base}\n    AUTOMÁTICO correto (nota {automatico.nota:.2f})")
        elif resultado.candidatas and resultado.candidatas[0].caminho.name == nome_base:
            primeiros += 1
            segunda = resultado.candidatas[1].nota if len(resultado.candidatas) > 1 else 0.0
            print(
                f"\n- {nome_base}\n    1ª opção do menu "
                f"(nota {resultado.candidatas[0].nota:.2f}, 2ª colocada {segunda:.2f})"
            )
        else:
            errados += 1
            posicao = next(
                (
                    i
                    for i, c in enumerate(resultado.candidatas, 1)
                    if c.caminho.name == nome_base
                ),
                None,
            )
            topo = resultado.candidatas[0].caminho.name if resultado.candidatas else "(nenhuma)"
            print(
                f"\n- {nome_base}\n    ERRADO: 1ª opção é {topo}; "
                f"a base certa está na posição {posicao}"
            )

    print()
    print(
        f" automáticos: {automaticos} | 1ª opção do menu: {primeiros} | "
        f"errados: {errados} | retornos ausentes: {ausentes}"
    )
    return errados


def main() -> int:
    bases = listar(EXEMPLOS / "crm_nao_preenchidas", "*.xls*")
    retornos = [
        c
        for c in listar(EXEMPLOS / "retornos", "*")
        if c.suffix.lower() in {".csv", ".txt"}
    ]
    gabaritos = {c.name: c for c in listar(EXEMPLOS / "crm_preenchidas", "*.xls*")}

    if not bases or not retornos:
        print("Coloque os arquivos de exemplo em exemplos/ antes de validar.")
        print(f"  crm_nao_preenchidas: {len(bases)} arquivo(s)")
        print(f"  retornos ..........: {len(retornos)} arquivo(s)")
        return 1

    temporaria, config = montar_sandbox(bases, retornos)
    configuracao.carregar = lambda caminho=None: config  # type: ignore[assignment]

    errados = aferir_pareamento(config)
    codigo_app = app.main(["--sem-confirmacao", "--sem-pausa"])
    divergentes = aferir_preenchimento(bases, gabaritos, temporaria)

    titulo("Resultado da validação")
    print(f" Pares errados ........: {errados}")
    print(f" Bases divergentes ....: {divergentes}")
    print(f" Código da aplicação ..: {codigo_app}")
    print(f" Pasta da execução ....: {temporaria}")
    return 0 if not errados and not divergentes else 2


if __name__ == "__main__":
    sys.exit(main())
