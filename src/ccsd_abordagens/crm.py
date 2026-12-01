"""Leitura e preenchimento da coluna GRUPO das bases CRM (.xlsx).

A regra é a do processo manual:

* ``DISPARO`` = Controle  -> ``CONTROLE`` (não recebe comunicação);
* ``DISPARO`` = Ação e CPF presente no retorno -> ``COM ABORDAGEM``;
* ``DISPARO`` = Ação e CPF ausente do retorno  -> ``SEM ABORDAGEM``.

O trabalho é feito em duas etapas: :func:`preparar` calcula tudo em memória
(para o resumo e a confirmação do analista) e :func:`gravar` grava o arquivo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from . import arquivos
from .config import Config
from .nomes import normalizar_cabecalho, normalizar_cpf, normalizar_texto

STATUS_OK = "PRONTO"
STATUS_GRAVADO = "GRAVADO"
STATUS_JA_PREENCHIDA = "JA_PREENCHIDA"
STATUS_COLUNAS_FALTANDO = "COLUNAS_FALTANDO"
STATUS_EM_USO = "EM_USO"
STATUS_SEM_LINHAS = "SEM_LINHAS"
STATUS_ERRO = "ERRO"
STATUS_SIMULADO = "SIMULADO"

#: Status que impedem a gravação e mantêm o retorno na pasta de entrada.
STATUS_BLOQUEANTES = frozenset(
    {STATUS_JA_PREENCHIDA, STATUS_COLUNAS_FALTANDO, STATUS_EM_USO, STATUS_SEM_LINHAS, STATUS_ERRO}
)


class ErroDeBaseCRM(Exception):
    """Base CRM com estrutura inesperada."""


@dataclass
class Preparo:
    """Resultado do cálculo de uma base CRM, antes de gravar."""

    caminho: Path
    status: str
    observacao: str = ""
    linhas: int = 0
    com_abordagem: int = 0
    sem_abordagem: int = 0
    controle: int = 0
    inconsistencias: int = 0
    aba: str = ""
    colunas: dict[str, int] = field(default_factory=dict)
    detalhes: list[str] = field(default_factory=list)
    _planilha: object | None = None
    _pendentes: list[tuple[int, str]] = field(default_factory=list)

    @property
    def nome(self) -> str:
        return self.caminho.name

    @property
    def pode_gravar(self) -> bool:
        return self.status == STATUS_OK

    def fechar(self) -> None:
        """Libera a planilha carregada em memória."""
        if self._planilha is not None:
            try:
                self._planilha.close()
            except Exception:  # pragma: no cover - close é best effort
                pass
            self._planilha = None
            self._pendentes = []


def _localizar_colunas(aba, config: Config) -> dict[str, int]:
    """Índices (1-based) das colunas CPF/DISPARO/GRUPO pela linha 1."""
    cabecalho = {}
    for coluna in range(1, (aba.max_column or 0) + 1):
        nome = normalizar_cabecalho(aba.cell(row=1, column=coluna).value)
        if nome and nome not in cabecalho:
            cabecalho[nome] = coluna

    procurados = {
        "cpf": config.nomes_cpf,
        "disparo": config.nomes_disparo,
        "grupo": config.nomes_grupo,
    }
    encontradas: dict[str, int] = {}
    faltando: list[str] = []
    for chave, aceitos in procurados.items():
        for aceito in aceitos:
            if aceito in cabecalho:
                encontradas[chave] = cabecalho[aceito]
                break
        else:
            faltando.append(chave.upper())
    if faltando:
        lido = ", ".join(sorted(cabecalho)) or "(vazio)"
        raise ErroDeBaseCRM(
            f"coluna(s) não encontrada(s): {', '.join(faltando)}. Cabeçalho lido: {lido}"
        )
    return encontradas


def preparar(caminho: str | Path, cpfs_abordados: frozenset[str], config: Config) -> Preparo:
    """Calcula o preenchimento de uma base CRM sem alterar o arquivo."""
    caminho = Path(caminho)

    bloqueado, motivo = arquivos.em_uso(caminho)
    if bloqueado:
        return Preparo(caminho=caminho, status=STATUS_EM_USO, observacao=motivo)

    try:
        planilha = load_workbook(arquivos.longo(caminho))
    except Exception as erro:  # arquivo corrompido, formato inesperado...
        return Preparo(
            caminho=caminho,
            status=STATUS_ERRO,
            observacao=f"não foi possível abrir a planilha: {erro}",
        )

    try:
        aba = planilha.worksheets[0]
        colunas = _localizar_colunas(aba, config)
    except ErroDeBaseCRM as erro:
        planilha.close()
        return Preparo(caminho=caminho, status=STATUS_COLUNAS_FALTANDO, observacao=str(erro))
    except Exception as erro:  # pragma: no cover - defensivo
        planilha.close()
        return Preparo(caminho=caminho, status=STATUS_ERRO, observacao=str(erro))

    col_cpf, col_disparo, col_grupo = colunas["cpf"], colunas["disparo"], colunas["grupo"]

    preparo = Preparo(
        caminho=caminho,
        status=STATUS_OK,
        aba=aba.title,
        colunas=colunas,
        _planilha=planilha,
    )

    pendentes: list[tuple[int, str]] = []
    detalhes: list[str] = []
    valores_desconhecidos: dict[str, int] = {}

    for linha in range(2, (aba.max_row or 1) + 1):
        bruto_cpf = aba.cell(row=linha, column=col_cpf).value
        bruto_disparo = aba.cell(row=linha, column=col_disparo).value
        bruto_grupo = aba.cell(row=linha, column=col_grupo).value

        vazia = (
            (bruto_cpf is None or str(bruto_cpf).strip() == "")
            and (bruto_disparo is None or str(bruto_disparo).strip() == "")
            and (bruto_grupo is None or str(bruto_grupo).strip() == "")
        )
        if vazia:
            continue

        if bruto_grupo is not None and str(bruto_grupo).strip() != "":
            planilha.close()
            preparo._planilha = None
            return Preparo(
                caminho=caminho,
                status=STATUS_JA_PREENCHIDA,
                observacao=(
                    f"a coluna GRUPO já tem valor na linha {linha} "
                    f"({str(bruto_grupo).strip()!r}); arquivo ignorado"
                ),
                aba=aba.title,
                colunas=colunas,
            )

        preparo.linhas += 1
        disparo = normalizar_texto(bruto_disparo)

        if disparo in config.valores_controle:
            pendentes.append((linha, config.texto_controle))
            preparo.controle += 1
            continue

        if disparo not in config.valores_acao:
            preparo.inconsistencias += 1
            valores_desconhecidos[disparo or "(vazio)"] = (
                valores_desconhecidos.get(disparo or "(vazio)", 0) + 1
            )
            continue

        cpf = normalizar_cpf(bruto_cpf)
        if cpf is None:
            preparo.inconsistencias += 1
            if len(detalhes) < 20:
                detalhes.append(f"linha {linha}: CPF inválido ({bruto_cpf!r}) no grupo Ação")
            continue

        if cpf in cpfs_abordados:
            pendentes.append((linha, config.texto_com_abordagem))
            preparo.com_abordagem += 1
        else:
            pendentes.append((linha, config.texto_sem_abordagem))
            preparo.sem_abordagem += 1

    for valor, quantidade in valores_desconhecidos.items():
        detalhes.append(f"valor de DISPARO não reconhecido: {valor} ({quantidade} linha(s))")

    preparo.detalhes = detalhes
    preparo._pendentes = pendentes

    if preparo.linhas == 0:
        preparo.fechar()
        preparo.status = STATUS_SEM_LINHAS
        preparo.observacao = "a base não tem linhas de dados"
    elif not pendentes:
        preparo.fechar()
        preparo.status = STATUS_SEM_LINHAS
        preparo.observacao = (
            "nenhuma linha pôde ser classificada "
            f"({preparo.inconsistencias} inconsistência(s))"
        )

    return preparo


def gravar(preparo: Preparo, config: Config, momento: datetime | None = None) -> Preparo:
    """Aplica o preenchimento calculado e salva a base CRM.

    ``momento`` é o início da execução, usado para nomear a subpasta do
    backup, de modo que todas as bases de uma rodada fiquem juntas.

    Grava num arquivo temporário na mesma pasta e só então substitui o
    original, para que uma queda de rede no meio não deixe a base corrompida.
    """
    if not preparo.pode_gravar or preparo._planilha is None:
        return preparo

    caminho = preparo.caminho
    planilha = preparo._planilha

    try:
        arquivos.garantir_gravavel(caminho)
    except arquivos.ArquivoEmUso as erro:
        preparo.fechar()
        preparo.status = STATUS_EM_USO
        preparo.observacao = str(erro)
        return preparo

    if config.backup:
        try:
            destino = arquivos.fazer_backup(caminho, config.pasta_backups, momento)
            preparo.detalhes.append(f"backup: {destino}")
        except OSError as erro:
            preparo.fechar()
            preparo.status = STATUS_ERRO
            preparo.observacao = f"falha ao criar o backup: {erro}"
            return preparo

    aba = planilha[preparo.aba]
    coluna = preparo.colunas["grupo"]
    for linha, valor in preparo._pendentes:
        aba.cell(row=linha, column=coluna).value = valor

    temporario = caminho.with_name(f"~tmp_{os.getpid()}_{caminho.name}")
    try:
        planilha.save(arquivos.longo(temporario))
        planilha.close()
        preparo._planilha = None
        arquivos.substituir(temporario, caminho)
    except Exception as erro:
        preparo.fechar()
        try:
            if arquivos.existe(temporario):
                os.remove(arquivos.longo(temporario))
        except OSError:
            pass
        preparo.status = STATUS_ERRO
        preparo.observacao = f"falha ao gravar: {erro}"
        return preparo

    preparo.fechar()
    preparo.status = STATUS_GRAVADO
    return preparo


def listar_bases(pasta: Path) -> list[Path]:
    """Todas as bases ``.xlsx`` sob ``pasta`` (recursivo), ignorando temporários."""
    encontradas = [
        caminho
        for caminho in arquivos.listar_arquivos(pasta, recursivo=True)
        if caminho.suffix.lower() in {".xlsx", ".xlsm"}
        and not caminho.name.startswith("~$")
        and not caminho.name.startswith("~tmp_")
    ]
    return sorted(encontradas, key=lambda c: str(c).lower())
