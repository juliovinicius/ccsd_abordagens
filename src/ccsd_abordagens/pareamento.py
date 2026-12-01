"""Cruzamento retorno x base CRM pelo nome do arquivo.

Cada retorno tem uma :class:`~ccsd_abordagens.nomes.Assinatura` (data + tokens
do disparo). As bases candidatas são as planilhas da pasta do mês daquela data.
Quando a data e o conjunto de tokens coincidem, o par é automático; nos demais
casos o módulo devolve os candidatos ranqueados para o analista escolher.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from .arquivos import listar_pastas, longo
from .config import Config
from .crm import listar_bases
from .nomes import Assinatura, analisar, similaridade_tokens, tokens_de_pasta

PESO_TOKENS = 0.7
PESO_DATA = 0.2
PESO_PASTA = 0.1


@dataclass
class Candidata:
    """Uma base CRM possível para um retorno, com sua nota."""

    assinatura: Assinatura
    nota: float
    exata: bool
    data_igual: bool
    tokens_em_comum: frozenset[str]
    tokens_so_no_retorno: frozenset[str]
    tokens_so_na_base: frozenset[str]

    @property
    def caminho(self) -> Path:
        return self.assinatura.caminho

    @property
    def diferenca(self) -> str:
        """Texto curto explicando por que não é um par exato."""
        partes: list[str] = []
        if not self.data_igual:
            partes.append("data diferente")
        if self.tokens_so_no_retorno:
            partes.append("só no retorno: " + "+".join(sorted(self.tokens_so_no_retorno)))
        if self.tokens_so_na_base:
            partes.append("só na base: " + "+".join(sorted(self.tokens_so_na_base)))
        return "; ".join(partes) or "idêntico"


@dataclass
class Pareamento:
    """Resultado da busca da base CRM de um retorno."""

    assinatura: Assinatura
    candidatas: list[Candidata] = field(default_factory=list)
    pastas_pesquisadas: tuple[Path, ...] = field(default=())
    total_bases: int = 0
    restrito_por_data: bool = False
    """True quando as candidatas vieram só das bases com a mesma data do retorno."""

    @property
    def exatas(self) -> list[Candidata]:
        return [c for c in self.candidatas if c.exata]

    @property
    def automatico(self) -> Candidata | None:
        """Par resolvido sem intervenção: exatamente uma candidata exata."""
        exatas = self.exatas
        return exatas[0] if len(exatas) == 1 else None

    @property
    def ambiguo(self) -> bool:
        return len(self.exatas) > 1


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    uniao = a | b
    if not uniao:
        return 0.0
    return len(a & b) / len(uniao)


def pontuar(
    retorno: Assinatura,
    base: Assinatura,
    tokens_ruido=None,
    data_confiavel: bool = True,
) -> Candidata:
    """Calcula a nota de uma base candidata para um retorno.

    Com ``data_confiavel=False`` a igualdade de data deixa de ser exigida para
    o par exato: é o caso do nome truncado pela plataforma, em que a data vem
    do timestamp de exportação e pode ser de outro dia (ou de outro mês) que a
    do disparo.
    """
    data_igual = retorno.data is not None and retorno.data == base.data
    semelhanca = max(
        _jaccard(retorno.tokens, base.tokens),
        similaridade_tokens(retorno.tokens, base.tokens),
    )

    pasta = tokens_de_pasta(base.caminho, tokens_ruido)
    if retorno.tokens and pasta:
        afinidade_pasta = len(retorno.tokens & pasta) / len(retorno.tokens)
    else:
        afinidade_pasta = 0.0

    nota = (
        PESO_TOKENS * semelhanca
        + PESO_DATA * (1.0 if data_igual else 0.0)
        + PESO_PASTA * afinidade_pasta
    )
    return Candidata(
        assinatura=base,
        nota=round(nota, 4),
        exata=bool(
            retorno.tokens
            and retorno.tokens == base.tokens
            and (data_igual or not data_confiavel)
        ),
        data_igual=data_igual,
        tokens_em_comum=retorno.tokens & base.tokens,
        tokens_so_no_retorno=retorno.tokens - base.tokens,
        tokens_so_na_base=base.tokens - retorno.tokens,
    )


def pastas_de_mes(config: Config) -> list[Path]:
    """Todas as pastas de mês existentes sob a raiz dos disparos."""
    pastas = [
        caminho
        for caminho in listar_pastas(config.raiz_disparos)
        if _parece_pasta_de_mes(caminho.name, config)
    ]
    return sorted(pastas, key=lambda c: c.name, reverse=True)


def _parece_pasta_de_mes(nome: str, config: Config) -> bool:
    """Confere se ``nome`` casa com o padrão configurado (ex.: ``2026.11``)."""
    return _regex_pasta_de_mes(config.padrao_pasta_mes).fullmatch(nome.strip()) is not None


@lru_cache(maxsize=8)
def _regex_pasta_de_mes(padrao: str) -> re.Pattern[str]:
    """Transforma ``{ano}.{mes}`` na expressão regular equivalente."""
    marcador_ano, marcador_mes = "\x00ANO\x00", "\x00MES\x00"
    molde = padrao.replace("{ano}", marcador_ano).replace("{mes}", marcador_mes)
    molde = re.escape(molde)
    molde = molde.replace(re.escape(marcador_ano), r"(?:19|20|21)\d{2}")
    molde = molde.replace(re.escape(marcador_mes), r"(?:0[1-9]|1[0-2])")
    return re.compile(molde)


def _estagios_de_busca(assinatura: Assinatura, config: Config) -> list[list[Path]]:
    """Pastas de mês a consultar, em ordem crescente de abrangência.

    Varrer uma pasta de mês na rede custa segundos (são ~200 planilhas), então
    cada estágio só é consultado se o anterior não resolveu:

    1. o mês da data do retorno;
    2. o mês anterior, quando a data foi presumida pelo timestamp de
       exportação (nome truncado pela plataforma) — um retorno exportado em
       01/12 pode ser de uma base de 30/11;
    3. todas as pastas de mês, como último recurso.
    """
    estagios: list[list[Path]] = []
    data = assinatura.data
    if data is not None:
        do_mes = config.pasta_do_mes(data.year, data.month)
        if os.path.isdir(longo(do_mes)):
            estagios.append([do_mes])
        if assinatura.data_presumida:
            anterior = date(data.year, data.month, 1) - timedelta(days=1)
            pasta_anterior = config.pasta_do_mes(anterior.year, anterior.month)
            if os.path.isdir(longo(pasta_anterior)):
                estagios.append([pasta_anterior])
    if config.buscar_todos_os_meses:
        todas_as_pastas = [p for p in pastas_de_mes(config)]
        if todas_as_pastas:
            estagios.append(todas_as_pastas)
    return estagios


def _assinaturas_das_bases(
    pasta: Path,
    config: Config,
    cache_bases: dict[Path, list[Assinatura]] | None,
) -> list[Assinatura]:
    if cache_bases is not None and pasta in cache_bases:
        return cache_bases[pasta]
    analisadas = [analisar(c, config.tokens_ruido) for c in listar_bases(pasta)]
    if cache_bases is not None:
        cache_bases[pasta] = analisadas
    return analisadas


def procurar(
    caminho_retorno: str | Path,
    config: Config,
    cache_bases: dict[Path, list[Assinatura]] | None = None,
) -> Pareamento:
    """Procura as bases CRM candidatas para um arquivo de retorno."""
    assinatura = analisar(caminho_retorno, config.tokens_ruido)

    def aproveitaveis(lista: list[Candidata]) -> list[Candidata]:
        return [c for c in lista if c.exata or c.nota >= config.limiar_similaridade]

    bases: list[Assinatura] = []
    vistas: set[Path] = set()
    pesquisadas: list[Path] = []
    candidatas: list[Candidata] = []
    restrito_por_data = False

    for estagio in _estagios_de_busca(assinatura, config):
        novidade = False
        for pasta in estagio:
            if pasta in vistas:
                continue
            vistas.add(pasta)
            pesquisadas.append(pasta)
            bases.extend(_assinaturas_das_bases(pasta, config, cache_bases))
            novidade = True
        if not novidade:
            continue

        todas = [pontuar(assinatura, base, config.tokens_ruido) for base in bases]
        # A data é o sinal mais confiável: base e retorno do mesmo disparo a
        # compartilham. Só se nenhuma base da data servir é que se olha as outras.
        candidatas = aproveitaveis([c for c in todas if c.data_igual])
        restrito_por_data = bool(candidatas)
        if not candidatas:
            if assinatura.data_presumida:
                # Nome truncado: a data é a da exportação, não a do disparo.
                todas = [
                    pontuar(assinatura, base, config.tokens_ruido, data_confiavel=False)
                    for base in bases
                ]
            candidatas = aproveitaveis(todas)
        if candidatas:
            break

    candidatas.sort(key=lambda c: (c.exata, c.nota), reverse=True)

    return Pareamento(
        assinatura=assinatura,
        candidatas=candidatas,
        pastas_pesquisadas=tuple(pesquisadas),
        total_bases=len(bases),
        restrito_por_data=restrito_por_data,
    )
