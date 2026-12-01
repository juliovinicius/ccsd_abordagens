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
    similaridade_tokens,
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


# --------------------------------------------------------------------------- #
# Casos extraídos dos arquivos reais de exemplo
# --------------------------------------------------------------------------- #
def test_nome_truncado_pela_plataforma_perde_a_data_mas_usa_a_exportacao():
    """A plataforma corta o nome do disparo em 40 caracteres e engole a data."""
    assinatura = analisar(
        "EXTRACAO_7c1e42c4136df5127a94cd32_DISPAROSF-FINPAY-RENTABILIZACAO-01-20261"
        "_17_11_2026_11_23_25.csv"
    )

    assert assinatura.tokens == {"FINPAY", "RENTABILIZACAO", "1"}
    assert assinatura.data == date(2026, 11, 17)
    assert assinatura.data_presumida is True


def test_resto_de_data_truncada_nao_entra_na_assinatura():
    assinatura = analisar(
        "Exportao_de_Pblico_7c1e49318be46c89415b34a9_DISPAROSF-MERCASUL-RENTABILIZACAO-01-202"
        "_30_11_2026_11_59_27.csv"
    )

    assert assinatura.tokens == {"MERCASUL", "RENTABILIZACAO", "1"}
    assert not any(t.startswith("202") for t in assinatura.tokens)


def test_prefixo_exportacao_de_publico_e_canal_sao_ruido():
    assinatura = analisar(
        "Exportao_de_Pblico_7c1e40a2914bd3f05e72ab10_DISPAROSF-FINPAY-BOASVINDAS-20261117-EMK"
        "_17_11_2026_10_20_38.csv"
    )

    assert assinatura.tokens == {"FINPAY", "BOASVINDAS"}
    assert assinatura.data == date(2026, 11, 17)


def test_boilerplate_campaign_da_base_e_ignorado():
    assert analisar("20261130_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_01.xlsx").tokens == {
        "ESTIMULO",
        "MERCASUL",
        "1",
    }


def test_par_real_de_estimulo_tem_assinaturas_identicas():
    retorno = analisar(
        "EXTRACAO_7c1e471968c24a672f491287_DISPAROSF-MERCASUL-ESTIMULO-01-20261130_"
        "_30_11_2026_10_34_48.csv"
    )
    base = analisar("20261130_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_01.xlsx")

    assert retorno.data == base.data == date(2026, 11, 30)
    assert retorno.tokens == base.tokens


def test_abreviacao_e_juncao_de_palavras_sao_reconhecidas():
    """ME x MERCASUL e BASE PRE APROVADA x BASEPREAPROVADO."""
    retorno = analisar(
        "EXTRACAO_7c1e45f746a028450d27f065_DISPAROSF-BASEPREAPROVADO-MERCASUL-20261"
        "_18_11_2026_14_22_04.csv"
    )
    base = analisar("20261113_DISPARO_CAMPAIGN_BASE PRE APROVADA_ME-01.xlsx")
    outra = analisar("20261130_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_01.xlsx")

    semelhante = similaridade_tokens(retorno.tokens, base.tokens)
    diferente = similaridade_tokens(retorno.tokens, outra.tokens)

    assert semelhante > 0.7
    assert semelhante > diferente + 0.2


def test_similaridade_premia_o_que_explica_o_retorno():
    assert similaridade_tokens(frozenset({"A"}), frozenset()) == 0.0
    assert similaridade_tokens(frozenset(), frozenset({"A"})) == 0.0
    assert similaridade_tokens(frozenset({"FINPAY", "ATIVACAO"}), frozenset({"FINPAY", "ATIVACAO"})) == 1.0
    parcial = similaridade_tokens(
        frozenset({"FINPAY", "RENTABILIZACAO"}), frozenset({"FINPAY", "AVISOVENCD2", "1"})
    )
    assert parcial < 0.5
