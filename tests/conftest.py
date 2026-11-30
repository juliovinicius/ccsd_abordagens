"""Fixtures compartilhadas: ambiente de teste no padrão da rede corporativa."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from openpyxl import Workbook

from ccsd_abordagens.arquivos import longo
from ccsd_abordagens.config import Config

CABECALHO_PADRAO = ("CPF", "DISPARO", "GRUPO")


def criar_base_crm(
    caminho: Path,
    linhas,
    cabecalho: tuple[str, ...] = CABECALHO_PADRAO,
    aba: str = "Base",
) -> Path:
    """Cria uma base CRM .xlsx. ``linhas`` são tuplas (cpf, disparo, grupo)."""
    os.makedirs(longo(caminho.parent), exist_ok=True)
    planilha = Workbook()
    pagina = planilha.active
    pagina.title = aba
    pagina.append(list(cabecalho))
    for linha in linhas:
        pagina.append(list(linha))
    planilha.save(longo(caminho))
    planilha.close()
    return caminho


def criar_retorno(
    caminho: Path,
    cpfs,
    delimitador: str = ";",
    codificacao: str = "utf-8-sig",
    cabecalho=("IDCAMPANHA", "IDPESSOA", "CANAL", "DATAENVIO", "STATUS"),
) -> Path:
    """Cria um arquivo de retorno com 5 colunas, sendo IDPESSOA a que importa."""
    os.makedirs(longo(caminho.parent), exist_ok=True)
    from ccsd_abordagens.nomes import normalizar_cabecalho

    indice = [normalizar_cabecalho(c) for c in cabecalho].index("IDPESSOA")
    linhas = [delimitador.join(cabecalho)]
    for cpf in cpfs:
        registro = ["123", "", "SMS", "2026-11-30", "ENVIADO"]
        registro[indice] = str(cpf)
        linhas.append(delimitador.join(registro))
    with open(longo(caminho), "w", encoding=codificacao, newline="") as fluxo:
        fluxo.write("\n".join(linhas) + "\n")
    return caminho


def ler_coluna_grupo(caminho: Path) -> list[str | None]:
    """Valores da coluna GRUPO (da segunda linha em diante)."""
    from openpyxl import load_workbook

    planilha = load_workbook(longo(caminho))
    try:
        pagina = planilha.worksheets[0]
        cabecalho = [str(c.value).strip().upper() if c.value else "" for c in pagina[1]]
        coluna = cabecalho.index("GRUPO") + 1
        return [pagina.cell(row=l, column=coluna).value for l in range(2, pagina.max_row + 1)]
    finally:
        planilha.close()


@pytest.fixture
def ambiente(tmp_path: Path) -> dict[str, Path]:
    """Replica a estrutura da rede: pasta de mês + pasta da automação."""
    raiz = tmp_path / "2. Disparo de Campanhas"
    automacao = raiz / "Automação - Abordagens"
    mes = raiz / "2026.11"
    for pasta in (mes, automacao):
        pasta.mkdir(parents=True, exist_ok=True)
    return {"tmp": tmp_path, "raiz": raiz, "automacao": automacao, "mes": mes}


@pytest.fixture
def config(ambiente) -> Config:
    """Config apontando para o ambiente de teste, com os padrões da aplicação."""
    automacao = ambiente["automacao"]
    cfg = Config(
        raiz_disparos=ambiente["raiz"],
        pasta_retornos=automacao / "retornos",
        pasta_processados=automacao / "processados",
        pasta_nao_identificados=automacao / "nao_identificados",
        pasta_backups=automacao / "backups",
        pasta_logs=automacao / "logs",
        nomes_cpf=("CPF", "CPFCLIENTE"),
        nomes_disparo=("DISPARO",),
        nomes_grupo=("GRUPO",),
        nomes_idpessoa=("IDPESSOA",),
        valores_acao=frozenset({"ACAO"}),
        valores_controle=frozenset({"CONTROLE"}),
    )
    cfg.criar_pastas()
    return cfg
