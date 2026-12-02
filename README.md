# ccsd_abordagens

Preenchimento automático da coluna `GRUPO` das bases CRM de disparo, cruzando-as
com os arquivos de retorno da ferramenta de disparo.

O que antes era feito à mão, base por base, passa a ser um duplo clique: o
programa descobre sozinho qual retorno pertence a qual base CRM (pelo nome dos
arquivos), classifica cada CPF, mostra um resumo, pede confirmação e grava.

| Situação da linha | Valor gravado em `GRUPO` |
|---|---|
| `DISPARO` = Controle | `CONTROLE` |
| `DISPARO` = Ação **e** CPF presente no retorno | `COM ABORDAGEM` |
| `DISPARO` = Ação **e** CPF ausente do retorno | `SEM ABORDAGEM` |

---

## Parte 1 — Para o analista

### Como usar no dia a dia

1. Exporte os arquivos de abordagem na plataforma de disparo (um por campanha).
2. Copie os `.csv` exportados para a pasta **`retornos`**, dentro de
   `...\2. Disparo de Campanhas\Automação - Abordagens\`.
3. Dê duplo clique em **`Abordagens CRM.bat`** (na mesma pasta).
4. Confira o resumo na tela e responda `S` para gravar.
5. Pronto. Os retornos já usados vão para `processados\<data>_<hora>\` — uma
   pasta por execução, com data e hora, para que duas rodadas no mesmo dia não
   se misturem.

Na primeira vez numa máquina nova, o programa avisa se faltar instalar o
Python (instalação simples, sem precisar de administrador — ele mostra como).
Fora isso, não há nada a instalar nem a configurar: tudo o que a automação
precisa está na pasta da rede.

### O que aparece na tela

```
==============================================================================
 Resumo do que será gravado
==============================================================================
Base CRM                                         COM     SEM   CONTR   TOTAL
------------------------------------------------------------------------------
20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx       1.204     318     402   1.924
    <- EXTRACAO_7c1e4d75..._CA_30_11_2026_15_15_22.csv  (1.204 CPF(s) no retorno)
------------------------------------------------------------------------------
TOTAL (1 base(s))                              1.204     318     402   1.924

Gravar o preenchimento em 1 base(s)? [S/N]:
```

Se algum retorno não puder ser ligado a uma base com certeza, o programa mostra
as bases parecidas e pergunta qual é a correta:

```
 Retorno sem par automático: EXTRACAO_..._DISPAROSF-FINPAY-ATIVACAO-20261130_CA_....csv
   Assinatura lida ...: 20261130 | ATIVACAO+FINPAY
   Motivo ............: nenhum par exato
   Candidatas:
     1) nota 0.84  FINPAY - Ativação\20261130_DISPARO_ATIVACAO_FINPAY_02.xlsx
        só na base: 2
     P) pular (mantém o retorno na pasta de entrada)
     N) mover o retorno para a pasta nao_identificados
   Escolha [P/N/1]:
