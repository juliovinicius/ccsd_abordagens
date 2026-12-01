"""Leitura e validação do ``config.ini``.

O arquivo fica ao lado do executável. Caminhos relativos são resolvidos a
partir dessa mesma pasta, de modo que a automação inteira (executável, config,
retornos, logs, backups) viva num único diretório na rede.
"""

from __future__ import annotations

import configparser
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .arquivos import longo
from .nomes import TOKENS_RUIDO_PADRAO, normalizar_cabecalho, normalizar_texto

NOME_CONFIG = "config.ini"
NOME_CONFIG_EXEMPLO = "config.ini.exemplo"

RAIZ_DISPAROS_PADRAO = (
    r"V:\Comercial\CRM"
    r"\2. Campanhas\2. Disparo de Campanhas"
)


class ErroDeConfiguracao(Exception):
    """Configuração ausente, incompleta ou com caminho inacessível."""


def pasta_da_aplicacao() -> Path:
    """Pasta do executável (modo .exe) ou raiz do projeto (modo desenvolvimento)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _lista(texto: str) -> list[str]:
    """Quebra um valor do ini em lista, aceitando vírgulas e quebras de linha."""
    itens: list[str] = []
    for parte in texto.replace("\n", ",").split(","):
        parte = parte.strip()
        if parte:
            itens.append(parte)
    return itens


@dataclass
class Config:
    """Configuração efetiva da execução."""

    raiz_disparos: Path
    pasta_retornos: Path
    pasta_processados: Path
    pasta_nao_identificados: Path
    pasta_backups: Path
    pasta_logs: Path

    backup: bool = True
    limiar_similaridade: float = 0.5
    buscar_todos_os_meses: bool = True
    padrao_pasta_mes: str = "{ano}.{mes}"
    extensoes_retorno: tuple[str, ...] = (".csv", ".txt")
    nivel_log: str = "INFO"

    tokens_ruido: frozenset[str] = TOKENS_RUIDO_PADRAO

    nomes_cpf: tuple[str, ...] = ("CPF",)
    nomes_disparo: tuple[str, ...] = ("DISPARO",)
    nomes_grupo: tuple[str, ...] = ("GRUPO",)
    nomes_idpessoa: tuple[str, ...] = ("PESSOAIDPESSOA", "IDPESSOA")

    texto_com_abordagem: str = "COM ABORDAGEM"
    texto_sem_abordagem: str = "SEM ABORDAGEM"
    texto_controle: str = "CONTROLE"
    valores_acao: frozenset[str] = frozenset({"ACAO"})
    valores_controle: frozenset[str] = frozenset({"CONTROLE"})

    caminho_config: Path | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def pastas_de_trabalho(self) -> tuple[Path, ...]:
        return (
            self.pasta_retornos,
            self.pasta_processados,
            self.pasta_nao_identificados,
            self.pasta_backups,
            self.pasta_logs,
        )

    def criar_pastas(self) -> None:
        """Cria as pastas de trabalho da automação, se faltarem."""
        for pasta in self.pastas_de_trabalho:
            os.makedirs(longo(pasta), exist_ok=True)

    def validar(self) -> None:
        """Garante que a raiz das bases CRM está acessível."""
        if not self.raiz_disparos.exists():
            raise ErroDeConfiguracao(
                f"A pasta das bases CRM não foi encontrada:\n  {self.raiz_disparos}\n"
                "Verifique se a unidade de rede está conectada e se o caminho em "
                f"[caminhos] raiz_disparos do {NOME_CONFIG} está correto."
            )
        if not self.raiz_disparos.is_dir():
            raise ErroDeConfiguracao(
                f"O caminho de raiz_disparos não é uma pasta:\n  {self.raiz_disparos}"
            )

    def pasta_do_mes(self, ano: int, mes: int) -> Path:
        """Caminho da pasta de mês (ex.: ``.../2026.11``)."""
        return self.raiz_disparos / self.padrao_pasta_mes.format(
            ano=f"{ano:04d}", mes=f"{mes:02d}"
        )


def _resolver(base: Path, valor: str) -> Path:
    caminho = Path(valor.strip().strip('"'))
    return caminho if caminho.is_absolute() else (base / caminho)


def localizar_config(explicito: str | Path | None = None) -> Path | None:
    """Descobre qual ``config.ini`` usar.

    Ordem: caminho passado por linha de comando, ``config.ini`` ao lado do
    executável, ``config.ini.exemplo`` (com aviso).
    """
    if explicito:
        caminho = Path(explicito).expanduser()
        if not caminho.exists():
            raise ErroDeConfiguracao(f"Arquivo de configuração não encontrado: {caminho}")
        return caminho
    base = pasta_da_aplicacao()
    for nome in (NOME_CONFIG, NOME_CONFIG_EXEMPLO):
        candidato = base / nome
        if candidato.exists():
            return candidato
    return None


def carregar(caminho: str | Path | None = None) -> Config:
    """Monta a :class:`Config` a partir do ini (ou só com os padrões).

    Caminhos relativos são resolvidos a partir da **pasta do próprio
    config.ini**, não da pasta do executável. É o que permite manter o
    executável na máquina do analista (o EDR da empresa apaga executáveis na
    unidade de rede) com as pastas de trabalho todas na rede, ao lado do
    config: basta apontar ``--config`` para o arquivo que está lá.
    """
    arquivo = localizar_config(caminho)
    # abspath (e não resolve) para preservar a letra da unidade mapeada: o
    # analista reconhece "V:\..." e não o caminho UNC do servidor.
    base = (
        Path(os.path.abspath(arquivo)).parent
        if arquivo is not None
        else pasta_da_aplicacao()
    )
    avisos: list[str] = []

    parser = configparser.ConfigParser(comment_prefixes=(";",), interpolation=None)
    if arquivo is not None:
        lido = parser.read(arquivo, encoding="utf-8")
        if not lido:
            parser.read(arquivo, encoding="cp1252")
        if arquivo.name == NOME_CONFIG_EXEMPLO:
            avisos.append(
                f"Usando {NOME_CONFIG_EXEMPLO} porque {NOME_CONFIG} não existe. "
                f"Copie-o como {NOME_CONFIG} e ajuste os caminhos."
            )
    else:
        avisos.append(
            f"Nenhum {NOME_CONFIG} encontrado em {base}; usando os valores padrão."
        )

    caminhos = parser["caminhos"] if parser.has_section("caminhos") else {}
    comportamento = parser["comportamento"] if parser.has_section("comportamento") else {}
    colunas = parser["colunas"] if parser.has_section("colunas") else {}
    textos = parser["textos"] if parser.has_section("textos") else {}
    nomes = parser["nomes"] if parser.has_section("nomes") else {}

    def texto(secao, chave: str, padrao: str) -> str:
        valor = secao.get(chave, padrao) if secao else padrao
        return (valor or padrao).strip()

    def booleano(chave: str, padrao: bool) -> bool:
        if not comportamento or chave not in comportamento:
            return padrao
        return normalizar_texto(comportamento[chave]) in {"TRUE", "1", "SIM", "S", "YES"}

    def decimal(chave: str, padrao: float) -> float:
        if not comportamento or chave not in comportamento:
            return padrao
        try:
            return float(str(comportamento[chave]).replace(",", "."))
        except ValueError:
            avisos.append(f"Valor inválido em [comportamento] {chave}; usando {padrao}.")
            return padrao

    def nomes_de_coluna(chave: str, padrao: str) -> tuple[str, ...]:
        itens = _lista(texto(colunas, chave, padrao))
        return tuple(dict.fromkeys(normalizar_cabecalho(i) for i in itens if i))

    def valores(chave: str, padrao: str) -> frozenset[str]:
        itens = _lista(texto(textos, chave, padrao))
        return frozenset(normalizar_texto(i) for i in itens if i)

    extensoes = tuple(
        ("." + e.lstrip(".")).lower()
        for e in _lista(texto(comportamento, "extensoes_retorno", ".csv, .txt"))
    )

    ruido = _lista(texto(nomes, "tokens_ruido", ""))
    tokens_ruido = (
        frozenset(normalizar_cabecalho(t) for t in ruido) if ruido else TOKENS_RUIDO_PADRAO
    )

    config = Config(
        raiz_disparos=_resolver(
            base, texto(caminhos, "raiz_disparos", RAIZ_DISPAROS_PADRAO)
        ),
        pasta_retornos=_resolver(base, texto(caminhos, "pasta_retornos", "retornos")),
        pasta_processados=_resolver(base, texto(caminhos, "pasta_processados", "processados")),
        pasta_nao_identificados=_resolver(
            base, texto(caminhos, "pasta_nao_identificados", "nao_identificados")
        ),
        pasta_backups=_resolver(base, texto(caminhos, "pasta_backups", "backups")),
        pasta_logs=_resolver(base, texto(caminhos, "pasta_logs", "logs")),
        backup=booleano("backup", True),
        limiar_similaridade=decimal("limiar_similaridade", 0.5),
        buscar_todos_os_meses=booleano("buscar_todos_os_meses", True),
        padrao_pasta_mes=texto(comportamento, "padrao_pasta_mes", "{ano}.{mes}"),
        extensoes_retorno=extensoes or (".csv",),
        nivel_log=normalizar_texto(texto(comportamento, "nivel_log", "INFO")) or "INFO",
        tokens_ruido=tokens_ruido,
        nomes_cpf=nomes_de_coluna("cpf", "CPF"),
        nomes_disparo=nomes_de_coluna("disparo", "DISPARO"),
        nomes_grupo=nomes_de_coluna("grupo", "GRUPO"),
        nomes_idpessoa=nomes_de_coluna("idpessoa", "PESSOA_IDPESSOA, IDPESSOA"),
        texto_com_abordagem=texto(textos, "com_abordagem", "COM ABORDAGEM"),
        texto_sem_abordagem=texto(textos, "sem_abordagem", "SEM ABORDAGEM"),
        texto_controle=texto(textos, "controle", "CONTROLE"),
        valores_acao=valores("valores_acao", "ACAO"),
        valores_controle=valores("valores_controle", "CONTROLE"),
        caminho_config=arquivo,
        avisos=avisos,
    )
    return config
