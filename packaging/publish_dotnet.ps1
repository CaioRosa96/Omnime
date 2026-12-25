[CmdletBinding()]
param(
    [string]$Version = "",
    [string]$OutputRoot = "dist\dotnet",
    [switch]$ComInstalador,
    [switch]$PularSmoke,
    [switch]$ReadyToRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RaizProjeto = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PropsPath = Join-Path $RaizProjeto "Directory.Build.props"
$CsprojPath = Join-Path $RaizProjeto "src\Ace.Desktop\Ace.Desktop.csproj"
$IssPath = Join-Path $RaizProjeto "packaging\ace_setup.iss"

if ([string]::IsNullOrWhiteSpace($Version)) {
    [xml]$propsXml = Get-Content -Path $PropsPath -Raw -Encoding UTF8
    $versaoNode = $propsXml.SelectSingleNode("//PropertyGroup/Version")
    if ($null -eq $versaoNode -or [string]::IsNullOrWhiteSpace($versaoNode.InnerText)) {
        throw "Nao foi possivel determinar <Version> em Directory.Build.props."
    }
    $Version = $versaoNode.InnerText.Trim()
}

$OutDir = if ([System.IO.Path]::IsPathRooted($OutputRoot)) {
    $OutputRoot
} else {
    Join-Path $RaizProjeto $OutputRoot
}
$OutDir = [System.IO.Path]::GetFullPath($OutDir)
$AceDistDir = Join-Path $OutDir "ACE"
$ZipPath = Join-Path $OutDir "ACE-v$Version-win64.zip"
$SetupPath = Join-Path $OutDir "ACE-v$Version-Setup.exe"
$SumsPath = Join-Path $OutDir "SHA256SUMS.txt"

Write-Host "[1/6] Limpando diretorio de saida: $OutDir"
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
if (Test-Path $AceDistDir) { Remove-Item -Path $AceDistDir -Recurse -Force }
if (Test-Path $ZipPath) { Remove-Item -Path $ZipPath -Force }
if (Test-Path $SetupPath) { Remove-Item -Path $SetupPath -Force }
if (Test-Path $SumsPath) { Remove-Item -Path $SumsPath -Force }

Write-Host "[2/6] Publicando ACE v$Version (win-x64 self-contained --onedir)..."
$r2rFlag = if ($ReadyToRun) { "true" } else { "false" }
dotnet publish $CsprojPath `
    -c Release `
    -r win-x64 `
    --self-contained true `
    -m:1 `
    -nodeReuse:false `
    -p:PublishReadyToRun=$r2rFlag `
    -p:PublishSingleFile=false `
    -p:IncludeNativeLibrariesForSelfExtract=false `
    -p:DebugType=none `
    -p:DebugSymbols=false `
    -o $AceDistDir

if ($LASTEXITCODE -ne 0) {
    throw "Falha no dotnet publish (exit code $LASTEXITCODE)."
}

Write-Host "[3/6] Copiando LICENSES/ e .env.example e validando restricoes negativas..."
Get-ChildItem -Path $AceDistDir -Recurse -File -Filter "*.pdb" | Remove-Item -Force

$LicensesSrc = Join-Path $RaizProjeto "LICENSES"
$LicensesDst = Join-Path $AceDistDir "LICENSES"
if (-not (Test-Path $LicensesSrc)) {
    throw "Pasta obrigatoria LICENSES nao encontrada na raiz do projeto."
}
Copy-Item -Path $LicensesSrc -Destination $LicensesDst -Recurse -Force

$EnvExampleSrc = Join-Path $RaizProjeto ".env.example"
if (Test-Path $EnvExampleSrc) {
    Copy-Item -Path $EnvExampleSrc -Destination (Join-Path $AceDistDir ".env.example") -Force
}

$BinDir = Join-Path $AceDistDir "bin"
New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
$LeiaMeConteudo = @(
    "ACE — Pasta de Utilitarios Sidecar (Mera Agregacao GPL / LGPLv3)",
    "================================================================",
    "",
    "Coloque aqui ou instale no sistema os utilitarios externos opcionais/recomendados:",
    "- mpc-hc64.exe (ou instalacao padrao do MPC-HC clsid2)",
    "- TradutorLegendas.exe (ou TradutorLegendas26.exe)",
    "- mkvmerge.exe / MKVToolNix",
    "",
    "Esses executaveis rodam em processos separados e nao sao embutidos no ACE.exe."
)
[System.IO.File]::WriteAllLines((Join-Path $BinDir "LEIA-ME.txt"), $LeiaMeConteudo, [System.Text.UTF8Encoding]::new($false))

$Proibidos = Get-ChildItem -Path $AceDistDir -Recurse -File | Where-Object {
    $_.Name -eq ".env" -or
    $_.Name -eq "preferencias.json" -or
    $_.Extension -in @(".db", ".db-wal", ".db-shm", ".pdb")
}
if ($Proibidos) {
    $nomes = ($Proibidos | Select-Object -ExpandProperty FullName) -join "; "
    throw "Arquivos proibidos detectados no pacote publicado: $nomes"
}

$AceExe = Join-Path $AceDistDir "ACE.exe"
if (-not (Test-Path $AceExe)) {
    throw "Executavel ACE.exe nao foi gerado em $AceDistDir."
}

Write-Host "[4/6] Gerando pacote portatil ZIP: $ZipPath"
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $AceDistDir,
    $ZipPath,
    [System.IO.Compression.CompressionLevel]::Optimal,
    $true
)

$Artefatos = [System.Collections.Generic.List[System.IO.FileInfo]]::new()
$Artefatos.Add((Get-Item $ZipPath))

if ($ComInstalador) {
    Write-Host "[5/6] Compilando instalador Inno Setup 6..."
    $isccCmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $isccPath = if ($isccCmd) { $isccCmd.Source } else {
        @(
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
            "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
        ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $isccPath) {
        throw "ISCC.exe (Inno Setup 6) nao encontrado."
    }

    $IconPath = Join-Path $RaizProjeto "src\Ace.Desktop\Assets\ace.ico"
    $isccArgs = @("/DAppVersion=$Version", "/DSourceDir=$AceDistDir", "/DOutputDir=$OutDir")
    if (Test-Path $IconPath) {
        $isccArgs += "/DSetupIcon=$IconPath"
    }
    $isccArgs += $IssPath
    & $isccPath @isccArgs
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $SetupPath)) {
        throw "Falha ao compilar instalador Inno Setup (exit code $LASTEXITCODE)."
    }
    $Artefatos.Add((Get-Item $SetupPath))
} else {
    Write-Host "[5/6] Instalador ignorado (-ComInstalador nao informado)."
}

Write-Host "[6/6] Gerando e validando SHA256SUMS.txt + conteudo ZIP..."
$LinhasSums = foreach ($art in $Artefatos) {
    $hash = (Get-FileHash -Path $art.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $($art.Name)"
}
[System.IO.File]::WriteAllLines($SumsPath, $LinhasSums, [System.Text.UTF8Encoding]::new($false))

$SumsLido = Get-Content -Path $SumsPath -Encoding UTF8
foreach ($art in $Artefatos) {
    $hashReal = (Get-FileHash -Path $art.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $esperado = "$hashReal  $($art.Name)"
    if ($SumsLido -notcontains $esperado) {
        throw "Inconsistencia detectada em SHA256SUMS.txt para $($art.Name)."
    }
    Write-Host ("  OK {0} ({1:N2} MB) -> {2}" -f $art.Name, ($art.Length / 1MB), $hashReal)
}

$zipRead = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
try {
    $entradas = $zipRead.Entries | ForEach-Object { $_.FullName.Replace("\", "/").ToLowerInvariant() }
    if ($entradas -contains "ace/.env" -or ($entradas | Where-Object { $_.EndsWith("/.env") })) {
        throw "Vazamento de .env detectado dentro do pacote ZIP!"
    }
    if ($entradas -notcontains "ace/ace.exe") {
        throw "ACE/ACE.exe ausente no pacote ZIP!"
    }
    if ($entradas -notcontains "ace/licenses/third_party_notices.txt") {
        throw "ACE/LICENSES/THIRD_PARTY_NOTICES.txt ausente no pacote ZIP!"
    }
} finally {
    $zipRead.Dispose()
}

if (-not $PularSmoke) {
    Write-Host "[Smoke] Validando ACE.exe publicado (--mock-check e --check em pasta temporaria isolada)..."
    $TmpSmoke = Join-Path ([System.IO.Path]::GetTempPath()) ("ace_smoke_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $TmpSmoke -Force | Out-Null
    $oldDb = $env:ACE_DB_PATH
    $oldLib = $env:ACE_LIBRARY_DIR
    $oldLog = $env:ACE_LOG_DIR
    $oldQb = $env:QBITTORRENT_PROFILE_DIR
    try {
        $env:ACE_DB_PATH = Join-Path $TmpSmoke "smoke.db"
        $env:ACE_LIBRARY_DIR = Join-Path $TmpSmoke "Biblioteca"
        $env:ACE_LOG_DIR = Join-Path $TmpSmoke "logs"
        $env:QBITTORRENT_PROFILE_DIR = Join-Path $TmpSmoke "qb_profile"

        $mockOut = (& $AceExe --mock-check | Out-String)
        if ($LASTEXITCODE -ne 0 -or $mockOut -notmatch "ACE \(\.NET 10\) Mock Check \[OK\]") {
            throw "Smoke --mock-check falhou no binario publicado. Saida:`n$mockOut"
        }
        Write-Host $mockOut.Trim()

        $checkOut = (& $AceExe --check | Out-String)
        if ($LASTEXITCODE -ne 0 -or $checkOut -notmatch "ACE \(\.NET 10\) Diagnostics \[OK\]") {
            throw "Smoke --check falhou no binario publicado. Saida:`n$checkOut"
        }
        Write-Host $checkOut.Trim()
    } finally {
        $env:ACE_DB_PATH = $oldDb
        $env:ACE_LIBRARY_DIR = $oldLib
        $env:ACE_LOG_DIR = $oldLog
        $env:QBITTORRENT_PROFILE_DIR = $oldQb
        Remove-Item -Path $TmpSmoke -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Write-Host "Publicacao .NET 10 concluida com sucesso em $OutDir."