```

### Pastas usadas

Tudo fica em `...\2. Disparo de Campanhas\Automação - Abordagens\`:

| Pasta | Para que serve |
|---|---|
| `retornos\` | Onde **você** coloca os arquivos exportados da ferramenta de disparo |
| `processados\<data>_<hora>\` | Retornos que já foram usados com sucesso, numa pasta por execução |
| `nao_identificados\` | Retornos que você mandou separar por não saber a base |
| `backups\<data>_<hora>\` | Cópia de cada base CRM **antes** de ser alterada, na pasta da mesma execução |
| `logs\` | `abordagens_<data>.log` (detalhe da execução) e `historico.csv` (uma linha por base processada) |

As bases CRM continuam onde sempre estiveram: `...\2. Disparo de Campanhas\AAAA.MM\<pasta da segmentação>\`.

### Quando algo não é processado

O programa nunca "chuta". Se houver qualquer dúvida, ele **não grava** e deixa o
arquivo de retorno na pasta `retornos`, para você conferir. Os motivos possíveis:

| Aviso na tela | O que significa | O que fazer |
|---|---|---|
| `JA_PREENCHIDA` | A base CRM já tem a coluna `GRUPO` preenchida | Algo saiu diferente do combinado nesse disparo: confira a base à mão. O retorno continua na pasta como sinal de alerta |
| `EM_USO` | A base está aberta no Excel (por você ou por outra pessoa) | Feche a planilha e rode de novo |
| `SEM_PAR` | Nenhuma base combina com o nome do retorno | Confira o nome do arquivo exportado e o nome da base |
| `BASE_EM_CONFLITO` | Dois retornos apontam para a mesma base CRM | Veja qual é o retorno certo e deixe só ele na pasta |
| `RETORNO_VAZIO` | O arquivo não tem nenhum CPF válido na coluna `IDPESSOA` | Exporte novamente na plataforma |
| `COLUNAS_FALTANDO` | A base não tem `CPF`, `DISPARO` ou `GRUPO` no cabeçalho | Corrija o cabeçalho da base (linha 1) |
| `RETORNO_INVALIDO` | O arquivo não pôde ser lido (vazio, sem cabeçalho) | Exporte novamente |

### Dúvidas comuns

- **Posso rodar duas vezes no mesmo dia?** Sim. Os retornos já usados saíram da
  pasta, então nada é reprocessado.
- **Dá para ver o que vai acontecer sem gravar?** Sim: use o
  **`Abordagens CRM (simulacao).bat`**, que mostra tudo e não altera arquivo
  nenhum.
- **Como desfazer?** A base original do dia está em `backups\<data>\`.
- **A unidade V: não está conectada.** O programa avisa e encerra sem fazer nada;
  reconecte a unidade de rede e rode de novo.

---

## Parte 2 — Para quem mantém o código

### Estrutura

```
scripts/
├── publicar_rede.ps1   publica o pacote na rede (testes + empacotar + copiar)
├── empacotar.py        gera dist/abordagens.pyz (código + openpyxl num arquivo)
├── abordagens.bat      lançador publicado como "Abordagens CRM.bat"
├── build_exe.ps1       executável local (não serve para a rede: ver Implantação)
├── inspecionar_exemplos.py / validar_exemplos.py
└── setup_dev.ps1

