"""Testes de ponta a ponta: execução completa sobre a estrutura da rede."""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

import pytest

from ccsd_abordagens import app, arquivos, config as configuracao
from conftest import criar_base_crm, criar_retorno, ler_coluna_grupo

NOME_RETORNO = (
    "EXTRACAO_7c1e4d75cf28a0cd859f78ed_DISPAROSF-FINPAY-ATIVACAO-02-20261130"
    "_CA_30_11_2026_15_15_22.csv"
)


@pytest.fixture
def cenario(config, ambiente, monkeypatch):
    """Base CRM + retorno correspondente, com a config apontada para o ambiente."""
    base = criar_base_crm(
        ambiente["mes"] / "FINPAY" / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx",
        [
            ("12345678909", "Ação", None),
            ("99988877766", "Ação", None),
            ("55566677788", "Controle", None),
        ],
    )
    arquivo_retorno = criar_retorno(
        config.pasta_retornos / NOME_RETORNO, ["12345678909", "00011122233"]
    )
    monkeypatch.setattr(configuracao, "carregar", lambda caminho=None: config)
    return {"base": base, "retorno": arquivo_retorno, "config": config}


def _pasta_da_rodada(raiz: Path) -> Path:
    """A única subpasta de ``raiz``, conferindo o nome ``AAAA-MM-DD_HH-MM-SS``."""
    subpastas = arquivos.listar_pastas(raiz)
    assert len(subpastas) == 1, f"esperava uma subpasta em {raiz}, achei {subpastas}"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", subpastas[0].name)
    assert subpastas[0].name.startswith(date.today().strftime("%Y-%m-%d"))
    return subpastas[0]


def _historico(config) -> list[dict]:
    arquivo = config.pasta_logs / "historico.csv"
    if not arquivos.existe(arquivo):
        return []
    with open(arquivos.longo(arquivo), encoding="utf-8-sig", newline="") as fluxo:
        return list(csv.DictReader(fluxo, delimiter=";"))


def test_execucao_completa_preenche_arquiva_e_registra(cenario, capsys):
    codigo = app.main(["--sem-confirmacao", "--sem-pausa"])
    saida = capsys.readouterr().out
    config = cenario["config"]

    assert codigo == app.CODIGO_OK
    assert ler_coluna_grupo(cenario["base"]) == [
        "COM ABORDAGEM",
        "SEM ABORDAGEM",
        "CONTROLE",
    ]
    assert not arquivos.existe(cenario["retorno"])
    assert arquivos.existe(_pasta_da_rodada(config.pasta_processados) / NOME_RETORNO)
    assert arquivos.existe(_pasta_da_rodada(config.pasta_backups) / cenario["base"].name)
    assert list(config.pasta_logs.glob("abordagens_*.log"))

    linhas = _historico(config)
    assert len(linhas) == 1
    assert linhas[0]["status"] == "GRAVADO"
    assert linhas[0]["com_abordagem"] == "1"
    assert linhas[0]["sem_abordagem"] == "1"
    assert linhas[0]["controle"] == "1"
    assert "[OK]" in saida


def test_simulacao_nao_altera_nada(cenario, capsys):
    codigo = app.main(["--simular", "--sem-confirmacao", "--sem-pausa"])
    saida = capsys.readouterr().out

    assert codigo == app.CODIGO_OK
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]
    assert arquivos.existe(cenario["retorno"])
    assert "SIMULAÇÃO" in saida
    assert _historico(cenario["config"])[0]["status"] == "SIMULADO"


def test_recusar_a_confirmacao_nao_grava(cenario, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda *_: "N")

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_CANCELADO
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]
    assert arquivos.existe(cenario["retorno"])
    assert "cancelada" in capsys.readouterr().out


def test_confirmar_grava(cenario, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "S")

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_OK
    assert ler_coluna_grupo(cenario["base"])[0] == "COM ABORDAGEM"


def test_base_ja_preenchida_mantem_o_retorno_na_pasta_de_entrada(cenario, capsys):
    criar_base_crm(
        cenario["base"],
        [("12345678909", "Ação", "COM ABORDAGEM"), ("99988877766", "Ação", None)],
    )

    codigo = app.main(["--sem-confirmacao", "--sem-pausa"])
    saida = capsys.readouterr().out

    assert codigo == app.CODIGO_COM_PENDENCIAS
    assert arquivos.existe(cenario["retorno"])
    assert "JA_PREENCHIDA" in saida
    assert ler_coluna_grupo(cenario["base"]) == ["COM ABORDAGEM", None]


def test_retorno_sem_par_e_mantido_quando_nao_ha_interacao(cenario, capsys):
    novo = cenario["retorno"].parent / (
        "EXTRACAO_aaaabbbbccccdddd1_DISPAROSF-SEGURO-RENOVACAO-01-20261130"
        "_CA_30_11_2026_16_00_00.csv"
    )
    cenario["retorno"].rename(novo)

    codigo = app.main(["--sem-confirmacao", "--sem-pausa"])
    saida = capsys.readouterr().out

    assert codigo == app.CODIGO_COM_PENDENCIAS
    assert arquivos.existe(novo)
    assert "SEM_PAR" in saida
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]


