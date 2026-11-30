"""Diagnóstico dos arquivos de exemplo.

Lê o que estiver em ``exemplos/`` e imprime o que a automação enxerga: formato
dos retornos, cabeçalhos e valores reais das bases CRM e o resultado do
pareamento pelo nome dos arquivos. Serve para confirmar as suposições do
código contra os arquivos de verdade, sem alterar nada.

Uso::

    .venv\\Scripts\\python scripts\\inspecionar_exemplos.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from openpyxl import load_workbook  # noqa: E402

from ccsd_abordagens import retorno as leitor_retorno  # noqa: E402
from ccsd_abordagens.arquivos import longo  # noqa: E402
from ccsd_abordagens.nomes import (  # noqa: E402
    analisar,
    normalizar_cabecalho,
    normalizar_cpf,
    normalizar_texto,
)

EXEMPLOS = RAIZ / "exemplos"
PASTAS_CRM = ("crm_nao_preenchidas", "crm_preenchidas")
NOMES_IDPESSOA = ("IDPESSOA", "ID_PESSOA", "CPF")


def titulo(texto: str) -> None:
    print()
    print("=" * 78)
    print(f" {texto}")
    print("=" * 78)


def inspecionar_retornos() -> list:
    pasta = EXEMPLOS / "retornos"
    arquivos = sorted(
        c for c in pasta.glob("*") if c.is_file() and c.name not in {".gitkeep", "LEIA-ME.md"}
    )
    titulo(f"Retornos em exemplos/retornos ({len(arquivos)} arquivo(s))")
    assinaturas = []
    for caminho in arquivos:
        assinatura = analisar(caminho)
        assinaturas.append(assinatura)
        print(f"\n- {caminho.name}")
        print(f"  assinatura ......: {assinatura.rotulo}")
        print(f"  descartados .....: {', '.join(assinatura.tokens_descartados) or '-'}")
        print(f"  data exportação .: {assinatura.data_exportacao}")
        if assinatura.data_presumida:
            print("  AVISO: não há data AAAAMMDD no nome; usando a data da exportação.")
        try:
            dados = leitor_retorno.ler(caminho, NOMES_IDPESSOA)
        except Exception as erro:
            print(f"  ERRO ao ler: {erro}")
            continue
        print(f"  codificação .....: {dados.codificacao}")
        print(f"  delimitador .....: {dados.delimitador!r}")
        print(f"  colunas .........: {', '.join(dados.cabecalho)}")
        print(f"  coluna usada ....: {dados.coluna}")
        print(
            f"  linhas ..........: {dados.linhas} | CPFs únicos: {len(dados.cpfs)} | "
            f"inválidos: {dados.invalidos} | duplicados: {dados.duplicados}"
        )
        amostra = sorted(dados.cpfs)[:3]
        print(f"  amostra de CPFs .: {amostra}")
    return assinaturas


def inspecionar_bases() -> list:
    assinaturas = []
    for nome_pasta in PASTAS_CRM:
        pasta = EXEMPLOS / nome_pasta
        arquivos = sorted(
            c
            for c in pasta.glob("*.xls*")
            if c.is_file() and not c.name.startswith("~$")
        )
        titulo(f"Bases CRM em exemplos/{nome_pasta} ({len(arquivos)} arquivo(s))")
        for caminho in arquivos:
            assinatura = analisar(caminho)
            if nome_pasta == "crm_nao_preenchidas":
                assinaturas.append(assinatura)
            print(f"\n- {caminho.name}")
            print(f"  assinatura ......: {assinatura.rotulo}")
            try:
                _detalhar_base(caminho)
            except Exception as erro:
                print(f"  ERRO ao ler: {erro}")
    return assinaturas


def _detalhar_base(caminho: Path) -> None:
    planilha = load_workbook(longo(caminho), read_only=True, data_only=True)
    try:
        print(f"  abas ............: {', '.join(planilha.sheetnames)}")
        aba = planilha.worksheets[0]
        linhas = aba.iter_rows(values_only=True)
        cabecalho = ["" if c is None else str(c) for c in next(linhas, ())]
        print(f"  cabeçalho (linha 1): {cabecalho}")
        print(f"  normalizado .....: {[normalizar_cabecalho(c) for c in cabecalho]}")

        indices = {normalizar_cabecalho(c): i for i, c in enumerate(cabecalho)}
        i_cpf = indices.get("CPF")
        i_disparo = indices.get("DISPARO")
        i_grupo = indices.get("GRUPO")

        disparos: Counter[str] = Counter()
        grupos: Counter[str] = Counter()
        tipos_cpf: Counter[str] = Counter()
        cpfs_invalidos = 0
        total = 0
        primeiros = []
        for registro in linhas:
            if registro is None or all(c is None or str(c).strip() == "" for c in registro):
                continue
            total += 1
            if i_disparo is not None:
                disparos[str(registro[i_disparo])] += 1
            if i_grupo is not None:
                grupos[str(registro[i_grupo])] += 1
            if i_cpf is not None:
                bruto = registro[i_cpf]
                tipos_cpf[type(bruto).__name__] += 1
                if normalizar_cpf(bruto) is None:
                    cpfs_invalidos += 1
                elif len(primeiros) < 3:
                    primeiros.append(repr(bruto))

        print(f"  linhas de dados .: {total}")
        print(f"  DISPARO .........: {dict(disparos)}")
        print(f"  GRUPO ...........: {dict(grupos)}")
        print(f"  tipos de CPF ....: {dict(tipos_cpf)} | inválidos: {cpfs_invalidos}")
        print(f"  amostra de CPF ..: {primeiros}")

        esperados_disparo = {"ACAO", "CONTROLE"}
        vistos = {normalizar_texto(v) for v in disparos}
        extras = vistos - esperados_disparo
        if extras:
            print(f"  ATENÇÃO: valores de DISPARO fora do esperado: {sorted(extras)}")
        esperados_grupo = {"COM ABORDAGEM", "SEM ABORDAGEM", "CONTROLE", "NONE", ""}
        extras_grupo = {normalizar_texto(v) for v in grupos} - esperados_grupo
        if extras_grupo:
            print(f"  ATENÇÃO: valores de GRUPO fora do esperado: {sorted(extras_grupo)}")
    finally:
        planilha.close()


def conferir_pareamento(retornos: list, bases: list) -> None:
    from ccsd_abordagens.pareamento import pontuar

    titulo("Pareamento retorno x base (pelo nome dos arquivos)")
    if not retornos or not bases:
        print(" Faltam arquivos em exemplos/retornos e/ou exemplos/crm_nao_preenchidas.")
        return
    for assinatura in retornos:
        print(f"\n- {assinatura.nome}")
        candidatas = sorted(
            (pontuar(assinatura, base) for base in bases),
            key=lambda c: (c.exata, c.nota),
            reverse=True,
        )
        exatas = [c for c in candidatas if c.exata]
        if len(exatas) == 1:
            print(f"  PAR AUTOMATICO -> {exatas[0].caminho.name}")
        elif exatas:
            print(f"  AMBIGUO: {len(exatas)} bases com a mesma assinatura")
            for candidata in exatas:
                print(f"    - {candidata.caminho.name}")
        else:
            print("  SEM PAR EXATO. Melhores candidatas:")
            for candidata in candidatas[:3]:
                print(f"    {candidata.nota:.2f}  {candidata.caminho.name}  ({candidata.diferenca})")


def main() -> int:
    if not EXEMPLOS.exists():
        print(f"Pasta não encontrada: {EXEMPLOS}")
        return 1
    retornos = inspecionar_retornos()
    bases = inspecionar_bases()
    conferir_pareamento(retornos, bases)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
