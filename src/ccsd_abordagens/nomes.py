"""Normalização de textos, CPFs e nomes de arquivo.

O pareamento entre um arquivo de retorno e a base CRM correspondente é feito
pelo nome do arquivo. Os dois nomes descrevem o mesmo disparo, mas com ordem,
separadores e ruídos diferentes::

    retorno: EXTRACAO_7c1e4d75cf28a0cd859f78ed_DISPAROSF-FINPAY-ATIVACAO-02-20261130_CA_30_11_2026_15_15_22
    base:    20261130_DISPARO_ATIVACAO_FINPAY_02

Deste módulo sai, para cada nome, uma :class:`Assinatura`: a data da campanha
mais o conjunto de tokens que realmente identificam o disparo
(``{FINPAY, ATIVACAO, 2}`` nos dois casos acima).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

#: Tokens descartados por padrão (o config.ini pode substituir a lista).
TOKENS_RUIDO_PADRAO = frozenset(
    {
        # prefixos da exportacao
        "EXTRACAO",
        "EXTRACTION",
        "EXPORTACAO",
        "EXPORTAO",
        "PUBLICO",
        "PBLICO",
        "DE",
        # boilerplate do nome do disparo
        "DISPARO",
        "DISPAROS",
        "DISPAROSF",
        "SF",
        "CAMPAIGN",
        "CAMPANHA",
        "CAMP",
        "CA",
        "RETORNO",
        "ABORDAGEM",
        "FINAL",
        # canais (aparecem no retorno, nunca na base CRM)
        "SMS",
        "SM",
        "EMK",
        "EMAIL",
        "PUSH",
        "WPP",
        "WHATSAPP",
    }
)

#: Timestamp de exportação no fim do nome: _30_11_2026_15_15_22
_RE_TIMESTAMP_FINAL = re.compile(
    r"[-_.](?P<dia>\d{2})[-_.](?P<mes>\d{2})[-_.](?P<ano>\d{4})(?:[-_.]\d{1,2}){2,3}$"
)
_RE_SEPARADORES = re.compile(r"[^0-9A-Z]+")
_RE_SO_DIGITOS = re.compile(r"\D+")


def normalizar_texto(valor: object) -> str:
    """Devolve ``valor`` em maiúsculas, sem acentos e sem espaços nas bordas."""
    if valor is None:
        return ""
    texto = str(valor).strip()
    if not texto:
        return ""
    decomposto = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.upper()


def normalizar_cabecalho(valor: object) -> str:
    """Normaliza um nome de coluna: sem acento, sem espaço/pontuação, maiúsculo."""
    return _RE_SEPARADORES.sub("", normalizar_texto(valor))


def normalizar_cpf(valor: object) -> str | None:
    """Converte qualquer representação de CPF para 11 dígitos.

    Trata máscara (``123.456.789-09``), zeros à esquerda perdidos pelo Excel
    (CPF guardado como número) e notação científica. Devolve ``None`` quando o
    valor não é aproveitável.
    """
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, float):
        if valor != valor or valor in (float("inf"), float("-inf")):  # NaN / inf
            return None
        if valor.is_integer():
            valor = int(valor)
    if isinstance(valor, int):
        valor = str(valor)
    digitos = _RE_SO_DIGITOS.sub("", str(valor))
    if not digitos or len(digitos) > 11:
        return None
    digitos = digitos.zfill(11)
    if digitos == "00000000000":
        return None
    return digitos


def formatar_cpf(cpf: str) -> str:
    """``12345678909`` -> ``123.456.789-09`` (apenas para exibição)."""
    if len(cpf) != 11:
        return cpf
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


def _eh_data_truncada(token: str) -> bool:
    """True para restos de data cortada pelo truncamento do nome (``202``, ``20261``).

    A plataforma corta o nome do disparo em 40 caracteres, o que às vezes
    engole parte da data: ``...-RENTABILIZACAO-01-20261``. O pedaço que sobra
    não identifica nada e atrapalharia a comparação.
    """
    return 3 <= len(token) <= 7 and token.isdigit() and token.startswith("20")


def _eh_hash(token: str) -> bool:
    """True para identificadores hexadecimais longos (ex.: id da extração)."""
    return len(token) >= 16 and all(c in "0123456789ABCDEF" for c in token)


def _normalizar_token_numerico(token: str) -> str:
    """``02`` e ``2`` passam a ser o mesmo token."""
    if token.isdigit():
        return token.lstrip("0") or "0"
    return token


def _data_de_token(token: str) -> date | None:
    """Interpreta um token de 8 dígitos como AAAAMMDD (ou DDMMAAAA)."""
    if len(token) != 8 or not token.isdigit():
        return None
    candidatos = (
        (token[0:4], token[4:6], token[6:8]),
        (token[4:8], token[2:4], token[0:2]),
    )
    for ano, mes, dia in candidatos:
        try:
            return date(int(ano), int(mes), int(dia))
        except ValueError:
            continue
    return None


def _parear_token(token: str, candidatos: set[str]) -> tuple[str | None, float]:
    """Melhor correspondência de ``token`` entre ``candidatos``, com nota de 0 a 1.

    A plataforma e o analista escrevem o mesmo disparo de formas diferentes:
    ``ME`` x ``MERCASUL`` (abreviação), ``BASE PRE APROVADA`` x
    ``BASEPREAPROVADO`` (junção e flexão). Comparar token a token só por
    igualdade perderia esses casos.
    """
    melhor: tuple[str | None, float] = (None, 0.0)
    for candidato in candidatos:
        if token == candidato:
            return candidato, 1.0
        menor, maior = sorted((token, candidato), key=len)
        if len(menor) >= 2 and maior.startswith(menor):
            nota = 0.9
        elif len(menor) >= 3 and menor in maior:
            nota = 0.8
        else:
            nota = SequenceMatcher(None, token, candidato).ratio()
            if nota < 0.85:
                nota = 0.0
        if nota > melhor[1]:
            melhor = (candidato, nota)
    return melhor


def similaridade_tokens(retorno: frozenset[str], base: frozenset[str]) -> float:
    """Semelhança entre dois conjuntos de tokens, de 0 a 1.

    Mede principalmente **quanto do retorno a base explica** (peso 0.8), com um
    peso menor (0.2) para o quanto da base foi usado — o nome da base costuma
    ter tokens a mais, e isso não deve derrubar a nota.
    """
    if not retorno or not base:
        return 0.0
    disponiveis = set(base)
    total = 0.0
    for token in sorted(retorno, key=len, reverse=True):
        candidato, nota = _parear_token(token, disponiveis)
        if candidato is not None and nota > 0:
            disponiveis.discard(candidato)
            total += nota
    return 0.8 * (total / len(retorno)) + 0.2 * (total / len(base))


@dataclass(frozen=True)
class Assinatura:
    """Identidade de um disparo extraída do nome de um arquivo."""

    caminho: Path
    data: date | None
    """Data da campanha (token AAAAMMDD) ou, na falta dele, a da exportação."""
    tokens: frozenset[str]
    """Tokens que identificam o disparo, já sem ruído e sem data."""
    data_exportacao: date | None = None
    data_presumida: bool = False
    """True quando a data veio do timestamp de exportação, não do nome."""
    tokens_descartados: tuple[str, ...] = field(default=())

    @property
    def nome(self) -> str:
        return self.caminho.name

    @property
    def rotulo(self) -> str:
        """Texto curto para log/console: ``20261130 | ATIVACAO+FINPAY+2``."""
        data = self.data.strftime("%Y%m%d") if self.data else "sem data"
        tokens = "+".join(sorted(self.tokens)) or "(sem tokens)"
        return f"{data} | {tokens}"


def analisar(
    caminho: str | Path,
    tokens_ruido: frozenset[str] | set[str] | None = None,
) -> Assinatura:
    """Extrai a :class:`Assinatura` do nome de um arquivo (retorno ou base CRM)."""
    caminho = Path(caminho)
    ruido = frozenset(tokens_ruido) if tokens_ruido else TOKENS_RUIDO_PADRAO
    bruto = normalizar_texto(caminho.stem)

    data_exportacao = None
    casamento = _RE_TIMESTAMP_FINAL.search(bruto)
    if casamento:
        try:
            data_exportacao = date(
                int(casamento.group("ano")),
                int(casamento.group("mes")),
                int(casamento.group("dia")),
            )
        except ValueError:
            data_exportacao = None
        bruto = bruto[: casamento.start()]

    brutos = [t for t in _RE_SEPARADORES.split(bruto) if t]

    data_campanha: date | None = None
    tokens: list[str] = []
    descartados: list[str] = []
    for token in brutos:
        if data_campanha is None:
            possivel = _data_de_token(token)
            if possivel is not None:
                data_campanha = possivel
                descartados.append(token)
                continue
        if token in ruido or _eh_hash(token) or _eh_data_truncada(token):
            descartados.append(token)
            continue
        tokens.append(_normalizar_token_numerico(token))

    return Assinatura(
        caminho=caminho,
        data=data_campanha or data_exportacao,
        tokens=frozenset(tokens),
        data_exportacao=data_exportacao,
        data_presumida=data_campanha is None,
        tokens_descartados=tuple(descartados),
    )


def tokens_de_pasta(
    caminho: Path,
    tokens_ruido: frozenset[str] | set[str] | None = None,
) -> frozenset[str]:
    """Tokens do nome da pasta do arquivo (sinal auxiliar de pareamento)."""
    ruido = frozenset(tokens_ruido) if tokens_ruido else TOKENS_RUIDO_PADRAO
    bruto = normalizar_texto(caminho.parent.name)
    return frozenset(
        _normalizar_token_numerico(t)
        for t in _RE_SEPARADORES.split(bruto)
        if t and t not in ruido and not _eh_hash(t) and _data_de_token(t) is None
    )
