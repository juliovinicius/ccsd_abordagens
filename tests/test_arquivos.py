"""Testes de caminho longo, bloqueio e arquivamento."""

from __future__ import annotations

import sys
from datetime import datetime

import pytest

from ccsd_abordagens import arquivos

so_windows = pytest.mark.skipif(sys.platform != "win32", reason="específico do Windows")


@so_windows
def test_prefixo_de_caminho_longo_e_aplicado(tmp_path):
    assert arquivos.longo(tmp_path / "a.csv").startswith("\\\\?\\")
    assert arquivos.longo("\\\\?\\C:\\ja\\estendido") == "\\\\?\\C:\\ja\\estendido"


@so_windows
def test_caminho_unc_recebe_o_prefixo_correto():
    assert arquivos.longo("\\\\servidor\\share\\base.xlsx") == (
        "\\\\?\\UNC\\servidor\\share\\base.xlsx"
    )


def test_move_arquivo_em_caminho_acima_de_260_caracteres(tmp_path):
    """O caso real: raiz de rede longa + nome de extração longo."""
    profunda = tmp_path
    for parte in ("UNID1000_Comercial_Regiao", "Gestao", "CRM e MKT", "CRM"):
        profunda = profunda / parte
    profunda = profunda / "2. Campanhas" / "2. Disparo de Campanhas" / "Automação - Abordagens"
    origem = profunda / "retornos"
    origem.mkdir(parents=True)

    nome = (
        "EXTRACAO_7c1e4d75cf28a0cd859f78ed_DISPAROSF-FINPAY-ATIVACAO-SEGMENTO-ESPECIAL"
        "-02-20261130_CA_30_11_2026_15_15_22.csv"
    )
    arquivo = origem / nome
    with open(arquivos.longo(arquivo), "w", encoding="utf-8") as fluxo:
        fluxo.write("IDPESSOA\n12345678909\n")

    destino = arquivos.arquivar_retorno(
        arquivo, profunda / "processados", datetime(2026, 11, 30, 15, 15, 22)
    )

    assert len(str(destino)) > 260
    assert arquivos.existe(destino)
    assert not arquivos.existe(arquivo)


def test_nome_ja_existente_recebe_sufixo(tmp_path):
    origem = tmp_path / "retornos"
    origem.mkdir()
    destino = tmp_path / "processados"
    for _ in range(2):
        arquivo = origem / "ret.csv"
        arquivo.write_text("x", encoding="utf-8")
        arquivos.mover_para(arquivo, destino)

    assert sorted(p.name for p in destino.iterdir()) == ["ret.csv", "ret_1.csv"]


def test_backup_vai_para_subpasta_da_execucao(tmp_path):
    arquivo = tmp_path / "base.xlsx"
    arquivo.write_bytes(b"planilha")

    copia = arquivos.fazer_backup(
        arquivo, tmp_path / "backups", datetime(2026, 11, 30, 9, 5, 7)
    )

    assert copia == tmp_path / "backups" / "2026-11-30_09-05-07" / "base.xlsx"
    assert copia.read_bytes() == b"planilha"
    assert arquivo.exists()


def test_duas_execucoes_no_mesmo_dia_nao_se_misturam(tmp_path):
    """Rodar duas vezes no mesmo dia tem que render duas pastas distintas."""
    origem = tmp_path / "retornos"
    origem.mkdir()
    processados = tmp_path / "processados"

    for momento in (datetime(2026, 12, 1, 9, 30, 0), datetime(2026, 12, 1, 16, 45, 12)):
        arquivo = origem / "retorno_do_disparo.csv"
        arquivo.write_text(f"IDPESSOA\n{momento:%H%M%S}\n", encoding="utf-8")
        arquivos.arquivar_retorno(arquivo, processados, momento)

    assert sorted(p.name for p in processados.iterdir()) == [
        "2026-12-01_09-30-00",
        "2026-12-01_16-45-12",
    ]
    # Mesmo nome de arquivo nas duas rodadas, sem o sufixo "_1" que apareceria
    # se as duas execuções compartilhassem a pasta do dia.
    for pasta in processados.iterdir():
        assert [p.name for p in pasta.iterdir()] == ["retorno_do_disparo.csv"]


def test_pasta_da_execucao_usa_o_momento_informado(tmp_path):
    assert arquivos.pasta_da_execucao(tmp_path, datetime(2026, 12, 1, 0, 0, 0)).name == (
        "2026-12-01_00-00-00"
    )


def test_bloqueio_do_excel_e_detectado(tmp_path):
    arquivo = tmp_path / "base.xlsx"
    arquivo.write_bytes(b"planilha")
    assert arquivos.em_uso(arquivo) == (False, "")

    (tmp_path / "~$base.xlsx").write_bytes(b"lock")
    bloqueado, motivo = arquivos.em_uso(arquivo)

    assert bloqueado
    assert "Excel" in motivo
    with pytest.raises(arquivos.ArquivoEmUso):
        arquivos.garantir_gravavel(arquivo)


