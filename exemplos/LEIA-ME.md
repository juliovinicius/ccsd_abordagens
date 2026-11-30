# Arquivos de exemplo

Esta pasta serve para validar a automação contra arquivos reais. **Nada aqui é
versionado** (o `.gitignore` bloqueia o conteúdo das três subpastas), porque os
arquivos contêm CPF de clientes.

## Onde colocar cada coisa

| Pasta | O que vai nela |
|---|---|
| `retornos/` | Arquivos de retorno exportados da ferramenta de disparo, como saem da plataforma (ex.: `EXTRACAO_7c1e4d75..._DISPAROSF-FINPAY-ATIVACAO-02-20261130_CA_30_11_2026_15_15_22.csv`) |
| `crm_nao_preenchidas/` | Bases CRM com a coluna `GRUPO` ainda **vazia** — a entrada do processo |
| `crm_preenchidas/` | As **mesmas** bases já preenchidas à mão pelo analista — o gabarito da validação |

Para a comparação com o gabarito funcionar, o arquivo em `crm_preenchidas/`
precisa ter **o mesmo nome** do arquivo correspondente em
`crm_nao_preenchidas/`.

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
