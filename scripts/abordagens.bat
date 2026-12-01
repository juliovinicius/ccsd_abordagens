@echo off
rem ===================================================================
rem  Abordagens CRM - preenchimento automatico da coluna GRUPO
rem
rem  Este arquivo fica na pasta "Automacao - Abordagens", na rede, e e o
rem  que o analista executa (duplo clique). Ele acha o Python do perfil do
rem  usuario e roda o pacote abordagens.pyz, que esta na mesma pasta e leva
rem  dentro de si o codigo e o openpyxl.
rem
rem  Sem acentos de proposito: evita problema de codepage do console.
rem ===================================================================
setlocal
title Abordagens CRM

rem O programa escreve em UTF-8. Sem trocar a pagina de codigo do console, os
rem acentos aparecem embaralhados ("conferAancia") no duplo clique.
chcp 65001 >nul 2>&1

set "AQUI=%~dp0"
set "APP=%AQUI%abordagens.pyz"
set "CFG=%AQUI%config.ini"

if not exist "%APP%" (
    echo.
    echo ERRO: nao encontrei o programa em:
    echo    %APP%
    echo.
    echo Peca para republicar a automacao na rede ^(scripts\publicar_rede.ps1^).
    echo.
    pause
    exit /b 3
)

if not exist "%CFG%" (
    if exist "%AQUI%config.ini.exemplo" (
        copy /y "%AQUI%config.ini.exemplo" "%CFG%" >nul
        echo Criei o config.ini a partir do modelo. Confira os caminhos se algo falhar.
    )
)

rem --- copia local do pacote --------------------------------------------
rem Rodar o .pyz direto da rede custa caro: o Python nao pode gravar o
rem bytecode dentro do zip, entao recompila tudo a cada execucao lendo pela
rem rede. O pacote tem ~270 KB; manter uma copia local e instantaneo e so e
rem refeita quando a versao publicada na rede e mais nova.
set "CACHE=%LOCALAPPDATA%\ccsd_abordagens"
if not exist "%CACHE%" mkdir "%CACHE%" >nul 2>&1
xcopy /d /y /q "%APP%" "%CACHE%\" >nul 2>&1
if exist "%CACHE%\abordagens.pyz" set "APP=%CACHE%\abordagens.pyz"

rem --- procura um Python 3.10 ou mais novo -------------------------------
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"

if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)

if not defined PY (
    echo.
    echo ============================================================
    echo  Falta instalar o Python nesta maquina ^(so a primeira vez^)
    echo ============================================================
    echo.
    echo Nao e preciso ser administrador. Escolha uma opcao:
    echo.
    echo   1^) Microsoft Store: abra a Store, procure "Python 3.13"
    echo      e clique em Instalar.
    echo.
    echo   2^) Pelo terminal:  winget install Python.Python.3.13
    echo.
    echo   3^) python.org/downloads - no instalador, DEIXE MARCADO
    echo      "Add python.exe to PATH" e use "Install for me only".
    echo.
    echo Depois de instalar, feche esta janela e clique aqui de novo.
    echo.
    pause
    exit /b 4
)

rem -I = modo isolado: ignora PYTHONPATH e pacotes do usuario, para rodar
rem sempre com as bibliotecas que vieram publicadas em app\vendor.
%PY% -I "%APP%" --config "%CFG%" %*
set "CODIGO=%ERRORLEVEL%"

endlocal & exit /b %CODIGO%