src/ccsd_abordagens/
├── app.py          orquestração e interface de console (ponto de entrada real)
├── config.py       leitura do config.ini e resolução dos caminhos
├── log.py          log do dia + historico.csv
├── nomes.py        normalização de texto/CPF e leitura dos nomes de arquivo
├── pareamento.py   cruzamento retorno x base CRM (nota de similaridade)
├── retorno.py      leitura dos CSV de retorno (coluna IDPESSOA)
├── crm.py          leitura/preenchimento/gravação das bases .xlsx
└── arquivos.py     caminho longo (>260 caracteres), bloqueio, backup, arquivamento
```

Dependência de produção: apenas `openpyxl`. Todo o resto é biblioteca padrão.

### Ambiente

```powershell
.\scripts\setup_dev.ps1                 # cria .venv e instala tudo
.venv\Scripts\python -m pytest          # 108 testes
.venv\Scripts\python -m ccsd_abordagens --simular --config config.ini.exemplo
.\scripts\publicar_rede.ps1 -Destino "<pasta da rede>"   # publica (ver Implantação)
.\scripts\build_exe.ps1                 # executável local, opcional (ver Implantação)
```

### Como o pareamento funciona

O pareamento é **exclusivamente pelo nome do arquivo** — o conteúdo nunca decide
nada (durante a calibração ficou provado que dois disparos diferentes para o
mesmo público pequeno geram CPFs idênticos, então conteúdo engana).

Os dois nomes descrevem o mesmo disparo de formas diferentes:

```
retorno: EXTRACAO_7c1e471968c24a672f491287_DISPAROSF-MERCASUL-ESTIMULO-01-20261130__30_11_2026_10_34_48.csv
base:    20261130_DISPARO_CAMPAIGN_ESTÍMULO_MERCASUL_01.xlsx
```

`nomes.analisar()` reduz cada nome a uma **assinatura** (data + conjunto de tokens):

1. normaliza (maiúsculas, sem acento) e corta o timestamp final (`_30_11_2026_10_34_48`);
2. descarta o ruído: os dois prefixos de exportação (`EXTRACAO_` e
   `Exportao_de_Pblico_`, este último deixando `DE`/`EXPORTAO`/`PBLICO`), o
   boilerplate (`DISPAROSF`, `DISPARO`, `CAMPAIGN`, `CAMP`, `CA`), os canais
   (`SMS`, `EMK`, `PUSH`...) e os hashes hexadecimais longos;
3. separa a data (`20261130`, aceitando também `DDMMAAAA`);
4. o que resta é o conjunto de tokens, com números sem zero à esquerda (`02` ≡ `2`).

Nos dois nomes acima o resultado é o mesmo: `20261130 | ESTIMULO+MERCASUL+1`.

**Truncamento.** A plataforma corta o nome do disparo em 40 caracteres, o que às
vezes engole a data e deixa um resto (`...-RENTABILIZACAO-01-20261`). Esses
restos são descartados e a data cai para o timestamp de exportação; quando isso
acontece, a busca inclui também a pasta do mês anterior, porque um retorno
exportado em 01/12 pode ser de uma base de 30/11.

**A data filtra, não só pontua.** Nos 10 pares reais da calibração a data bateu
em 10 de 10. Então só as bases com a mesma data do retorno são consideradas; se
nenhuma delas servir, a busca reabre para as demais (e o log registra isso).

**Nota de cada candidata:**

```
nota = 0.7 * semelhança + 0.2 * (data igual) + 0.1 * (afinidade com o nome da subpasta)
```

A semelhança não exige tokens iguais, porque o padrão real de nomes não é
uniforme: `ME` x `MERCASUL` (abreviação), `BASE PRE APROVADA` x
`BASEPREAPROVADO` (junção e flexão), `PREAPROVADOS` x `PREAPROVADO` (plural).
`nomes.similaridade_tokens()` compara token a token por igualdade, prefixo,
inclusão e semelhança de cadeia, e pesa principalmente **quanto do retorno a
base explica** — o nome da base costuma ter tokens a mais.

**Só par exato é automático:** mesma data e tokens idênticos, e uma única base
assim. Qualquer outra situação (nenhum exato, mais de um exato, dois retornos
para a mesma base) vai para o menu do console, com as candidatas ranqueadas e a
diferença de cada uma explicada. Nada é gravado por adivinhação.

### O que os arquivos reais mostraram

A calibração usou 12 bases CRM com gabarito preenchido à mão e 31 retornos
(`scripts/validar_exemplos.py`). Resultados:

- **Preenchimento: 10 de 10 bases idênticas ao gabarito**, 177.834 linhas, zero
  divergências — incluindo CPFs gravados como número, com zeros à esquerda.
- **Pareamento: 10 de 10 pares corretos** — 5 resolvidos automaticamente e 5 com
  a base certa em primeiro lugar no menu (notas 0,74-0,85 contra 0,53 da 2ª).
- Estrutura real das bases: aba `Export`, cabeçalho `CPF | GRUPO | DISPARO` na
  linha 1 (ordem diferente da esperada, por isso a busca é por nome), `DISPARO`
  com `Ação`/`Controle` e CPF como número inteiro.
- A coluna de CPF do retorno é **`PESSOA_IDPESSOA`**, não `IDPESSOA` (há também
  uma `..._PESSOA_PUSH_IDUSERCRM`, que não serve).
- Um caso não tem solução por nome: a base `AVISOVENCD2_FINPAY_01` e o retorno
  `FINPAY-RENTABILIZACAO-20261118` não têm nada em comum além de `FINPAY`. Esse
  tipo de disparo sempre vai ao menu — é o motivo de o menu existir.

Para recalibrar depois de qualquer mudança na plataforma, mantenha
`exemplos/pares_esperados.csv` atualizado (`retorno;base`) e rode
`scripts/validar_exemplos.py`. Esse arquivo é local e não vai para o
repositório — os nomes revelam campanhas, parceiros e datas de disparo. O
modelo do formato é `exemplos/pares_esperados.csv.exemplo`.

### Decisões de projeto que valem conhecer

- **Nada de posição fixa.** Colunas são achadas pelo nome normalizado (sem
  acento/caixa/pontuação), em qualquer ordem; os nomes aceitos estão no
  `config.ini`, seção `[colunas]`.
- **Base já preenchida é intocada** e o retorno **não** é arquivado: o arquivo
  parado em `retornos` é o sinal de que aquele disparo precisa de atenção.
- **Backup sempre antes de gravar** (`[comportamento] backup`). O `openpyxl`
  reescreve a planilha e pode descartar o que ele não suporta (gráficos,
  imagens, tabelas dinâmicas, macros). Confirme nas suas bases reais antes de
  desligar.
- **Gravação em dois passos**: salva num `~tmp_...xlsx` na mesma pasta e só então
  substitui o original com `os.replace`, para que uma queda de rede no meio não
  deixe a base corrompida.
- **Caminho longo.** A raiz na rede já tem ~110 caracteres e os nomes das
  extrações passam de 95; `arquivos.longo()` aplica o prefixo `\\?\` em toda
  operação de arquivo, senão o Windows falha com "arquivo não encontrado" ao
  mover para `processados\<data>_<hora>\`.
- **CPF normalizado só em memória** (dígitos, 11 posições com zero à esquerda).
  A célula original nunca é alterada.
- **Uma pasta por execução, não por dia** (`AAAA-MM-DD_HH-MM-SS`), em
  `processados` e em `backups`. O carimbo vem de `execucao.inicio` e é passado
  adiante (`crm.gravar(..., momento)`, `arquivos.arquivar_retorno(..., momento)`),
  **nunca** de um `datetime.now()` dentro da função: com `now()` por arquivo,
  os retornos de uma mesma rodada se espalhariam por pastas com segundos
  diferentes. Antes, com só a data, duas execuções no mesmo dia dividiam a
  pasta e um retorno repetido virava `arquivo_1`, sem dizer de qual rodada era.

### Linha de comando

| Opção | Efeito |
|---|---|
| `--simular` | Calcula e mostra tudo, sem alterar nenhum arquivo |
| `--sem-confirmacao` | Grava sem perguntar; retornos sem par exato são mantidos sem processar |
| `--sem-pausa` | Não espera `Enter` no final (uso automatizado) |
| `--config <caminho>` | Usa outro `config.ini` |
| `--raiz` / `--retornos` | Sobrepõem os caminhos do `config.ini` |
| `--debug` | Log em nível `DEBUG` |

Códigos de saída: `0` tudo certo · `1` concluído com pendências · `2` falha de
gravação · `3` erro de configuração · `130` cancelado.

### Implantação

**Não é possível deixar um executável na unidade de rede.** O EDR corporativo
apaga qualquer `.exe` de `V:\...` entre 2 e 5 segundos depois da cópia, **sem
gerar erro**: o `Copy-Item` termina com sucesso e o arquivo simplesmente
desaparece. Não tente contornar isso renomeando ou compactando o binário —
isso é furar o controle, não implantar. Arquivos `.py`, `.pyz` e `.bat`, por
outro lado, ficam na rede sem problema: o bloqueio é sobre binários, não
sobre automação.

Por isso a automação é publicada como **pacote Python** (`zipapp`), e cada
analista roda com o Python do próprio perfil:

```
...\2. Disparo de Campanhas\Automação - Abordagens\
├── Abordagens CRM.bat              <- o analista clica aqui
├── Abordagens CRM (simulacao).bat  <- mesma coisa, sem gravar
├── abordagens.pyz                  <- 274 KB: o código + o openpyxl dentro
├── config.ini
├── PUBLICADO.txt                   <- versão e data da publicação
└── retornos\ processados\ nao_identificados\ backups\ logs\
```

O `abordagens.pyz` leva o `openpyxl` dentro de si, então **não** é preciso
`pip` nem internet na máquina do analista — só o Python.

**Para publicar uma nova versão** (roda os testes, empacota e copia):

```powershell
.\scripts\publicar_rede.ps1 -Destino "V:\...\Automação - Abordagens"
.\scripts\publicar_rede.ps1 -Destino "<outra pasta>" -SemTestes
```

A pasta de destino **não está no código**: o caminho da rede é informação do
ambiente, não do projeto, e este repositório é público. Para não repetir o
caminho a cada publicação, guarde-o no seu perfil uma única vez e publique sem
argumentos:

```powershell
[Environment]::SetEnvironmentVariable(
    "CCSD_DESTINO_REDE", "V:\...\Automação - Abordagens", "User")
