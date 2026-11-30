# Prepara o ambiente de desenvolvimento: cria o .venv e instala as dependencias.
#   .\scripts\setup_dev.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

if (-not (Test-Path ".venv")) {
    Write-Host "Criando ambiente virtual em .venv ..."
    py -m venv .venv
}

$python = Join-Path $raiz ".venv\Scripts\python.exe"
Write-Host "Instalando dependencias ..."
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements-dev.txt
& $python -m pip install -e .

Write-Host ""
Write-Host "Pronto. Comandos uteis:" -ForegroundColor Green
Write-Host "  .venv\Scripts\python -m pytest                        # testes"
Write-Host "  .venv\Scripts\python -m ccsd_abordagens --simular      # execucao sem gravar"
Write-Host "  .venv\Scripts\python scripts\inspecionar_exemplos.py   # diagnostico dos exemplos"
Write-Host "  .\scripts\build_exe.ps1                               # gera o executavel"