def test_arquivo_inexistente_nao_e_gravavel(tmp_path):
    bloqueado, motivo = arquivos.em_uso(tmp_path / "nao_existe.xlsx")

    assert bloqueado
    assert motivo


def test_listagem_enxerga_arquivo_com_caminho_longo(tmp_path):
    """Path.glob/is_file devolvem False em silencio acima de 260 caracteres."""
    pasta = tmp_path
    for parte in ("nivel-de-pasta-bem-comprido-para-esticar-o-caminho",) * 3:
        pasta = pasta / parte
    import os

    os.makedirs(arquivos.longo(pasta))
    nome = "EXTRACAO_7c1e4d75cf28a0cd859f78ed_DISPAROSF-FINPAY-ATIVACAO-02-20261130.csv"
    with open(arquivos.longo(pasta / nome), "w", encoding="utf-8") as fluxo:
        fluxo.write("IDPESSOA\n12345678909\n")
    assert len(str(pasta / nome)) > 260

    encontrados = arquivos.listar_arquivos(tmp_path, recursivo=True)

    assert [c.name for c in encontrados] == [nome]
    assert [c.name for c in arquivos.listar_arquivos(pasta)] == [nome]


def test_listagem_de_pasta_inexistente_devolve_vazio(tmp_path):
    assert arquivos.listar_arquivos(tmp_path / "nao_existe") == []
    assert arquivos.listar_pastas(tmp_path / "nao_existe") == []


def test_substituir_tenta_de_novo_quando_o_arquivo_esta_momentaneamente_preso(
    tmp_path, monkeypatch
):
    """Antivírus/rede podem segurar o arquivo por instantes após a gravação."""
    import os as _os

    origem = tmp_path / "novo.xlsx"
    destino = tmp_path / "base.xlsx"
    origem.write_bytes(b"novo")
    destino.write_bytes(b"antigo")

    original = _os.replace
    chamadas = {"n": 0}

    def replace_instavel(a, b):
        chamadas["n"] += 1
        if chamadas["n"] < 3:
            raise PermissionError("em uso")
        return original(a, b)

    monkeypatch.setattr(_os, "replace", replace_instavel)
    monkeypatch.setattr(arquivos.time, "sleep", lambda _: None)

    arquivos.substituir(origem, destino)

    assert chamadas["n"] == 3
    assert destino.read_bytes() == b"novo"
    assert not origem.exists()


def test_substituir_desiste_e_propaga_mantendo_o_original(tmp_path, monkeypatch):
    import os as _os

    origem = tmp_path / "novo.xlsx"
    destino = tmp_path / "base.xlsx"
    origem.write_bytes(b"novo")
    destino.write_bytes(b"antigo")

    monkeypatch.setattr(
        _os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("preso"))
    )
    monkeypatch.setattr(arquivos.time, "sleep", lambda _: None)

    with pytest.raises(PermissionError):
        arquivos.substituir(origem, destino)

    assert destino.read_bytes() == b"antigo"


# --------------------------------------------------------------------------- #
# Configuração: base de resolução dos caminhos relativos
# --------------------------------------------------------------------------- #
def test_caminhos_relativos_saem_da_pasta_do_config_nao_do_executavel(tmp_path):
    """Permite executável local com as pastas de trabalho na rede."""
    from ccsd_abordagens import config as configuracao

    rede = tmp_path / "rede" / "Automação - Abordagens"
    rede.mkdir(parents=True)
    bases = tmp_path / "rede" / "disparos"
    bases.mkdir()
    (rede / "config.ini").write_text(
        "[caminhos]\n"
        f"raiz_disparos = {bases}\n"
        "pasta_retornos = retornos\n"
        "pasta_logs = logs\n",
        encoding="utf-8",
    )

    cfg = configuracao.carregar(rede / "config.ini")

    assert cfg.pasta_retornos == rede / "retornos"
    assert cfg.pasta_logs == rede / "logs"
    assert cfg.raiz_disparos == bases


def test_caminho_absoluto_no_config_e_respeitado(tmp_path):
    from ccsd_abordagens import config as configuracao

    rede = tmp_path / "automacao"
    rede.mkdir()
    outro = tmp_path / "outro_lugar"
    (rede / "config.ini").write_text(
        f"[caminhos]\nraiz_disparos = {tmp_path}\npasta_retornos = {outro}\n",
        encoding="utf-8",
    )

    cfg = configuracao.carregar(rede / "config.ini")

    assert cfg.pasta_retornos == outro
