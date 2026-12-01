"""Orquestração da automação e interface de console.

Fluxo de uma execução:

1. lê o ``config.ini`` e prepara as pastas de trabalho e o log;
2. lista os arquivos de retorno em ``retornos\\``;
3. acha a base CRM de cada retorno pelo nome (perguntando quando houver dúvida);
4. calcula o preenchimento e mostra o resumo;
5. pede confirmação, grava as bases e move os retornos para ``processados\\``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, arquivos, config as configuracao, crm, log, pareamento, retorno
from .config import Config, ErroDeConfiguracao
from .pareamento import Candidata, Pareamento
from .retorno import ErroDeRetorno, Retorno

CODIGO_OK = 0
CODIGO_COM_PENDENCIAS = 1
CODIGO_ERRO_GRAVACAO = 2
CODIGO_ERRO_CONFIG = 3
CODIGO_CANCELADO = 130

LARGURA = 78

#: Situações possíveis de um arquivo de retorno nesta execução.
STATUS_SEM_PAR = "SEM_PAR"
STATUS_PULADO = "PULADO"
STATUS_NAO_IDENTIFICADO = "NAO_IDENTIFICADO"
STATUS_RETORNO_INVALIDO = "RETORNO_INVALIDO"
STATUS_RETORNO_VAZIO = "RETORNO_VAZIO"
STATUS_BASE_EM_CONFLITO = "BASE_EM_CONFLITO"


# --------------------------------------------------------------------------- #
# Console
# --------------------------------------------------------------------------- #
def _ajustar_console() -> None:
    """Evita quebra por acentuação no console do Windows."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):  # pragma: no cover
            pass


def _linha(caractere: str = "-") -> str:
    return caractere * LARGURA


def _numero(valor: int) -> str:
    """Formata milhares no padrão brasileiro (1.234)."""
    return f"{valor:,}".replace(",", ".")


def _titulo(texto: str) -> None:
    print()
    print(_linha("="))
    print(f" {texto}")
    print(_linha("="))


def _perguntar(
    mensagem: str, opcoes: tuple[str, ...], padrao: str | None = None
) -> str:
    """Lê uma opção do analista; devolve a opção em maiúsculas.

    Com ``padrao``, apertar Enter escolhe essa opção — para a pergunta de
    gravar não há padrão, e a resposta tem de ser digitada.
    """
    aceitas = {o.upper() for o in opcoes}
    while True:
        try:
            resposta = input(mensagem).strip().upper()
        except EOFError:
            return padrao or ""
        if not resposta and padrao is not None:
            return padrao
        if resposta in aceitas:
            return resposta
        print(f"  Opção inválida. Esperado: {', '.join(opcoes)}")


# --------------------------------------------------------------------------- #
# Estado de cada retorno processado
# --------------------------------------------------------------------------- #
@dataclass
class Item:
    """Um arquivo de retorno e o que aconteceu com ele nesta execução."""

    caminho: Path
    dados: Retorno | None = None
    par: Pareamento | None = None
    escolhida: Candidata | None = None
    preparo: crm.Preparo | None = None
    status: str = ""
    observacao: str = ""
    acao_arquivo: str = ""
    registrado: bool = False

    @property
    def nome(self) -> str:
        return self.caminho.name

    @property
    def base(self) -> Path | None:
        return self.escolhida.caminho if self.escolhida else None


@dataclass
class Resultado:
    """Totais da execução, usados no relatório final e no código de saída."""

    itens: list[Item] = field(default_factory=list)
    gravadas: int = 0
    puladas: int = 0
    erros: int = 0
    cancelado: bool = False


