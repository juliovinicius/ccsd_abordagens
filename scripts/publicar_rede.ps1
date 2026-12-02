# Publica a automacao na pasta de rede, sem executavel.
#
# O EDR da empresa apaga .exe na unidade de rede, mas .pyz e .bat ficam la sem
# problema. Entao o codigo vai publicado como um pacote Python (zipapp) e cada
# analista roda com o Python do proprio perfil, clicando no .bat.
#
# O pacote leva o openpyxl dentro de si: nao precisa de pip nem de internet na
# maquina do analista.
#
# A pasta de destino nao fica no codigo: o caminho da rede e informacao do
# ambiente, nao do projeto (este repositorio e publico). Informe por uma das
# duas vias abaixo, nesta ordem de precedencia.
#
# Uso:
#   .\scripts\publicar_rede.ps1 -Destino "V:\...\Automacao - Abordagens"
#
#   # ou, para nao repetir o caminho a cada publicacao, uma vez por perfil:
#   [Environment]::SetEnvironmentVariable(
#       "CCSD_DESTINO_REDE", "V:\...\Automacao - Abordagens", "User")
#   # (abra um PowerShell novo depois disso) e entao:
#   .\scripts\publicar_rede.ps1
param(
    [string]$Destino,
    [switch]$SemTestes
)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

if ($Destino) {
    $origemDoDestino = "parametro -Destino"
} elseif ($env:CCSD_DESTINO_REDE) {
    $Destino = $env:CCSD_DESTINO_REDE
    $origemDoDestino = "variavel de ambiente CCSD_DESTINO_REDE"
} else {
    throw @"
Pasta de destino nao informada.

Passe o caminho no parametro:
  .\scripts\publicar_rede.ps1 -Destino "V:\...\Automacao - Abordagens"

Ou guarde-o no seu perfil, uma unica vez, para publicar sem argumentos:
  [Environment]::SetEnvironmentVariable(
      "CCSD_DESTINO_REDE", "V:\...\Automacao - Abordagens", "User")
  (abra um PowerShell novo em seguida)
"@
}

if (-not (Test-Path -LiteralPath $Destino)) {
    throw "Pasta de destino nao encontrada ($origemDoDestino):`n  $Destino`nConecte a unidade de rede e confira o caminho."
}
Write-Host "Destino ($origemDoDestino):`n  $Destino" -ForegroundColor DarkGray
$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Ambiente virtual nao encontrado. Rode primeiro: .\scripts\setup_dev.ps1"
}

if (-not $SemTestes) {
    Write-Host "Rodando os testes antes de publicar ..." -ForegroundColor Cyan
    & $python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Os testes falharam; publicacao abortada." }
}

Write-Host "Empacotando ..." -ForegroundColor Cyan
& $python (Join-Path $raiz "scripts\empacotar.py")
if ($LASTEXITCODE -ne 0) { throw "Falha ao empacotar." }

$pacote = Join-Path $raiz "dist\abordagens.pyz"
if (-not (Test-Path -LiteralPath $pacote)) { throw "Pacote nao encontrado: $pacote" }

# Copia para um nome temporario e troca no fim: se a rede cair no meio, a
# versao em uso continua inteira.
$alvo = Join-Path $Destino "abordagens.pyz"
$temporario = Join-Path $Destino "abordagens.pyz.novo"
Copy-Item -LiteralPath $pacote -Destination $temporario -Force
if (Test-Path -LiteralPath $alvo) { Remove-Item -LiteralPath $alvo -Force }
Rename-Item -LiteralPath $temporario -NewName "abordagens.pyz"

$bat = Join-Path $raiz "scripts\abordagens.bat"
Copy-Item -LiteralPath $bat -Destination (Join-Path $Destino "Abordagens CRM.bat") -Force

# Versao de simulacao: mesma coisa, com --simular, para conferir sem gravar.
$simulacao = (Get-Content -LiteralPath $bat -Raw).
    Replace('%PY% -I "%APP%" --config "%CFG%" %*', '%PY% -I "%APP%" --config "%CFG%" --simular %*').
    Replace('title Abordagens CRM', 'title Abordagens CRM (simulacao)')
[System.IO.File]::WriteAllText(
    (Join-Path $Destino "Abordagens CRM (simulacao).bat"), $simulacao, [System.Text.Encoding]::ASCII)

if (-not (Test-Path -LiteralPath (Join-Path $Destino "config.ini.exemplo"))) {
    Copy-Item -LiteralPath (Join-Path $raiz "config.ini.exemplo") -Destination $Destino -Force
}

$versao = (Select-String -LiteralPath (Join-Path $raiz "src\ccsd_abordagens\__init__.py") `
    -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
@"
Automacao de abordagens - versao $versao
publicado em $(Get-Date -Format 'yyyy-MM-dd HH:mm') por $env:USERNAME ($env:COMPUTERNAME)

Para usar: duplo clique em "Abordagens CRM.bat".
Primeira vez numa maquina nova: o .bat avisa se faltar instalar o Python.
"@ | Out-File -FilePath (Join-Path $Destino "PUBLICADO.txt") -Encoding utf8

# Restos de publicacoes antigas que usavam pasta de arquivos soltos.
foreach ($velho in @("app", "app.novo", "app.antigo")) {
    $p = Join-Path $Destino $velho
    if (Test-Path -LiteralPath $p) {
        Remove-Item -LiteralPath $p -Recurse -Force
        Write-Host "  removido resto de publicacao antiga: $velho" -ForegroundColor DarkGray
    }
}

$tamanho = [math]::Round((Get-Item -LiteralPath $alvo).Length / 1MB, 2)
Write-Host ""
Write-Host "Publicado em: $Destino" -ForegroundColor Green
Write-Host "  abordagens.pyz                 $tamanho MB (codigo + openpyxl, um arquivo)"
Write-Host "  Abordagens CRM.bat             <- o analista clica aqui"
Write-Host "  Abordagens CRM (simulacao).bat <- mostra o que faria, sem gravar"
Write-Host ""
Write-Host "Na maquina de cada analista, so a primeira vez: instalar o Python" -ForegroundColor Cyan
Write-Host "  winget install Python.Python.3.13      (ou pela Microsoft Store)"
Write-Host "O proprio .bat avisa e explica se o Python estiver faltando."
