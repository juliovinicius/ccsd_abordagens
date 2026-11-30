"""Testes da leitura de nomes de arquivo e da normalização de CPF."""

from __future__ import annotations

from datetime import date

import pytest

from ccsd_abordagens.nomes import (
    analisar,
    formatar_cpf,
    normalizar_cabecalho,
    normalizar_cpf,
    normalizar_texto,
    tokens_de_pasta,
)

RETORNO_EXEMPLO = (
    "EXTRACAO_7c1e4d75cf28a0cd859f78ed_DISPAROSF-FINPAY-ATIVACAO-02-20261130"
    "_CA_30_11_2026_15_15_22.csv"
)
BASE_EXEMPLO = "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx"


def test_exemplo_do_enunciado_gera_assinaturas_identicas():
    retorno = analisar(RETORNO_EXEMPLO)
    base = analisar(BASE_EXEMPLO)

    assert retorno.data == date(2026, 11, 30)
    assert retorno.tokens == {"FINPAY", "ATIVACAO", "2"}
    assert retorno.data == base.data
    assert retorno.tokens == base.tokens


def test_hash_e_timestamp_de_exportacao_sao_descartados():
    assinatura = analisar(RETORNO_EXEMPLO)

    assert "7C1E4D75CF28A0CD859F78ED" in assinatura.tokens_descartados
    assert assinatura.data_exportacao == date(2026, 11, 30)
    assert not assinatura.data_presumida
    assert not any(t in assinatura.tokens for t in ("15", "22", "2026"))


def test_zero_a_esquerda_no_numero_do_disparo_nao_atrapalha():
    assert analisar("20261130_DISPARO_X_02.xlsx").tokens == analisar(
        "DISPAROSF-X-2-20261130.csv"
    ).tokens


def test_data_tambem_e_reconhecida_no_formato_ddmmaaaa():
    assert analisar("30112026_DISPARO_TESTE.xlsx").data == date(2026, 11, 30)


def test_sem_data_no_nome_usa_a_data_da_exportacao_e_marca_como_presumida():
    assinatura = analisar("EXTRACAO_abc_DISPAROSF-FINPAY_CA_30_11_2026_15_15_22.csv")

    assert assinatura.data == date(2026, 11, 30)
    assert assinatura.data_presumida is True


def test_acentos_e_caixa_nao_influenciam():
    assert analisar("20261130_Disparo_Ativação_FinPay_02.xlsx").tokens == {
        "ATIVACAO",
        "FINPAY",
        "2",
    }


def test_tokens_de_ruido_configuraveis():
    assinatura = analisar("20261130_DISPARO_PILOTO_FINPAY.xlsx", {"DISPARO", "PILOTO"})
    assert assinatura.tokens == {"FINPAY"}


def test_tokens_da_pasta_servem_de_sinal_auxiliar(tmp_path):
    caminho = tmp_path / "FINPAY - Ativação" / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx"
    caminho.parent.mkdir(parents=True)
    caminho.touch()

    assert tokens_de_pasta(caminho) == {"FINPAY", "ATIVACAO"}


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("123.456.789-09", "12345678909"),
        ("12345678909", "12345678909"),
        (12345678909, "12345678909"),
        (1234567890, "01234567890"),
        (1234567890.0, "01234567890"),
        ("  123456789  ", "00123456789"),
        ("", None),
        ("   ", None),
        (None, None),
        ("abc", None),
        ("00000000000", None),
        ("123456789012", None),
        (True, None),
    ],
)
def test_normalizacao_de_cpf(entrada, esperado):
    assert normalizar_cpf(entrada) == esperado


def test_formatacao_de_cpf_para_exibicao():
    assert formatar_cpf("12345678909") == "123.456.789-09"


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        (" CPF ", "CPF"),
        ("CPF Cliente", "CPFCLIENTE"),
        ("Disparo", "DISPARO"),
        ("GRUPO ", "GRUPO"),
        ("Ação", "ACAO"),
        (None, ""),
    ],
)
def test_normalizacao_de_cabecalho(entrada, esperado):
    assert normalizar_cabecalho(entrada) == esperado


def test_normalizacao_de_texto_remove_acentos_e_sobe_a_caixa():
    assert normalizar_texto(" Ação ") == "ACAO"
    assert normalizar_texto("Controle") == "CONTROLE"