# --------------------------------------------------------------------------- #
# Etapas
# --------------------------------------------------------------------------- #
def _resolver_par(item: Item, cfg: Config, interativo: bool, logger) -> None:
    """Define a base CRM do retorno, perguntando ao analista se necessário."""
    par = item.par
    assert par is not None

    automatico = par.automatico
    if automatico is not None:
        item.escolhida = automatico
        logger.info(
            "Par automático | retorno=%s | base=%s | nota=%.2f",
            item.nome,
            automatico.caminho,
            automatico.nota,
        )
        return

    motivo = (
        "mais de uma base com a mesma assinatura"
        if par.ambiguo
        else ("nenhuma base parecida encontrada" if not par.candidatas else "nenhum par exato")
    )
    logger.warning(
        "Par não resolvido automaticamente | retorno=%s | assinatura=%s | motivo=%s | "
        "bases analisadas=%d | pastas=%s",
        item.nome,
        par.assinatura.rotulo,
        motivo,
        par.total_bases,
        [str(p) for p in par.pastas_pesquisadas],
    )

    if not interativo:
        item.status = STATUS_SEM_PAR
        item.observacao = f"{motivo} (execução sem confirmação: retorno mantido)"
        return

    print()
    print(_linha())
    print(f" Retorno sem par automático: {item.nome}")
    print(f"   Assinatura lida ...: {par.assinatura.rotulo}")
    print(f"   Motivo ............: {motivo}")
    if par.pastas_pesquisadas:
        print(f"   Pastas pesquisadas : {', '.join(p.name for p in par.pastas_pesquisadas)}")
    print(f"   Bases analisadas ..: {_numero(par.total_bases)}")

    opcoes = ["P", "N"]
    if par.candidatas:
        print("   Candidatas:")
        for indice, candidata in enumerate(par.candidatas[:9], start=1):
            opcoes.append(str(indice))
            relativo = _caminho_curto(candidata.caminho, cfg.raiz_disparos)
            print(f"     {indice}) nota {candidata.nota:.2f}  {relativo}")
            print(f"        {candidata.diferenca}")
    else:
        print("   Nenhuma base com semelhança suficiente foi encontrada.")

    print("     P) pular (mantém o retorno na pasta de entrada)")
    print("     N) mover o retorno para a pasta nao_identificados")
    escolha = _perguntar(
        f"   Escolha [{'/'.join(opcoes)}] (Enter = pular): ", tuple(opcoes), padrao="P"
    )

    if escolha == "P" or escolha == "":
        item.status = STATUS_PULADO
        item.observacao = "pulado pelo analista"
        logger.info("Retorno pulado pelo analista | %s", item.nome)
    elif escolha == "N":
        item.status = STATUS_NAO_IDENTIFICADO
        item.observacao = "enviado para nao_identificados pelo analista"
    else:
        item.escolhida = par.candidatas[int(escolha) - 1]
        logger.info(
            "Par escolhido manualmente | retorno=%s | base=%s | nota=%.2f",
            item.nome,
            item.escolhida.caminho,
            item.escolhida.nota,
        )


def _caminho_curto(caminho: Path, raiz: Path) -> str:
    """Caminho relativo à raiz dos disparos, para não poluir o console."""
    try:
        return str(caminho.relative_to(raiz))
    except ValueError:
        return str(caminho)


def _mostrar_resumo(itens: list[Item], cfg: Config) -> None:
    """Imprime a tabela de pré-visualização antes da gravação."""
    prontos = [i for i in itens if i.preparo is not None and i.preparo.pode_gravar]
    if not prontos:
        return

    _titulo("Resumo do que será gravado")
    print(f"{'Base CRM':<44}{'COM':>8}{'SEM':>8}{'CONTR':>8}{'TOTAL':>8}")
    print(_linha())
    for item in prontos:
        preparo = item.preparo
        assert preparo is not None
        nome = preparo.nome
        if len(nome) > 43:
            nome = nome[:40] + "..."
        print(
            f"{nome:<44}"
            f"{_numero(preparo.com_abordagem):>8}"
            f"{_numero(preparo.sem_abordagem):>8}"
            f"{_numero(preparo.controle):>8}"
            f"{_numero(preparo.linhas):>8}"
        )
        print(f"    <- {item.nome}  ({_numero(len(item.dados.cpfs))} CPF(s) no retorno)")
        if preparo.inconsistencias:
            print(f"    !! {_numero(preparo.inconsistencias)} linha(s) sem classificação")
        for detalhe in preparo.detalhes[:3]:
            if not detalhe.startswith("backup:"):
                print(f"       - {detalhe}")
    print(_linha())
    totais = (
        sum(i.preparo.com_abordagem for i in prontos),
        sum(i.preparo.sem_abordagem for i in prontos),
        sum(i.preparo.controle for i in prontos),
        sum(i.preparo.linhas for i in prontos),
    )
    print(
        f"{'TOTAL (' + str(len(prontos)) + ' base(s))':<44}"
        + "".join(f"{_numero(t):>8}" for t in totais)
    )
    if cfg.backup:
        print(f"\nBackup das bases originais em: {cfg.pasta_backups}")


