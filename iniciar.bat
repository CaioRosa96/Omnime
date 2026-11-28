@echo off
setlocal
pushd "%~dp0"

echo ===================================================
echo     Iniciando Omnime - Gerenciador de Animes
echo ===================================================
echo.

if exist "venv\Scripts\python.exe" goto :validar_venv_existente
goto :detectar_python

:validar_venv_existente
set "VENV_PY_STATUS="
for /f "usebackq delims=" %%S in (`venv\Scripts\python.exe -c "import sys; print('OK' if sys.version_info[:2].__ge__((3, 11)) else 'OLD')" 2^>nul`) do set "VENV_PY_STATUS=%%S"
if /i "%VENV_PY_STATUS%"=="OK" goto :ativar_venv

echo [ERRO] O ambiente virtual existente (venv) esta corrompido ou usa Python inferior a 3.11.
echo        Apague a pasta "venv" na raiz do projeto e execute iniciar.bat novamente.
echo.
if not defined OMNIME_NO_PAUSE pause
popd
endlocal
exit /b 1

:detectar_python
set "PY_CMD="
set "PY_OUTDATED="

set "PY_STATUS="
for /f "usebackq delims=" %%S in (`python -c "import sys; print('OK' if sys.version_info[:2].__ge__((3, 11)) else 'OLD')" 2^>nul`) do set "PY_STATUS=%%S"
if /i "%PY_STATUS%"=="OK" (
    set "PY_CMD=python"
    goto :criar_venv
)
if /i "%PY_STATUS%"=="OLD" set "PY_OUTDATED=python"

set "PY_STATUS="
for /f "usebackq delims=" %%S in (`py -3 -c "import sys; print('OK' if sys.version_info[:2].__ge__((3, 11)) else 'OLD')" 2^>nul`) do set "PY_STATUS=%%S"
if /i "%PY_STATUS%"=="OK" (
    set "PY_CMD=py -3"
    goto :criar_venv
)
if /i "%PY_STATUS%"=="OLD" (
    if not defined PY_OUTDATED set "PY_OUTDATED=py -3"
)

if defined PY_OUTDATED goto :erro_python_antigo
goto :erro_python_ausente

:erro_python_antigo
echo [ERRO] Versao do Python incompativel (requerido: Python 3.11 ou superior).
for /f "delims=" %%V in ('%PY_OUTDATED% --version 2^>^&1') do echo        Versao detectada: %%V
echo        Baixe a versao 3.11 ou superior em: https://www.python.org/downloads/
echo        Ou instale via terminal: winget install --id Python.Python.3.12 --exact
echo.
if not defined OMNIME_NO_PAUSE pause
popd
endlocal
exit /b 1

:erro_python_ausente
echo [ERRO] Python 3.11 ou superior nao foi encontrado no sistema.
echo        O atalho da Microsoft Store (WindowsApps\python.exe) nao substitui uma instalacao real do Python.
echo        Instale o Python 3.11+ em: https://www.python.org/downloads/
echo        IMPORTANTE: marque a opcao "Add python.exe to PATH" durante a instalacao.
echo        Alternativa via terminal: winget install --id Python.Python.3.12 --exact
echo.
if not defined OMNIME_NO_PAUSE pause
popd
endlocal
exit /b 1

:criar_venv
for /f "delims=" %%V in ('%PY_CMD% --version 2^>^&1') do echo [INFO] Python detectado: %%V
echo [INFO] Criando ambiente virtual...
%PY_CMD% -m venv venv
if errorlevel 1 (
    echo [ERRO] Falha ao criar o ambiente virtual ^(venv^).
    echo        Verifique permissoes da pasta e a instalacao do Python.
    echo.
    if not defined OMNIME_NO_PAUSE pause
    popd
    endlocal
    exit /b 1
)

:ativar_venv
if not exist "venv\Scripts\activate.bat" (
    echo [ERRO] Script de ativacao do ambiente virtual nao encontrado: venv\Scripts\activate.bat
    echo        Apague a pasta "venv" e execute iniciar.bat novamente.
    echo.
    if not defined OMNIME_NO_PAUSE pause
    popd
    endlocal
    exit /b 1
)

echo [INFO] Ativando ambiente virtual...
call venv\Scripts\activate.bat

fc /b requirements.txt venv\.req_cache >nul 2>&1
if errorlevel 1 (
    echo [INFO] Instalando/atualizando dependencias...
    pip install -r requirements.txt
    if errorlevel 1 (
        echo [AVISO] Falha SSL detectada. Tentando contingencia para rede corporativa...
        pip install --trusted-host pypi.org --trusted-host pypi.python.org --trusted-host files.pythonhosted.org -r requirements.txt
        if errorlevel 1 (
            echo [ERRO] Falha ao instalar dependencias de requirements.txt.
            echo.
            if not defined OMNIME_NO_PAUSE pause
            popd
            endlocal
            exit /b 1
        )
    )
    copy /y requirements.txt venv\.req_cache >nul
) else (
    echo [INFO] Dependencias atualizadas. Pulando instalacao...
)

echo.
if exist "C:\Program Files\MPC-HC\mpc-hc64.exe" (
    echo [INFO] MPC-HC detectado na instalacao padrao do sistema.
) else if exist "bin\mpc-hc\mpc-hc64.exe" (
    echo [INFO] MPC-HC portatil detectado em bin\mpc-hc\.
) else (
    echo [AVISO] MPC-HC nao detectado no caminho padrao. Configure em Config se necessario.
)

if not exist .env (
    if exist .env.example (
        echo [INFO] Arquivo .env nao encontrado; usando .env.example como referencia ate salvar configuracoes.
    )
)

echo.
echo [INFO] Iniciando aplicacao Omnime...
python Omnime.py %*

if not defined OMNIME_NO_PAUSE pause
popd
endlocal
