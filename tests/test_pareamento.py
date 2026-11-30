"""Testes do cruzamento retorno x base CRM."""

from __future__ import annotations

from ccsd_abordagens import pareamento
from conftest import criar_base_crm

RETORNO = (
    "EXTRACAO_7c1e4d75cf28a0cd859f78ed_DISPAROSF-FINPAY-ATIVACAO-02-20261130"
    "_CA_30_11_2026_15_15_22.csv"
)


def test_acha_a_base_na_pasta_do_mes_da_data_do_retorno(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "FINPAY" / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", []
    )
    criar_base_crm(ambiente["mes"] / "OUTRO" / "20261130_DISPARO_COBRANCA_01.xlsx", [])

    resultado = pareamento.procurar(config.pasta_retornos / RETORNO, config)

    assert resultado.automatico is not None
    assert resultado.automatico.caminho == base
    assert resultado.automatico.exata
    assert ambiente["mes"] in resultado.pastas_pesquisadas


def test_duas_bases_com_a_mesma_assinatura_viram_ambiguidade(config, ambiente):
    criar_base_crm(ambiente["mes"] / "A" / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])
    criar_base_crm(ambiente["mes"] / "B" / "20261130_ATIVACAO_FINPAY_2_DISPARO.xlsx", [])

    resultado = pareamento.procurar(config.pasta_retornos / RETORNO, config)

    assert resultado.ambiguo
    assert resultado.automatico is None
    assert len(resultado.exatas) == 2


def test_sem_base_parecida_nao_devolve_candidatas(config, ambiente):
    criar_base_crm(ambiente["mes"] / "20261130_DISPARO_COBRANCA_SEGURO_07.xlsx", [])

    resultado = pareamento.procurar(config.pasta_retornos / RETORNO, config)

    assert resultado.candidatas == []
    assert resultado.automatico is None
    assert resultado.total_bases == 1


def test_base_parecida_entra_como_candidata_para_escolha_manual(config, ambiente):
    criar_base_crm(ambiente["mes"] / "20261130_DISPARO_ATIVACAO_FINPAY.xlsx", [])

    resultado = pareamento.procurar(config.pasta_retornos / RETORNO, config)

    assert len(resultado.candidatas) == 1
    candidata = resultado.candidatas[0]
    assert not candidata.exata
    assert candidata.nota >= config.limiar_similaridade
    assert "só no retorno: 2" in candidata.diferenca


def test_retorno_de_outro_mes_procura_na_pasta_daquele_mes(config, ambiente):
    outubro = ambiente["raiz"] / "2026.10"
    base = criar_base_crm(outubro / "20261015_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])
    criar_base_crm(ambiente["mes"] / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])

    nome = (
        "EXTRACAO_abc123def456789a_DISPAROSF-FINPAY-ATIVACAO-02-20261015"
        "_CA_15_10_2026_10_00_00.csv"
    )
    resultado = pareamento.procurar(config.pasta_retornos / nome, config)

    assert resultado.automatico is not None
    assert resultado.automatico.caminho == base
    assert resultado.pastas_pesquisadas == (outubro,)


def test_pasta_do_mes_inexistente_cai_na_busca_geral(config, ambiente):
    base = criar_base_crm(ambiente["mes"] / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])

    nome = "EXTRACAO_abc123def4567890_DISPAROSF-FINPAY-ATIVACAO-02_CA_30_11_2026_15_15_22.csv"
    resultado = pareamento.procurar(config.pasta_retornos / nome, config)

    assert ambiente["mes"] in resultado.pastas_pesquisadas
    assert resultado.automatico is not None
    assert resultado.automatico.caminho == base


def test_nome_da_pasta_desempata_candidatas_parecidas(config, ambiente):
    certa = criar_base_crm(
        ambiente["mes"] / "FINPAY ATIVACAO" / "20261130_DISPARO_ATIVACAO_FINPAY.xlsx", []
    )
    criar_base_crm(ambiente["mes"] / "SEGURO" / "20261130_DISPARO_ATIVACAO_SEGURO.xlsx", [])

    resultado = pareamento.procurar(config.pasta_retornos / RETORNO, config)

    assert resultado.candidatas
    assert resultado.candidatas[0].caminho == certa


def test_cache_de_bases_evita_reler_a_pasta(config, ambiente):
    criar_base_crm(ambiente["mes"] / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])
    cache: dict = {}

    pareamento.procurar(config.pasta_retornos / RETORNO, config, cache)
    assert ambiente["mes"] in cache

    criar_base_crm(ambiente["mes"] / "20261130_DISPARO_NOVA_BASE.xlsx", [])
    segundo = pareamento.procurar(config.pasta_retornos / RETORNO, config, cache)

    assert segundo.total_bases == 1


def test_pastas_de_mes_sao_reconhecidas_pelo_padrao(config, ambiente):
    (ambiente["raiz"] / "2026.09").mkdir()
    (ambiente["raiz"] / "Automação - Abordagens").mkdir(exist_ok=True)
    (ambiente["raiz"] / "2026.13").mkdir()
    (ambiente["raiz"] / "antigos").mkdir()

    nomes = [p.name for p in pareamento.pastas_de_mes(config)]

    assert nomes == ["2026.11", "2026.09"]