def _mostrar_pendencias(itens: list[Item]) -> None:
    """Lista o que não será processado e por quê."""
    pendentes = [i for i in itens if i.preparo is None or not i.preparo.pode_gravar]
    if not pendentes:
        return
    _titulo("Retornos que NÃO serão processados")
    for item in pendentes:
        status = item.status or (item.preparo.status if item.preparo else "?")
        observacao = item.observacao or (item.preparo.observacao if item.preparo else "")
        print(f" [{status}] {item.nome}")
        if item.base:
            print(f"     base: {item.base.name}")
        if observacao:
            print(f"     motivo: {observacao}")
        print("     o arquivo de retorno foi mantido para conferência")


def _processar(cfg: Config, args, logger, execucao) -> Resultado:
    """Executa o ciclo completo e devolve os totais."""
    resultado = Resultado()
    interativo = not args.sem_confirmacao

    caminhos = retorno.listar(cfg.pasta_retornos, cfg.extensoes_retorno)
    logger.info(
        "Retornos encontrados: %d em %s (extensões %s)",
        len(caminhos),
        cfg.pasta_retornos,
        ", ".join(cfg.extensoes_retorno),
    )
    if not caminhos:
        print()
        print(f"Nenhum arquivo de retorno encontrado em:\n  {cfg.pasta_retornos}")
        print(
            "\nExporte os arquivos de abordagem na plataforma de disparo, copie-os\n"
            "para essa pasta e execute novamente."
        )
        return resultado

    print()
    print(f"{len(caminhos)} arquivo(s) de retorno em {cfg.pasta_retornos}")

    cache: dict[Path, list] = {}
    bases_reservadas: dict[Path, str] = {}

    for caminho in caminhos:
        item = Item(caminho=caminho)
        resultado.itens.append(item)

        try:
            item.dados = retorno.ler(caminho, cfg.nomes_idpessoa)
        except ErroDeRetorno as erro:
            item.status = STATUS_RETORNO_INVALIDO
            item.observacao = str(erro)
            logger.error("Retorno inválido | %s | %s", item.nome, erro)
            continue

        logger.info(
            "Retorno lido | %s | coluna=%s | delimitador=%r | codificação=%s | "
            "linhas=%d | CPFs=%d | inválidos=%d | duplicados=%d",
            item.nome,
            item.dados.coluna,
            item.dados.delimitador,
            item.dados.codificacao,
            item.dados.linhas,
            len(item.dados.cpfs),
            item.dados.invalidos,
            item.dados.duplicados,
        )
        if item.dados.vazio:
            item.status = STATUS_RETORNO_VAZIO
            item.observacao = "o arquivo não tem nenhum CPF válido na coluna IDPESSOA"
            logger.warning("Retorno sem CPFs válidos | %s", item.nome)
            continue

        item.par = pareamento.procurar(caminho, cfg, cache)
        _resolver_par(item, cfg, interativo, logger)
        if item.escolhida is None:
            continue

        base = item.escolhida.caminho
        if base in bases_reservadas:
            item.status = STATUS_BASE_EM_CONFLITO
            item.observacao = (
                f"a base {base.name} já foi associada ao retorno {bases_reservadas[base]}"
            )
            item.escolhida = None
            logger.error("Conflito de base | %s | %s", item.nome, item.observacao)
            continue
        bases_reservadas[base] = item.nome

        item.preparo = crm.preparar(base, item.dados.cpfs, cfg)
        nivel = logger.info if item.preparo.pode_gravar else logger.warning
        nivel(
            "Base analisada | %s | status=%s | linhas=%d | com=%d | sem=%d | controle=%d | "
            "inconsistências=%d | %s",
            base,
            item.preparo.status,
            item.preparo.linhas,
            item.preparo.com_abordagem,
            item.preparo.sem_abordagem,
            item.preparo.controle,
            item.preparo.inconsistencias,
            item.preparo.observacao,
        )
        for detalhe in item.preparo.detalhes:
            logger.debug("  detalhe | %s | %s", base.name, detalhe)

    _mostrar_resumo(resultado.itens, cfg)
    _mostrar_pendencias(resultado.itens)

    if not args.simular:
        _mover_nao_identificados(resultado.itens, cfg, logger)

    prontos = [i for i in resultado.itens if i.preparo is not None and i.preparo.pode_gravar]
    resultado.puladas = len(resultado.itens) - len(prontos)

    if not prontos:
        print("\nNada a gravar nesta execução.")
        return resultado

    if args.simular:
        print("\n[SIMULAÇÃO] Nenhum arquivo foi alterado (--simular).")
        logger.info("Execução em modo simulação: %d base(s) não gravada(s)", len(prontos))
        for item in prontos:
            item.preparo.status = crm.STATUS_SIMULADO
            item.preparo.fechar()
            _historico(execucao, item)
        return resultado

    if interativo:
        print()
        resposta = _perguntar(
            f"Gravar o preenchimento em {len(prontos)} base(s)? [S/N]: ", ("S", "N")
        )
        if resposta != "S":
            resultado.cancelado = True
            print("\nOperação cancelada. Nenhum arquivo foi alterado.")
            logger.warning("Gravação cancelada pelo analista")
            for item in prontos:
                item.preparo.fechar()
            return resultado
    logger.info("Gravação autorizada para %d base(s)", len(prontos))

    print()
    for item in prontos:
        preparo = crm.gravar(item.preparo, cfg, execucao.inicio)
        item.preparo = preparo
        if preparo.status == crm.STATUS_GRAVADO:
            resultado.gravadas += 1
            print(f" [OK] {preparo.nome}")
            logger.info("Base gravada | %s", preparo.caminho)
            try:
                destino = arquivos.arquivar_retorno(
                    item.caminho, cfg.pasta_processados, execucao.inicio
                )
                item.acao_arquivo = f"movido para {destino}"
                logger.info("Retorno arquivado | %s -> %s", item.nome, destino)
            except OSError as erro:
                item.acao_arquivo = f"falha ao mover: {erro}"
                logger.error("Falha ao arquivar o retorno | %s | %s", item.nome, erro)
                print(f"      aviso: a base foi gravada, mas o retorno não pôde ser movido ({erro})")
        else:
            resultado.erros += 1
            resultado.puladas += 1
            print(f" [FALHA] {preparo.nome}: {preparo.observacao}")
            logger.error("Falha ao gravar | %s | %s", preparo.caminho, preparo.observacao)
        _historico(execucao, item)

    return resultado