def test_escolha_manual_da_base_no_console(cenario, monkeypatch):
    novo = cenario["retorno"].parent / (
        "EXTRACAO_aaaabbbbccccdddd2_DISPAROSF-FINPAY-ATIVACAO-20261130"
        "_CA_30_11_2026_16_00_00.csv"
    )
    cenario["retorno"].rename(novo)
    respostas = iter(["1", "S"])
    monkeypatch.setattr("builtins.input", lambda *_: next(respostas))

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_OK
    assert ler_coluna_grupo(cenario["base"])[0] == "COM ABORDAGEM"


def test_pular_no_console_mantem_o_retorno(cenario, monkeypatch):
    novo = cenario["retorno"].parent / (
        "EXTRACAO_aaaabbbbccccdddd3_DISPAROSF-FINPAY-ATIVACAO-20261130"
        "_CA_30_11_2026_16_00_00.csv"
    )
    cenario["retorno"].rename(novo)
    monkeypatch.setattr("builtins.input", lambda *_: "P")

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_COM_PENDENCIAS
    assert arquivos.existe(novo)
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]


def test_opcao_n_move_para_nao_identificados(cenario, monkeypatch):
    novo = cenario["retorno"].parent / (
        "EXTRACAO_aaaabbbbccccdddd4_DISPAROSF-SEGURO-RENOVACAO-20261130"
        "_CA_30_11_2026_16_00_00.csv"
    )
    cenario["retorno"].rename(novo)
    monkeypatch.setattr("builtins.input", lambda *_: "N")

    app.main(["--sem-pausa"])

    assert not arquivos.existe(novo)
    assert arquivos.existe(cenario["config"].pasta_nao_identificados / novo.name)


def test_dois_retornos_para_a_mesma_base_geram_conflito(cenario, capsys):
    gemeo = cenario["retorno"].parent / (
        "EXTRACAO_aaaabbbbccccdddd5_DISPAROSF-FINPAY-ATIVACAO-02-20261130"
        "_CA_30_11_2026_18_00_00.csv"
    )
    criar_retorno(gemeo, ["99988877766"])

    codigo = app.main(["--sem-confirmacao", "--sem-pausa"])
    saida = capsys.readouterr().out

    assert codigo == app.CODIGO_COM_PENDENCIAS
    assert "BASE_EM_CONFLITO" in saida
    assert arquivos.existe(gemeo)


def test_retorno_sem_cpf_valido_nao_zera_a_base(cenario, capsys):
    cenario["retorno"].write_text(
        "IDCAMPANHA;IDPESSOA;CANAL;DATAENVIO;STATUS\n1;;SMS;2026-11-30;ERRO\n",
        encoding="utf-8",
    )

    codigo = app.main(["--sem-confirmacao", "--sem-pausa"])

    assert codigo == app.CODIGO_COM_PENDENCIAS
    assert "RETORNO_VAZIO" in capsys.readouterr().out
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]
    assert arquivos.existe(cenario["retorno"])


def test_pasta_de_retornos_vazia_termina_sem_erro(config, monkeypatch, capsys):
    monkeypatch.setattr(configuracao, "carregar", lambda caminho=None: config)

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_OK
    assert "Nenhum arquivo de retorno" in capsys.readouterr().out


def test_raiz_inexistente_para_a_execucao_com_mensagem(config, monkeypatch, capsys, tmp_path):
    config.raiz_disparos = tmp_path / "unidade-desconectada"
    monkeypatch.setattr(configuracao, "carregar", lambda caminho=None: config)

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_ERRO_CONFIG
    assert "não foi encontrada" in capsys.readouterr().out


def test_enter_no_menu_pula_sem_reclamar_de_opcao_invalida(cenario, monkeypatch, capsys):
    """Enter é atalho para pular; antes mostrava 'Opção inválida' primeiro."""
    novo = cenario["retorno"].parent / (
        "EXTRACAO_aaaabbbbccccdddd9_DISPAROSF-FINPAY-ATIVACAO-20261130"
        "_CA_30_11_2026_16_00_00.csv"
    )
    cenario["retorno"].rename(novo)
    monkeypatch.setattr("builtins.input", lambda *_: "")

    codigo = app.main(["--sem-pausa"])
    saida = capsys.readouterr().out

    assert codigo == app.CODIGO_COM_PENDENCIAS
    assert "Opção inválida" not in saida
    assert arquivos.existe(novo)
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]


def test_confirmacao_de_gravacao_nao_aceita_enter(cenario, monkeypatch):
    """Gravar exige S ou N digitado: Enter não pode gravar por descuido."""
    respostas = iter(["", "N"])
    monkeypatch.setattr("builtins.input", lambda *_: next(respostas))

    codigo = app.main(["--sem-pausa"])

    assert codigo == app.CODIGO_CANCELADO
    assert ler_coluna_grupo(cenario["base"]) == [None, None, None]


def test_perguntar_usa_o_padrao_no_enter_e_recusa_resposta_invalida(monkeypatch, capsys):
    respostas = iter(["", "x", "S"])
    monkeypatch.setattr("builtins.input", lambda *_: next(respostas))

    assert app._perguntar("? ", ("S", "N"), padrao="P") == "P"
    assert app._perguntar("? ", ("S", "N")) == "S"
    assert "Opção inválida" in capsys.readouterr().out
