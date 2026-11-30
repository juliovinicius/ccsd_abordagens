"""Testes da leitura dos arquivos de retorno da ferramenta de disparo."""

from __future__ import annotations

import pytest

from ccsd_abordagens import retorno
from ccsd_abordagens.retorno import ErroDeRetorno
from conftest import criar_retorno


def test_le_a_coluna_idpessoa_entre_as_cinco_colunas(tmp_path):
    arquivo = criar_retorno(tmp_path / "ret.csv", ["12345678909", "98765432100"])

    dados = retorno.ler(arquivo, ("IDPESSOA",))

    assert dados.cpfs == {"12345678909", "98765432100"}
    assert dados.coluna == "IDPESSOA"
    assert dados.delimitador == ";"
    assert dados.linhas == 2


def test_aceita_virgula_como_delimitador_e_arquivo_ansi(tmp_path):
    arquivo = criar_retorno(
        tmp_path / "ret.csv",
        ["12345678909"],
        delimitador=",",
        codificacao="cp1252",
        cabecalho=("IDCAMPANHA", "IDPESSOA", "CANAL", "DESCRIÇÃO", "STATUS"),
    )

    dados = retorno.ler(arquivo, ("IDPESSOA",))

    assert dados.cpfs == {"12345678909"}
    assert dados.delimitador == ","
    assert dados.codificacao == "cp1252"


def test_normaliza_mascara_zero_a_esquerda_e_ignora_duplicados(tmp_path):
    arquivo = criar_retorno(
        tmp_path / "ret.csv",
        ["123.456.789-09", "12345678909", "1234567890", "", "xxx"],
    )

    dados = retorno.ler(arquivo, ("IDPESSOA",))

    assert dados.cpfs == {"12345678909", "01234567890"}
    assert dados.duplicados == 1
    assert dados.invalidos == 2


def test_nome_da_coluna_pode_variar_de_caixa_e_acento(tmp_path):
    arquivo = criar_retorno(
        tmp_path / "ret.csv",
        ["12345678909"],
        cabecalho=("ID", "Id_Pessoa", "CANAL", "DATA", "STATUS"),
    )

    dados = retorno.ler(arquivo, ("IDPESSOA", "ID_PESSOA"))

    assert dados.cpfs == {"12345678909"}


def test_sem_a_coluna_de_cpf_o_erro_mostra_o_cabecalho_lido(tmp_path):
    arquivo = tmp_path / "ret.csv"
    arquivo.write_text("IDCAMPANHA;CANAL;STATUS\n1;SMS;OK\n", encoding="utf-8")

    with pytest.raises(ErroDeRetorno) as erro:
        retorno.ler(arquivo, ("IDPESSOA",))

    assert "IDCAMPANHA" in str(erro.value)


def test_arquivo_vazio_e_recusado(tmp_path):
    arquivo = tmp_path / "ret.csv"
    arquivo.write_text("", encoding="utf-8")

    with pytest.raises(ErroDeRetorno):
        retorno.ler(arquivo, ("IDPESSOA",))


def test_lista_somente_as_extensoes_configuradas_e_ignora_temporarios(tmp_path):
    (tmp_path / "a.csv").write_text("IDPESSOA\n1\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("IDPESSOA\n1\n", encoding="utf-8")
    (tmp_path / "c.xlsx").write_text("", encoding="utf-8")
    (tmp_path / "~$d.csv").write_text("", encoding="utf-8")

    nomes = [c.name for c in retorno.listar(tmp_path, (".csv", ".txt"))]

    assert nomes == ["a.csv", "b.txt"]