def _mover_nao_identificados(itens: list[Item], cfg: Config, logger) -> None:
    """Move para ``nao_identificados`` os retornos que o analista mandou separar."""
    for item in itens:
        if item.status != STATUS_NAO_IDENTIFICADO or not arquivos.existe(item.caminho):
            continue
        try:
            destino = arquivos.mover_para(item.caminho, cfg.pasta_nao_identificados)
            item.acao_arquivo = f"movido para {destino}"
            logger.info("Retorno movido para nao_identificados | %s -> %s", item.nome, destino)
        except OSError as erro:
            logger.error("Falha ao mover para nao_identificados | %s | %s", item.nome, erro)


def _historico(execucao, item: Item) -> None:
    """Registra uma linha no ``historico.csv`` para o par processado."""
    if item.registrado:
        return
    item.registrado = True
    preparo = item.preparo
    log.registrar_historico(
        execucao,
        arquivo_retorno=item.nome,
        arquivo_crm=preparo.nome if preparo else "",
        caminho_crm=str(preparo.caminho) if preparo else "",
        cpfs_no_retorno=len(item.dados.cpfs) if item.dados else 0,
        linhas=preparo.linhas if preparo else 0,
        com_abordagem=preparo.com_abordagem if preparo else 0,
        sem_abordagem=preparo.sem_abordagem if preparo else 0,
        controle=preparo.controle if preparo else 0,
        inconsistencias=preparo.inconsistencias if preparo else 0,
        status=preparo.status if preparo else (item.status or "?"),
        observacao=item.observacao or (preparo.observacao if preparo else ""),
    )


def _relatorio_final(resultado: Resultado, cfg: Config, execucao) -> None:
    _titulo("Resultado")
    print(f" Bases preenchidas .......: {resultado.gravadas}")
    print(f" Retornos não processados .: {resultado.puladas}")
    if resultado.erros:
        print(f" Falhas de gravação ......: {resultado.erros}")
    print(f" Log da execução .........: {execucao.arquivo_log}")
    print(f" Histórico (auditoria) ...: {execucao.arquivo_historico}")
    if resultado.gravadas:
        print(
            " Retornos processados em .: "
            f"{arquivos.pasta_da_execucao(cfg.pasta_processados, execucao.inicio)}"
        )
    print(_linha("="))


