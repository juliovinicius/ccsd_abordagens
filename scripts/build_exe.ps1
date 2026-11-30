# Gera o executavel unico (dist\ccsd_abordagens.exe) com o PyInstaller.
# O interpretador Python vai embutido: a maquina do analista nao precisa de nada instalado.
#   .\scripts\build_exe.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Ambiente virtual nao encontrado. Rode primeiro: .\scripts\setup_dev.ps1"
}

Write-Host "Rodando os testes antes de empacotar ..." -ForegroundColor Cyan
& $python -m pytest
if ($LASTEXITCODE -ne 0) { throw "Os testes falharam; build abortado." }

Write-Host "Gerando o executavel ..." -ForegroundColor Cyan
& $python -m PyInstaller `
    --onefile `
    --console `
    --clean `
    --noconfirm `
    --name ccsd_abordagens `
    --paths src `
    --hidden-import openpyxl `
    --collect-submodules openpyxl `
    --specpath build `
    --distpath dist `
    --workpath build\work `
    main.py
if ($LASTEXITCODE -ne 0) { throw "Falha no PyInstaller." }

$exe = Join-Path $raiz "dist\ccsd_abordagens.exe"
$tamanho = [math]::Round((Get-Item $exe).Length / 1MB, 1)

Write-Host ""
Write-Host "Executavel gerado: $exe ($tamanho MB)" -ForegroundColor Green
Write-Host ""
Write-Host "Implantacao na rede:"
Write-Host "  1. Crie a pasta '...\2. Disparo de Campanhas\Automacao - Abordagens'"
Write-Host "  2. Copie para la o ccsd_abordagens.exe e o config.ini.exemplo"
Write-Host "  3. Renomeie o config.ini.exemplo para config.ini e confira os caminhos"
Write-Host "  4. Rode uma vez com --simular para conferir antes de gravar de verdade"
