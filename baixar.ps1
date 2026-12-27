# Uso: .\baixar.ps1 "https://www.scribd.com/document/123/titulo"
# Na primeira vez cria o ambiente Python e instala o Playwright.
$ErrorActionPreference = 'Stop'
$venv = Join-Path $PSScriptRoot '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$pronto = Join-Path $venv 'instalado.ok'

if (-not (Test-Path $pronto)) {
    Write-Host 'Primeira execucao: instalando dependencias...'
    python -m venv $venv
    & $python -m pip install --quiet -r (Join-Path $PSScriptRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar as dependencias.' }
    New-Item -ItemType File $pronto | Out-Null
}

& $python (Join-Path $PSScriptRoot 'baixar_scribd.py') @args
exit $LASTEXITCODE
