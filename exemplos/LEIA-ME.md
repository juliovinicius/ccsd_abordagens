# Arquivos de exemplo

Esta pasta serve para validar a automação contra arquivos reais. **Nada aqui é
versionado** (o `.gitignore` bloqueia o conteúdo das três subpastas, e também
`*.xlsx` e `*.csv` em qualquer pasta), porque os arquivos contêm CPF de
clientes.

## Onde colocar cada coisa

| Pasta | O que vai nela |
|---|---|
| `retornos/` | Arquivos de retorno exportados da ferramenta de disparo, como saem da plataforma (ex.: `EXTRACAO_7c1e4d75..._DISPAROSF-FINPAY-ATIVACAO-02-20261130_CA_30_11_2026_15_15_22.csv`) |
| `crm_nao_preenchidas/` | Bases CRM com a coluna `GRUPO` ainda **vazia** — a entrada do processo |
| `crm_preenchidas/` | As **mesmas** bases já preenchidas à mão pelo analista — o gabarito da validação |

Para a comparação com o gabarito funcionar, o arquivo em `crm_preenchidas/`
precisa ter **o mesmo nome** do arquivo correspondente em
`crm_nao_preenchidas/`.

## pares_esperados.csv

`pares_esperados.csv` lista os pares retorno -> base já confirmados, no formato
`retorno;base`. É a referência de calibração do pareamento:
`scripts/validar_exemplos.py` confere, para cada linha, se o nome do arquivo
leva à base certa. Linhas iniciadas por `#` são comentário.

**Também não é versionado.** Mesmo sem CPF, os nomes dos arquivos revelam quais
campanhas foram disparadas, para quais parceiros e em que datas. O que vai no
repositório é `pares_esperados.csv.exemplo`, com nomes fictícios: copie-o como
`pares_esperados.csv` e troque pelos pares do seu ambiente.

Sempre que a plataforma mudar o padrão dos nomes, acrescente os novos pares aqui
e rode a validação: ela aponta na hora se algum par deixou de ser reconhecido.

## O que rodar depois de colocar os arquivos

```powershell
# 1. Diagnóstico: mostra delimitador, codificação, cabeçalhos, valores de
#    DISPARO/GRUPO, formato dos CPFs e o resultado do pareamento pelos nomes.
.venv\Scripts\python scripts\inspecionar_exemplos.py

# 2. Validação: roda a automação sobre as bases não preenchidas (em cópias,
#    numa pasta temporária) e compara a coluna GRUPO com o gabarito.
.venv\Scripts\python scripts\validar_exemplos.py
```

O segundo comando termina com código `0` quando o resultado bate 100% com o
gabarito, e lista linha por linha as divergências quando não bate.
