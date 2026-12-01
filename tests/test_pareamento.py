"""Testes do cruzamento retorno x base CRM."""

from __future__ import annotations

import pytest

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


# --------------------------------------------------------------------------- #
# Casos extraídos dos arquivos reais de exemplo
# --------------------------------------------------------------------------- #
PARES_REAIS = [
    (
        "EXTRACAO_7c1e4c64be179fbc748e67dc_DISPAROSF-FINPAY-ATIVACAO-01-20261130_CA"
        "_30_11_2026_15_07_18.csv",
        "20261130_DISPARO_ATIVACAO_FINPAY_01.xlsx",
    ),
    (
        "EXTRACAO_7c1e471968c24a672f491287_DISPAROSF-MERCASUL-ESTIMULO-01-20261130_"
        "_30_11_2026_10_34_48.csv",
        "20261130_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_01.xlsx",
    ),
    (
        "EXTRACAO_7c1e4a429cf57d9a526c45ba_DISPAROSF-MERCASUL-RENTABILIZACAO-02-202"
        "_30_11_2026_11_19_34.csv",
        "20261130_DISPARO_CAMPAIGN_RENTABILIZAÇÃO_MERCASUL_02.xlsx",
    ),
    (
        "Exportao_de_Pblico_7c1e49318be46c89415b34a9_DISPAROSF-MERCASUL-RENTABILIZACAO-01-202"
        "_30_11_2026_11_59_27.csv",
        "20261130_DISPARO_CAMPAIGN_RENTABILIZAÇÃO_MERCASUL_01-SMS.xlsx",
    ),
]

#: Pares reais que o nome resolve, mas sem igualdade de tokens: vão ao menu
#: com a base correta em primeiro lugar.
PARES_REAIS_APROXIMADOS = [
    (
        "Exportao_de_Pblico_7c1e43d5247e06238b05de43_DISPAROSF-MERCASUL-AQUISICAO-20261117-SM"
        "_17_11_2026_14_05_37.csv",
        "20261117_DISPARO_CAMPAIGN_AQUISIÇÃO_MERCASUL_01-SMS.xlsx",
    ),
    (
        "EXTRACAO_7c1e41b3025ce4016f83bc21_DISPAROSF-FINPAY-PREAPROVADO-20261117_CA"
        "_17_11_2026_10_59_32.csv",
        "20261117_DISPARO_PREAPROVADOS_FINPAY_01.xlsx",
    ),
    (
        "EXTRACAO_7c1e44e6358f17349c16ef54_DISPAROSF-ESTIMULO-03-20261118_ME_CAMP-1"
        "_18_11_2026_11_22_16.csv",
        "20261118_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_03.xlsx",
    ),
    (
        "EXTRACAO_7c1e48207ad35b78304a2398_DISPAROSF-MERCASUL-PREAPROVADO-20261130_"
        "_30_11_2026_11_00_10.csv",
        "20261130_DISPARO_CAMPAIGN_BASE PRE APROVADA_ME-01.xlsx",
    ),
    (
        "EXTRACAO_7c1e4b53ad068eab637d56cb_DISPAROSF-FINPAY-RENTABILIZACAO-20261130"
        "_30_11_2026_14_38_24.csv",
        "20261130_DISPARO_RENTABILIZAÇÃO_FINPAY_01.xlsx",
    ),
]

#: Todas as bases dos exemplos: o concorrente de cada par também está aqui.
BASES_REAIS = [
    "20261113_DISPARO_CAMPAIGN_BASE PRE APROVADA_ME-01.xlsx",
    "20261117_DISPARO_CAMPAIGN_AQUISIÇÃO_MERCASUL_01-SMS.xlsx",
    "20261117_DISPARO_PREAPROVADOS_FINPAY_01.xlsx",
    "20261117_DISPARO_RENTABILIZAÇÃO_FINPAY_01.xlsx",
    "20261118_DISPARO_AVISOVENCD2_FINPAY_01.xlsx",
    "20261118_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_03.xlsx",
    "20261130_DISPARO_ATIVACAO_FINPAY_01.xlsx",
    "20261130_DISPARO_CAMPAIGN_BASE PRE APROVADA_ME-01.xlsx",
    "20261130_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_01.xlsx",
    "20261130_DISPARO_CAMPAIGN_RENTABILIZAÇÃO_MERCASUL_01-SMS.xlsx",
    "20261130_DISPARO_CAMPAIGN_RENTABILIZAÇÃO_MERCASUL_02.xlsx",
    "20261130_DISPARO_RENTABILIZAÇÃO_FINPAY_01.xlsx",
]


