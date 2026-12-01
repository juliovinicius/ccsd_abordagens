# Instala a automacao na maquina do analista.
#
# O EDR corporativo (Apex One) apaga executaveis colocados na unidade de rede
# alguns segundos depois da copia, sem avisar. Por isso o executavel fica na
# maquina, em %LOCALAPPDATA%\ccsd_abordagens, e tudo o mais (config.ini,
# retornos, processados, backups, logs) continua na rede.
#
# Uso:
#   .\scripts\instalar_local.ps1
#   .\scripts\instalar_local.ps1 -Exe "\\caminho\ccsd_abordagens.exe"
param(
    [string]$Exe,
    [string]$Automacao = "V:\Comercial\CRM\2. Campanhas\2. Disparo de Campanhas\Automação - Abordagens",
    [switch]$SemAtalhoNaRede
)
$ErrorActionPreference = "Stop"

if (-not $Exe) {
    $Exe = Join-Path (Split-Path -Parent $PSScriptRoot) "dist\ccsd_abordagens.exe"
}
if (-not (Test-Path -LiteralPath $Exe)) {
    throw "Executavel nao encontrado: $Exe`nGere com .\scripts\build_exe.ps1 ou informe -Exe."
}
if (-not (Test-Path -LiteralPath $Automacao)) {
    throw "Pasta da automacao nao encontrada na rede:`n  $Automacao`nConecte a unidade de rede e tente de novo."
}

$destino = Join-Path $env:LOCALAPPDATA "ccsd_abordagens"
New-Item -ItemType Directory -Path $destino -Force | Out-Null
$exeLocal = Join-Path $destino "ccsd_abordagens.exe"
Copy-Item -LiteralPath $Exe -Destination $exeLocal -Force
Write-Host "Executavel instalado em: $exeLocal" -ForegroundColor Green

$config = Join-Path $Automacao "config.ini"
if (-not (Test-Path -LiteralPath $config)) {
    $modelo = Join-Path $Automacao "config.ini.exemplo"
    if (Test-Path -LiteralPath $modelo) {
        Copy-Item -LiteralPath $modelo -Destination $config
        Write-Host "config.ini criado na rede a partir do modelo." -ForegroundColor Yellow
    } else {
        throw "Nao achei config.ini nem config.ini.exemplo em $Automacao"
    }
}

# O atalho aponta para o executavel local, mas manda ler o config.ini da rede:
# assim as pastas de trabalho (retornos, logs, backups) ficam todas na rede.
function New-AtalhoCcsd {
    param([string]$Caminho)
    $shell = New-Object -ComObject WScript.Shell
    $atalho = $shell.CreateShortcut($Caminho)
    $atalho.TargetPath = $exeLocal
    $atalho.Arguments = '--config "' + $config + '"'
    $atalho.WorkingDirectory = $destino
    $atalho.Description = "Preenchimento automatico da coluna GRUPO das bases CRM de disparo"
    $atalho.Save()
}

$nomeAtalho = "Abordagens CRM.lnk"
$naArea = Join-Path ([Environment]::GetFolderPath("Desktop")) $nomeAtalho
New-AtalhoCcsd -Caminho $naArea
Write-Host "Atalho criado na Area de Trabalho: $naArea" -ForegroundColor Green

if (-not $SemAtalhoNaRede) {
    $naRede = Join-Path $Automacao $nomeAtalho
    try {
        New-AtalhoCcsd -Caminho $naRede
        Write-Host "Atalho criado na pasta de rede: $naRede" -ForegroundColor Green
        Write-Host "  (o atalho so funciona em maquinas onde esta instalacao ja foi feita)" -ForegroundColor DarkGray
    } catch {
        Write-Host "Nao foi possivel criar o atalho na rede: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "Pronto. Confira antes de usar de verdade:" -ForegroundColor Cyan
Write-Host "  & '$exeLocal' --config '$config' --simular"
