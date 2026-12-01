"""Log de execução e histórico de auditoria.

Dois registros são mantidos na pasta ``logs``:

* ``abordagens_AAAA-MM-DD.log`` — log técnico do dia, uma linha por evento,
  identificado pelo ``run_id`` da execução, usuário e máquina;
* ``historico.csv`` — uma linha por base CRM processada, para conferência de
  volumes e auditoria sem abrir o log de texto.
"""

from __future__ import annotations

import csv
import getpass
import logging
import os
import platform
import socket
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .arquivos import longo

NOME_LOGGER = "ccsd_abordagens"
ARQUIVO_HISTORICO = "historico.csv"

COLUNAS_HISTORICO = (
    "run_id",
    "data_hora",
    "usuario",
    "maquina",
    "arquivo_retorno",
    "arquivo_crm",
    "caminho_crm",
    "cpfs_no_retorno",
    "linhas",
    "com_abordagem",
    "sem_abordagem",
    "controle",
    "inconsistencias",
    "status",
    "observacao",
)


def _usuario() -> str:
    try:
        return getpass.getuser()
    except Exception:  # pragma: no cover - ambiente sem usuário definido
        return os.environ.get("USERNAME", "desconhecido")


def _maquina() -> str:
    try:
        return platform.node() or socket.gethostname()
    except Exception:  # pragma: no cover
        return "desconhecida"


@dataclass
class Execucao:
    """Identificação da execução corrente, usada em todos os registros."""

    run_id: str
    usuario: str
    maquina: str
    inicio: datetime
    arquivo_log: Path
    arquivo_historico: Path
    pendentes: list[dict] = field(default_factory=list)
    """Linhas de histórico ainda não gravadas (ver :func:`gravar_historico`)."""


def iniciar(pasta_logs: Path, nivel: str = "INFO") -> tuple[logging.Logger, Execucao]:
    """Configura o logger da aplicação e devolve os dados da execução."""
    os.makedirs(longo(pasta_logs), exist_ok=True)
    agora = datetime.now()
    arquivo_log = pasta_logs / f"abordagens_{agora:%Y-%m-%d}.log"

    execucao = Execucao(
        run_id=uuid.uuid4().hex[:8],
        usuario=_usuario(),
        maquina=_maquina(),
        inicio=agora,
        arquivo_log=arquivo_log,
        arquivo_historico=pasta_logs / ARQUIVO_HISTORICO,
    )

    logger = logging.getLogger(NOME_LOGGER)
    logger.handlers.clear()
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    manipulador = logging.FileHandler(longo(arquivo_log), encoding="utf-8")
    manipulador.setLevel(getattr(logging, nivel.upper(), logging.INFO))
    manipulador.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | run=%(run_id)s | %(usuario)s@%(maquina)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    manipulador.addFilter(_FiltroExecucao(execucao))
    logger.addHandler(manipulador)

    logger.info(
        "=== Início da execução | versão=%s | log=%s",
        _versao(),
        arquivo_log,
    )
    return logger, execucao


def _versao() -> str:
    from . import __version__

    return __version__


class _FiltroExecucao(logging.Filter):
    """Injeta run_id/usuário/máquina em todos os registros."""

    def __init__(self, execucao: Execucao) -> None:
        super().__init__()
        self._execucao = execucao

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self._execucao.run_id
        record.usuario = self._execucao.usuario
        record.maquina = self._execucao.maquina
        return True


def obter_logger() -> logging.Logger:
    """Logger da aplicação (já configurado por :func:`iniciar`)."""
    return logging.getLogger(NOME_LOGGER)


def registrar_historico(execucao: Execucao, **campos: object) -> None:
    """Enfileira uma linha do histórico; a gravação é feita em lote.

    Abrir o CSV na rede uma vez por linha custava segundos por base. As linhas
    ficam na memória e :func:`gravar_historico` as escreve de uma só vez.
    """
    linha = {
        "run_id": execucao.run_id,
        "data_hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "usuario": execucao.usuario,
        "maquina": execucao.maquina,
    }
    linha.update({chave: campos.get(chave, "") for chave in COLUNAS_HISTORICO if chave not in linha})
    execucao.pendentes.append(linha)


def gravar_historico(execucao: Execucao) -> None:
    """Grava de uma vez todas as linhas enfileiradas no ``historico.csv``."""
    if not execucao.pendentes:
        return
    arquivo = execucao.arquivo_historico
    linhas, execucao.pendentes = execucao.pendentes, []
    novo = not os.path.exists(longo(arquivo))
    try:
        os.makedirs(longo(arquivo.parent), exist_ok=True)
        with open(longo(arquivo), "a", encoding="utf-8-sig", newline="") as fluxo:
            escritor = csv.DictWriter(
                fluxo, fieldnames=COLUNAS_HISTORICO, delimiter=";", extrasaction="ignore"
            )
            if novo:
                escritor.writeheader()
            escritor.writerows(linhas)
    except OSError as erro:
        obter_logger().warning("Não foi possível gravar o histórico (%s): %s", arquivo, erro)


def encerrar(logger: logging.Logger, execucao: Execucao, codigo: int) -> None:
    """Grava o histórico pendente e fecha o log, com duração e código de saída."""
    gravar_historico(execucao)
    duracao = (datetime.now() - execucao.inicio).total_seconds()
    logger.info("=== Fim da execução | código=%s | duração=%.1fs", codigo, duracao)
    for manipulador in list(logger.handlers):
        manipulador.flush()
        manipulador.close()
        logger.removeHandler(manipulador)