def _montar_bases_reais(config, ambiente):
    """Cria todas as bases dos exemplos nas pastas de mês correspondentes."""
    from ccsd_abordagens.nomes import analisar

    for nome in BASES_REAIS:
        data = analisar(nome).data
        pasta = ambiente["raiz"] / f"{data:%Y.%m}"
        criar_base_crm(pasta / nome, [])


@pytest.mark.parametrize("retorno, base", PARES_REAIS)
def test_pares_reais_sao_resolvidos_automaticamente(config, ambiente, retorno, base):
    _montar_bases_reais(config, ambiente)

    resultado = pareamento.procurar(config.pasta_retornos / retorno, config)

    assert resultado.automatico is not None, resultado.assinatura.rotulo
    assert resultado.automatico.caminho.name == base


@pytest.mark.parametrize("retorno, base", PARES_REAIS_APROXIMADOS)
def test_pares_reais_aproximados_vem_em_primeiro_no_menu(config, ambiente, retorno, base):
    _montar_bases_reais(config, ambiente)

    resultado = pareamento.procurar(config.pasta_retornos / retorno, config)

    assert resultado.automatico is None, "não deve gravar sem o analista confirmar"
    assert resultado.candidatas, resultado.assinatura.rotulo
    assert resultado.candidatas[0].caminho.name == base


def test_data_restringe_as_candidatas_e_evita_par_de_outro_dia(config, ambiente):
    """Nos 10 pares reais a data sempre bate: ela filtra, não só pontua."""
    _montar_bases_reais(config, ambiente)
    retorno = (
        "EXTRACAO_7c1e4b53ad068eab637d56cb_DISPAROSF-FINPAY-RENTABILIZACAO-20261130"
        "_30_11_2026_14_38_24.csv"
    )

    resultado = pareamento.procurar(config.pasta_retornos / retorno, config)

    assert resultado.restrito_por_data
    assert all(c.data_igual for c in resultado.candidatas)
    nomes = [c.caminho.name for c in resultado.candidatas]
    assert "20261117_DISPARO_RENTABILIZAÇÃO_FINPAY_01.xlsx" not in nomes


def test_nome_sem_relacao_nao_viar_par_automatico(config, ambiente):
    """AVISOVENCD2 x RENTABILIZACAO: nomes sem relação, decisão só do analista."""
    _montar_bases_reais(config, ambiente)
    retorno = (
        "EXTRACAO_7c1e460857b139561e380176_DISPAROSF-FINPAY-RENTABILIZACAO-20261118"
        "_18_11_2026_14_17_23.csv"
    )

    resultado = pareamento.procurar(config.pasta_retornos / retorno, config)

    assert resultado.automatico is None


def test_busca_nao_varre_o_mes_anterior_quando_o_mes_da_data_resolve(config, ambiente):
    """Varrer uma pasta de mês na rede custa segundos: só amplia se precisar."""
    outubro = ambiente["raiz"] / "2026.10"
    criar_base_crm(outubro / "20261015_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])
    criar_base_crm(ambiente["mes"] / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])

    nome = (
        "EXTRACAO_abc123def4567890_DISPAROSF-FINPAY-ATIVACAO-02-2026"
        "_30_11_2026_15_15_22.csv"
    )
    resultado = pareamento.procurar(config.pasta_retornos / nome, config)

    assert resultado.assinatura.data_presumida
    assert resultado.automatico is not None
    assert resultado.pastas_pesquisadas == (ambiente["mes"],)


def test_busca_amplia_para_o_mes_anterior_na_virada_de_mes(config, ambiente):
    """Retorno exportado em 01/12 pode ser de uma base de 30/11."""
    dezembro = ambiente["raiz"] / "2026.12"
    dezembro.mkdir()
    base = criar_base_crm(ambiente["mes"] / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx", [])

    nome = (
        "EXTRACAO_abc123def4567890_DISPAROSF-FINPAY-ATIVACAO-02-2026"
        "_01_12_2026_08_30_00.csv"
    )
    resultado = pareamento.procurar(config.pasta_retornos / nome, config)

    assert resultado.automatico is not None
    assert resultado.automatico.caminho == base
    assert ambiente["mes"] in resultado.pastas_pesquisadas