# --------------------------------------------------------------------------- #
# Linha de comando
# --------------------------------------------------------------------------- #
def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    analisador = argparse.ArgumentParser(
        prog="ccsd_abordagens",
        description=(
            "Preenche automaticamente a coluna GRUPO das bases CRM de disparo "
            "cruzando-as com os arquivos de retorno da ferramenta de disparo."
        ),
    )
    analisador.add_argument("--config", help="caminho de um config.ini alternativo")
    analisador.add_argument("--raiz", help="sobrepõe a raiz das bases CRM (raiz_disparos)")
    analisador.add_argument("--retornos", help="sobrepõe a pasta dos arquivos de retorno")
    analisador.add_argument(
        "--simular",
        action="store_true",
        help="mostra o que seria feito sem alterar nenhum arquivo",
    )
    analisador.add_argument(
        "--sem-confirmacao",
        action="store_true",
        help="grava sem perguntar; retornos sem par exato são mantidos sem processar",
    )
    analisador.add_argument(
        "--sem-pausa", action="store_true", help="não espera Enter no final"
    )
    analisador.add_argument("--debug", action="store_true", help="log detalhado (nível DEBUG)")
    analisador.add_argument("--version", action="version", version=f"ccsd_abordagens {__version__}")
    return analisador.parse_args(argv)


def _pausar(args) -> None:
    if args.sem_pausa:
        return
    try:
        input("\nPressione Enter para fechar...")
    except EOFError:
        pass


def main(argv: list[str] | None = None) -> int:
    args = _argumentos(argv)
    _ajustar_console()

    _titulo(f"Preenchimento automático de abordagens  -  versão {__version__}")

    try:
        cfg = configuracao.carregar(args.config)
    except ErroDeConfiguracao as erro:
        print(f"\nERRO DE CONFIGURAÇÃO: {erro}")
        _pausar(args)
        return CODIGO_ERRO_CONFIG

    if args.raiz:
        cfg.raiz_disparos = Path(args.raiz)
    if args.retornos:
        cfg.pasta_retornos = Path(args.retornos)
    if args.debug:
        cfg.nivel_log = "DEBUG"

    for aviso in cfg.avisos:
        print(f" aviso: {aviso}")
    print(f" Configuração ....: {cfg.caminho_config or '(padrões internos)'}")
    print(f" Bases CRM .......: {cfg.raiz_disparos}")
    print(f" Retornos ........: {cfg.pasta_retornos}")

    try:
        cfg.validar()
        cfg.criar_pastas()
    except (ErroDeConfiguracao, OSError) as erro:
        print(f"\nERRO: {erro}")
        _pausar(args)
        return CODIGO_ERRO_CONFIG

    logger, execucao = log.iniciar(cfg.pasta_logs, cfg.nivel_log)
    logger.info("Configuração: %s", cfg.caminho_config)
    logger.info("Raiz das bases CRM: %s", cfg.raiz_disparos)
    logger.info(
        "Opções: simular=%s | sem_confirmacao=%s | backup=%s | limiar=%.2f",
        args.simular,
        args.sem_confirmacao,
        cfg.backup,
        cfg.limiar_similaridade,
    )

    codigo = CODIGO_OK
    try:
        resultado = _processar(cfg, args, logger, execucao)
        for item in resultado.itens:
            _historico(execucao, item)
        log.gravar_historico(execucao)
        _relatorio_final(resultado, cfg, execucao)
        if resultado.cancelado:
            codigo = CODIGO_CANCELADO
        elif resultado.erros:
            codigo = CODIGO_ERRO_GRAVACAO
        elif resultado.puladas:
            codigo = CODIGO_COM_PENDENCIAS
    except KeyboardInterrupt:
        print("\n\nExecução interrompida pelo usuário. Nenhuma gravação pendente foi feita.")
        logger.warning("Execução interrompida pelo usuário (Ctrl+C)")
        codigo = CODIGO_CANCELADO
    except Exception as erro:  # falha inesperada: registra o traceback no log
        logger.exception("Falha inesperada: %s", erro)
        print(f"\nERRO INESPERADO: {erro}")
        print(f"Detalhes técnicos no log: {execucao.arquivo_log}")
        codigo = CODIGO_ERRO_GRAVACAO
    finally:
        log.encerrar(logger, execucao, codigo)

    _pausar(args)
    return codigo
