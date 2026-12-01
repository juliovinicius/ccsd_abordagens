"""Leitura dos arquivos de retorno da ferramenta de disparo.

Interessa apenas a coluna ``IDPESSOA``: cada valor é um CPF efetivamente
abordado naquele disparo. Delimitador e codificação são detectados, porque a
exportação pode sair com ``;`` ou ``,`` e em UTF-8 ou ANSI.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from .arquivos import listar_arquivos, longo
from .nomes import normalizar_cabecalho, normalizar_cpf

CODIFICACOES = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
DELIMITADORES = (";", ",", "\t", "|")


class ErroDeRetorno(Exception):
    """Arquivo de retorno ilegível ou sem a coluna de CPF."""


@dataclass
class Retorno:
    """Conteúdo aproveitável de um arquivo de retorno."""

    caminho: Path
    cpfs: frozenset[str]
    linhas: int = 0
    invalidos: int = 0
    duplicados: int = 0
    coluna: str = ""
    delimitador: str = ";"
    codificacao: str = "utf-8"
    cabecalho: tuple[str, ...] = field(default=())

    @property
    def nome(self) -> str:
        return self.caminho.name

    @property
    def vazio(self) -> bool:
        return not self.cpfs


def _detectar_codificacao(caminho: Path) -> tuple[str, str]:
    """Devolve (codificação, texto) na primeira codificação que ler o arquivo."""
    with open(longo(caminho), "rb") as fluxo:
        bruto = fluxo.read()
    if not bruto.strip():
        raise ErroDeRetorno(f"Arquivo de retorno vazio: {caminho.name}")
    for codificacao in CODIFICACOES:
        try:
            return codificacao, bruto.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise ErroDeRetorno(f"Não foi possível ler o arquivo (codificação): {caminho.name}")


def _detectar_delimitador(amostra: str) -> str:
    """Escolhe o delimitador pela primeira linha (o que mais divide colunas)."""
    primeira = next((l for l in amostra.splitlines() if l.strip()), "")
    try:
        return csv.Sniffer().sniff(primeira, delimiters="".join(DELIMITADORES)).delimiter
    except csv.Error:
        pass
    melhor, contagem = ";", 0
    for delimitador in DELIMITADORES:
        atual = primeira.count(delimitador)
        if atual > contagem:
            melhor, contagem = delimitador, atual
    return melhor


def _localizar_coluna(cabecalho: list[str], nomes_aceitos: tuple[str, ...]) -> int | None:
    """Índice da coluna de CPF do retorno.

    Tenta os nomes configurados e, se nenhum casar, aceita uma coluna cujo nome
    *contenha* um deles — a exportação traz ``PESSOA_IDPESSOA`` e pode ganhar
    outros prefixos de entidade sem aviso.
    """
    normalizados = [normalizar_cabecalho(c) for c in cabecalho]
    for aceito in nomes_aceitos:
        if aceito in normalizados:
            return normalizados.index(aceito)
    for aceito in nomes_aceitos:
        if len(aceito) < 6:  # evita casar "CPF" dentro de qualquer coisa
            continue
        for indice, nome in enumerate(normalizados):
            if aceito in nome:
                return indice
    return None


def ler(
    caminho: str | Path,
    nomes_idpessoa: tuple[str, ...] = ("PESSOAIDPESSOA", "IDPESSOA"),
) -> Retorno:
    """Lê um arquivo de retorno e devolve o conjunto de CPFs abordados."""
    caminho = Path(caminho)
    if caminho.suffix.lower() in {".xlsx", ".xlsm"}:
        return _ler_excel(caminho, nomes_idpessoa)

    codificacao, texto = _detectar_codificacao(caminho)
    delimitador = _detectar_delimitador(texto[:4096])
    leitor = csv.reader(texto.splitlines(), delimiter=delimitador)

    try:
        cabecalho = next(leitor)
    except StopIteration:
        raise ErroDeRetorno(f"Arquivo de retorno sem cabeçalho: {caminho.name}") from None

    indice = _localizar_coluna(cabecalho, nomes_idpessoa)
    if indice is None:
        raise ErroDeRetorno(
            f"Coluna de CPF não encontrada em {caminho.name}. "
            f"Esperado um de {list(nomes_idpessoa)}; o arquivo tem {cabecalho}."
        )

    cpfs: set[str] = set()
    linhas = invalidos = duplicados = 0
    for registro in leitor:
        if not registro or all(not str(c).strip() for c in registro):
            continue
        linhas += 1
        valor = registro[indice] if indice < len(registro) else None
        cpf = normalizar_cpf(valor)
        if cpf is None:
            invalidos += 1
            continue
        if cpf in cpfs:
            duplicados += 1
            continue
        cpfs.add(cpf)

    return Retorno(
        caminho=caminho,
        cpfs=frozenset(cpfs),
        linhas=linhas,
        invalidos=invalidos,
        duplicados=duplicados,
        coluna=cabecalho[indice],
        delimitador=delimitador,
        codificacao=codificacao,
        cabecalho=tuple(cabecalho),
    )


def _ler_excel(caminho: Path, nomes_idpessoa: tuple[str, ...]) -> Retorno:
    """Variante para retornos exportados em Excel."""
    from openpyxl import load_workbook

    planilha = load_workbook(longo(caminho), read_only=True, data_only=True)
    try:
        aba = planilha.worksheets[0]
        iterador = aba.iter_rows(values_only=True)
        cabecalho_bruto = next(iterador, None)
        if cabecalho_bruto is None:
            raise ErroDeRetorno(f"Arquivo de retorno sem cabeçalho: {caminho.name}")
        cabecalho = ["" if c is None else str(c) for c in cabecalho_bruto]
        indice = _localizar_coluna(cabecalho, nomes_idpessoa)
        if indice is None:
            raise ErroDeRetorno(
                f"Coluna de CPF não encontrada em {caminho.name}. "
                f"Esperado um de {list(nomes_idpessoa)}; o arquivo tem {cabecalho}."
            )
        cpfs: set[str] = set()
        linhas = invalidos = duplicados = 0
        for registro in iterador:
            if registro is None or all(c is None or str(c).strip() == "" for c in registro):
                continue
            linhas += 1
            cpf = normalizar_cpf(registro[indice] if indice < len(registro) else None)
            if cpf is None:
                invalidos += 1
            elif cpf in cpfs:
                duplicados += 1
            else:
                cpfs.add(cpf)
        return Retorno(
            caminho=caminho,
            cpfs=frozenset(cpfs),
            linhas=linhas,
            invalidos=invalidos,
            duplicados=duplicados,
            coluna=cabecalho[indice],
            delimitador="",
            codificacao="xlsx",
            cabecalho=tuple(cabecalho),
        )
    finally:
        planilha.close()


def listar(pasta: Path, extensoes: tuple[str, ...] = (".csv", ".txt")) -> list[Path]:
    """Arquivos de retorno disponíveis na pasta de entrada, em ordem de nome."""
    aceitas = {e.lower() for e in extensoes}
    encontrados = [
        caminho
        for caminho in listar_arquivos(pasta)
        if caminho.suffix.lower() in aceitas and not caminho.name.startswith("~$")
    ]
    return sorted(encontrados, key=lambda c: c.name.lower())
