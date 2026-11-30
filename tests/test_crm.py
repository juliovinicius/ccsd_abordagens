"""Testes do preenchimento da coluna GRUPO nas bases CRM."""

from __future__ import annotations

from openpyxl import load_workbook
from openpyxl.styles import Font

from ccsd_abordagens import crm
from conftest import criar_base_crm, ler_coluna_grupo

ABORDADOS = frozenset({"12345678909", "11122233344"})


def test_preenche_as_tres_situacoes_do_processo(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "DISPARO" / "20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx",
        [
            ("12345678909", "Ação", None),
            ("99988877766", "Ação", None),
            ("55566677788", "Controle", None),
        ],
    )

    preparo = crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    assert preparo.status == crm.STATUS_GRAVADO
    assert ler_coluna_grupo(base) == ["COM ABORDAGEM", "SEM ABORDAGEM", "CONTROLE"]
    assert (preparo.com_abordagem, preparo.sem_abordagem, preparo.controle) == (1, 1, 1)
    assert preparo.linhas == 3


def test_cpf_com_mascara_ou_numerico_tambem_e_cruzado(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "b.xlsx",
        [("123.456.789-09", "ACAO", None), (12345678909, "ACAO", None)],
    )

    crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    assert ler_coluna_grupo(base) == ["COM ABORDAGEM", "COM ABORDAGEM"]


def test_base_ja_preenchida_e_ignorada_sem_alterar_nada(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "b.xlsx",
        [("12345678909", "Ação", "COM ABORDAGEM"), ("99988877766", "Ação", None)],
    )

    preparo = crm.preparar(base, ABORDADOS, config)

    assert preparo.status == crm.STATUS_JA_PREENCHIDA
    assert not preparo.pode_gravar
    assert "linha 2" in preparo.observacao
    assert ler_coluna_grupo(base) == ["COM ABORDAGEM", None]


def test_coluna_faltando_interrompe_com_mensagem_clara(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "b.xlsx", [("12345678909", "Ação")], cabecalho=("CPF", "DISPARO")
    )

    preparo = crm.preparar(base, ABORDADOS, config)

    assert preparo.status == crm.STATUS_COLUNAS_FALTANDO
    assert "GRUPO" in preparo.observacao


def test_cabecalho_em_ordem_diferente_e_com_acento(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "b.xlsx",
        [("Ação", "12345678909", None)],
        cabecalho=("Disparo", "CPF Cliente", "Grupo"),
    )

    crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    assert ler_coluna_grupo(base) == ["COM ABORDAGEM"]


def test_linhas_inconsistentes_ficam_em_branco_e_sao_contadas(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "b.xlsx",
        [
            ("12345678909", "Ação", None),
            ("", "Ação", None),
            ("99988877766", "", None),
            ("88877766655", "GRUPO X", None),
        ],
    )

    preparo = crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    assert preparo.inconsistencias == 3
    assert ler_coluna_grupo(base) == ["COM ABORDAGEM", None, None, None]
    assert any("não reconhecido" in d for d in preparo.detalhes)


def test_linhas_totalmente_vazias_nao_entram_na_contagem(config, ambiente):
    base = criar_base_crm(
        ambiente["mes"] / "b.xlsx",
        [("12345678909", "Ação", None), (None, None, None), (None, None, None)],
    )

    preparo = crm.preparar(base, ABORDADOS, config)

    assert preparo.linhas == 1


def test_backup_e_criado_antes_de_alterar(config, ambiente):
    base = criar_base_crm(ambiente["mes"] / "b.xlsx", [("12345678909", "Ação", None)])

    crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    copias = list(config.pasta_backups.rglob("b.xlsx"))
    assert len(copias) == 1
    assert ler_coluna_grupo(copias[0]) == [None]


def test_backup_desligado_nao_cria_copia(config, ambiente):
    config.backup = False
    base = criar_base_crm(ambiente["mes"] / "b.xlsx", [("12345678909", "Ação", None)])

    crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    assert list(config.pasta_backups.rglob("*.xlsx")) == []


def test_base_aberta_no_excel_nao_e_tocada(config, ambiente):
    base = criar_base_crm(ambiente["mes"] / "b.xlsx", [("12345678909", "Ação", None)])
    (base.parent / f"~${base.name}").write_bytes(b"lock")

    preparo = crm.preparar(base, ABORDADOS, config)

    assert preparo.status == crm.STATUS_EM_USO
    assert ler_coluna_grupo(base) == [None]


def test_formatacao_da_planilha_e_preservada(config, ambiente):
    base = criar_base_crm(ambiente["mes"] / "b.xlsx", [("12345678909", "Ação", None)])
    planilha = load_workbook(base)
    planilha.worksheets[0]["A1"].font = Font(bold=True)
    planilha.worksheets[0].column_dimensions["A"].width = 42
    planilha.save(base)
    planilha.close()

    crm.gravar(crm.preparar(base, ABORDADOS, config), config)

    planilha = load_workbook(base)
    try:
        aba = planilha.worksheets[0]
        assert aba["A1"].font.bold is True
        assert aba.column_dimensions["A"].width == 42
        assert aba.title == "Base"
    finally:
        planilha.close()


def test_listagem_de_bases_e_recursiva_e_ignora_temporarios(ambiente):
    criar_base_crm(ambiente["mes"] / "FINPAY" / "a.xlsx", [])
    criar_base_crm(ambiente["mes"] / "OUTRO" / "b.xlsx", [])
    (ambiente["mes"] / "~$c.xlsx").write_bytes(b"")
    (ambiente["mes"] / "d.csv").write_text("", encoding="utf-8")

    nomes = sorted(c.name for c in crm.listar_bases(ambiente["mes"]))

    assert nomes == ["a.xlsx", "b.xlsx"]
