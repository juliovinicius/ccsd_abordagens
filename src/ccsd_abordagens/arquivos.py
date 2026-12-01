"""Operações de arquivo: caminhos longos, bloqueio, backup e arquivamento.

Duas particularidades do ambiente são tratadas aqui:

* **Caminho longo.** A raiz na rede já tem ~110 caracteres e os nomes das
  extrações passam de 95; somando ``processados\\AAAA-MM-DD_HH-MM-SS\\`` chega-se perto
  do limite histórico de 260 caracteres do Windows, que faz a operação falhar
  com "arquivo não encontrado". Toda operação de arquivo usa :func:`longo`,
  que aplica o prefixo de caminho estendido (``\\\\?\\``).
* **Base aberta no Excel.** As planilhas ficam numa unidade compartilhada e
  podem estar abertas por outro analista; o bloqueio é detectado antes de
  qualquer alteração.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

PREFIXO_LONGO = "\\\\?\\"


class ArquivoEmUso(Exception):
    """A base CRM está aberta no Excel (ou sem permissão de escrita)."""


def longo(caminho: Path | str) -> str:
    """Caminho em forma estendida, livre do limite de 260 caracteres.

    Fora do Windows (ou se o prefixo já estiver presente) devolve o caminho
    como está.
    """
    texto = os.fspath(caminho)
    if sys.platform != "win32" or texto.startswith(PREFIXO_LONGO):
        return texto
    absoluto = os.path.abspath(texto)
    if absoluto.startswith("\\\\"):  # caminho UNC: \\servidor\share\...
        return PREFIXO_LONGO + "UNC" + absoluto[1:]
    return PREFIXO_LONGO + absoluto


def existe(caminho: Path | str) -> bool:
    """``Path.exists`` seguro para caminhos longos."""
    return os.path.exists(longo(caminho))


def listar_arquivos(pasta: Path, recursivo: bool = False) -> list[Path]:
    """Lista arquivos de uma pasta sem sofrer com o limite de 260 caracteres.

    ``Path.glob``/``Path.is_file`` chamam ``stat`` no caminho completo e, acima
    do limite, devolvem ``False`` em silêncio — o arquivo simplesmente não
    apareceria. ``os.scandir`` classifica cada entrada pelos dados do próprio
    diretório, sem esse problema.
    """
    encontrados: list[Path] = []
    pendentes = [pasta]
    while pendentes:
        atual = pendentes.pop()
        try:
            with os.scandir(longo(atual)) as entradas:
                for entrada in entradas:
                    caminho = atual / entrada.name
                    try:
                        if entrada.is_dir():
                            if recursivo:
                                pendentes.append(caminho)
                        elif entrada.is_file():
                            encontrados.append(caminho)
                    except OSError:
                        continue
        except OSError:
            continue
    return encontrados


def listar_pastas(pasta: Path) -> list[Path]:
    """Subpastas diretas de ``pasta`` (lista vazia se ela não existir)."""
    try:
        with os.scandir(longo(pasta)) as entradas:
            return [pasta / e.name for e in entradas if e.is_dir()]
    except OSError:
        return []


def arquivo_de_bloqueio(caminho: Path) -> Path:
    """Caminho do arquivo ``~$nome.xlsx`` que o Excel cria ao abrir a planilha."""
    return caminho.parent / f"~${caminho.name}"


def em_uso(caminho: Path) -> tuple[bool, str]:
    """Verifica se a planilha pode ser gravada agora.

    Devolve ``(True, motivo)`` quando não pode. Dois sinais são checados: o
    arquivo de bloqueio do Excel e a abertura real em modo de escrita.
    """
    bloqueio = arquivo_de_bloqueio(caminho)
    if existe(bloqueio):
        return True, f"aberto no Excel (arquivo de bloqueio {bloqueio.name} presente)"
    try:
        with open(longo(caminho), "r+b"):
            pass
    except PermissionError:
        return True, "sem permissão de escrita ou aberto por outro programa"
    except OSError as erro:
        return True, f"não foi possível abrir para escrita ({erro})"
    return False, ""


def garantir_gravavel(caminho: Path) -> None:
    """Levanta :class:`ArquivoEmUso` se a planilha não puder ser gravada."""
    bloqueado, motivo = em_uso(caminho)
    if bloqueado:
        raise ArquivoEmUso(motivo)


def substituir(origem: Path, destino: Path, tentativas: int = 4, espera: float = 0.4) -> None:
    """Troca ``destino`` por ``origem`` de forma atômica, com retentativas.

    Em unidade de rede e com antivírus, o arquivo recém-gravado pode ficar
    alguns instantes com um handle aberto por outro processo, o que faz o
    ``os.replace`` falhar por permissão. Na última tentativa o erro é
    propagado, e aí o original continua intacto.
    """
    alvo_origem, alvo_destino = longo(origem), longo(destino)
    for tentativa in range(1, tentativas + 1):
        try:
            os.replace(alvo_origem, alvo_destino)
            return
        except PermissionError:
            if tentativa == tentativas:
                raise
            time.sleep(espera * tentativa)


def _destino_sem_colisao(pasta: Path, nome: str) -> Path:
    """Caminho em ``pasta`` para ``nome``, com sufixo ``_1``, ``_2``... se ocupado."""
    destino = pasta / nome
    if not existe(destino):
        return destino
    radical, extensao = Path(nome).stem, Path(nome).suffix
    for sufixo in range(1, 1000):
        candidato = pasta / f"{radical}_{sufixo}{extensao}"
        if not existe(candidato):
            return candidato
    raise OSError(f"Não foi possível achar um nome livre para {nome} em {pasta}")


def _mover(origem: Path, destino: Path) -> Path:
    """Move tratando caminho longo (``shutil.move`` com os dois lados estendidos)."""
    shutil.move(longo(origem), longo(destino))
    return destino


def pasta_da_execucao(raiz: Path, momento: datetime | None = None) -> Path:
    """Subpasta ``AAAA-MM-DD_HH-MM-SS`` que identifica uma execução.

    A hora entra no nome porque o script é rodado mais de uma vez no mesmo dia
    (um disparo sai de manhã, outro à tarde; ou uma execução é refeita depois
    de um ajuste). Com só a data, tudo se misturava numa pasta e dois retornos
    de nome igual viravam ``arquivo`` e ``arquivo_1``, sem dizer de qual rodada
    cada um era.

    O ``momento`` deve ser o início da execução, o mesmo para todos os
    arquivos da rodada — e não ``now()`` a cada arquivo, que espalharia os
    retornos de uma única execução por pastas com segundos diferentes.
    """
    momento = momento or datetime.now()
    return raiz / momento.strftime("%Y-%m-%d_%H-%M-%S")


def fazer_backup(caminho: Path, pasta_backups: Path, momento: datetime | None = None) -> Path:
    """Copia a base CRM para a pasta da execução em ``backups`` antes de alterá-la."""
    destino_pasta = pasta_da_execucao(pasta_backups, momento)
    os.makedirs(longo(destino_pasta), exist_ok=True)
    destino = _destino_sem_colisao(destino_pasta, caminho.name)
    shutil.copy2(longo(caminho), longo(destino))
    return destino


def arquivar_retorno(caminho: Path, pasta_destino: Path, momento: datetime | None = None) -> Path:
    """Move um retorno já consumido para a pasta da execução em ``processados``."""
    destino_pasta = pasta_da_execucao(pasta_destino, momento)
    os.makedirs(longo(destino_pasta), exist_ok=True)
    return _mover(caminho, _destino_sem_colisao(destino_pasta, caminho.name))


def mover_para(caminho: Path, pasta_destino: Path) -> Path:
    """Move um arquivo para a pasta indicada (sem subpasta por data)."""
    os.makedirs(longo(pasta_destino), exist_ok=True)
    return _mover(caminho, _destino_sem_colisao(pasta_destino, caminho.name))
