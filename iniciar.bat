@echo off
setlocal
pushd "%~dp0"

echo ===================================================
echo     Iniciando Omnime - Gerenciador de Animes
echo ===================================================
echo.

if not exist venv\ (
    echo [INFO] Criando ambiente virtual...
    python -m venv venv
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

pause
popd
endlocal
