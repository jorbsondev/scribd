@echo off
rem De dois cliques e cole o link, ou rode: baixar.bat "link"
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"

if exist ".venv\instalado.ok" goto rodar
echo Primeira execucao: instalando dependencias...
python -m venv .venv || goto erro
"%PY%" -m pip install --quiet -r requirements.txt || goto erro
type nul > ".venv\instalado.ok"

:rodar
"%PY%" baixar_scribd.py %*
set "codigo=%errorlevel%"
goto fim

:erro
echo Falha ao instalar as dependencias.
set "codigo=1"

:fim
echo.
pause
exit /b %codigo%