# abra um PowerShell novo e, daí em diante:
.\scripts\publicar_rede.ps1
```

O `-Destino` tem precedência sobre a variável; sem nenhum dos dois o script
para na hora e explica as duas opções. Em qualquer caso ele imprime o destino
escolhido e de onde veio, antes de copiar nada.

A troca do pacote na rede é feita por renomeação no fim da cópia, para que uma
queda de rede no meio não deixe a versão em uso quebrada.

**Na máquina de cada analista, só a primeira vez:** instalar o Python (sem
precisar de administrador). O próprio `.bat` detecta a ausência e explica as
opções — `winget install Python.Python.3.13`, a Microsoft Store, ou o
instalador de python.org com *Install for me only*. Nada mais precisa ser
instalado nem configurado.

Três detalhes do `.bat` que não são óbvios e que se perderiam numa reescrita:

- **`chcp 65001`**: o programa escreve em UTF-8 e, sem trocar a página de
  código, o duplo clique mostra `conferÃªncia` em vez de `conferência`.
- **cache local do pacote**: rodar o `.pyz` direto da rede custa caro, porque o
  Python não pode gravar bytecode dentro do zip e recompila os 193 módulos do
  openpyxl a cada execução, lendo pela rede (107 s contra 53 s). O `.bat`
  mantém uma cópia em `%LOCALAPPDATA%\ccsd_abordagens` e a refaz só quando a
  versão publicada é mais nova.
- **`-I` (modo isolado)**: ignora `PYTHONPATH` e pacotes do perfil do usuário,
  para a automação rodar sempre com as bibliotecas que vieram no pacote.

O caminho do executável (`scripts\build_exe.ps1`, `main.py`) continua no
repositório e funciona para uso local; só não serve para distribuir pela rede
enquanto a política de bloqueio valer.

### Desempenho na rede

Medido com 11 retornos (~40 MB) contra as 198 planilhas de `2026.11`: **~53
segundos**. O que domina o tempo é a rede, não o processamento:

- varrer os nomes das planilhas do mês: ~14 s (fica em cache dentro da execução);
- abrir cada base CRM encontrada: 1 a 11 s, conforme o tamanho (a maior tem
  97 mil linhas);
- ler os CSV de retorno da própria pasta de rede.

Quatro decisões vieram dessa medição:

- **o histórico é gravado em lote**, uma única abertura do `historico.csv` por
  execução. Gravar linha a linha custava ~3 s por linha na rede (35 s de 165);
- **a busca é feita em estágios**: só o mês da data do retorno; o mês anterior
  apenas se a data foi presumida e o primeiro estágio não resolveu; todos os
  meses como último recurso. Ampliar sempre custava mais 47 s;
- **o pacote é um arquivo só.** Publicar o código como ~400 `.py` soltos levava
  mais de dez minutos de cópia e repetiria essa latência em cada execução;
- **não** há pré-leitura "leve" da planilha. Ela aceleraria o caso de base já
  preenchida, mas obrigaria a ler o arquivo duas vezes no caminho normal, que é
  o caso dominante.

### Validação com arquivos reais

Coloque os arquivos de exemplo em `exemplos/` (veja `exemplos/LEIA-ME.md`) e rode:

```powershell
.venv\Scripts\python scripts\inspecionar_exemplos.py   # o que a automação enxerga
.venv\Scripts\python scripts\validar_exemplos.py       # compara com o gabarito
```
