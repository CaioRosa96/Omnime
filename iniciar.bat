@echo off
setlocal
pushd "%~dp0"

echo ===================================================
echo     Iniciando ACE - Acervo Central de Entretenimento
echo ===================================================
echo.

if exist "%~dp0ACE.exe" (
    start "" "%~dp0ACE.exe" %*
    goto :fim
)

if exist "%~dp0dist\dotnet\ACE\ACE.exe" (
    start "" "%~dp0dist\dotnet\ACE\ACE.exe" %*
    goto :fim
)

where dotnet >nul 2>nul
if errorlevel 1 (
    echo [ERRO] Executavel ACE.exe nao encontrado e .NET SDK 10 nao esta no PATH.
    echo        Instale o .NET 10 SDK ou execute pela pasta dist\dotnet\ACE\ACE.exe.
    echo.
    if not defined ACE_NO_PAUSE pause
    popd
    endlocal
    exit /b 1
)

echo [INFO] Compilando e iniciando ACE (.NET 10 + Avalonia)...
dotnet run --project "%~dp0src\Ace.Desktop\Ace.Desktop.csproj" --configuration Release -- %*
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao iniciar o ACE (.NET 10).
    if not defined ACE_NO_PAUSE pause
    popd
    endlocal
    exit /b 1
)

:fim
popd
endlocal
exit /b 0
