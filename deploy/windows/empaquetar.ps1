<#
.SYNOPSIS
    Genera el paquete de despliegue dist\ValidadorCMDB-<VERSION>.zip y su .sha256.
.DESCRIPTION
    Se ejecuta en el equipo de DESARROLLO (no en el servidor). Hace el paquete de forma
    reproducible a partir de una lista de archivos permitidos:
    1. Copia solo lo que debe viajar al servidor (nunca .env, logs, entornos virtuales ni .git).
    2. Comprueba que estan todos los archivos que la aplicacion y los instaladores necesitan.
    3. Ejecuta las pruebas automaticas SOBRE LA COPIA: si falta un modulo o algo falla,
       no se genera el paquete.
    4. Crea el ZIP (rutas con '/', valido en Windows y Linux) y su suma SHA-256.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\deploy\windows\empaquetar.ps1
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\deploy\windows\empaquetar.ps1 -Python C:\Python313\python.exe -Force
#>
param(
    # Python con las dependencias de requirements-lock.txt instaladas (para las pruebas).
    [string]$Python,
    [string]$Salida,
    [switch]$OmitirPruebas,
    [switch]$Force
)
Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem

$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if (-not $Salida) { $Salida = Join-Path $raiz 'dist' }
if (-not $Python) {
    # Primer Python que funcione y tenga las dependencias (un venv copiado de otro equipo no sirve).
    $candidatos = @('.venv\Scripts\python.exe', '.venv-1\Scripts\python.exe' | ForEach-Object { Join-Path $raiz $_ } |
        Where-Object { Test-Path $_ }) + 'python'
    foreach ($c in $candidatos) {
        try { & $c -c 'import streamlit, pandas, openpyxl' 2>$null | Out-Null } catch { continue }
        if ($LASTEXITCODE -eq 0) { $Python = $c; break }
    }
    if (-not $Python -and -not $OmitirPruebas) {
        throw 'No hay un Python con las dependencias instaladas. Indique uno con -Python.'
    }
}

function Write-Paso([string]$Mensaje, [string]$Color = 'Cyan') { Write-Host $Mensaje -ForegroundColor $Color }

$version = (Get-Content (Join-Path $raiz 'VERSION') -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "VERSION='$version' debe tener el formato MAYOR.MENOR.PARCHE" }
$nombre = "ValidadorCMDB-$version"
$zip = Join-Path $Salida "$nombre.zip"
if ((Test-Path $zip) -and -not $Force) {
    throw "Ya existe $zip. Suba la version en el archivo VERSION o use -Force para regenerarlo."
}

# --- 1. Lista de archivos permitidos ---------------------------------------------------
$incluir = @(
    '*.py', 'VERSION', 'README.md', 'requirements.txt', 'requirements-lock.txt', '.env.example',
    'Dockerfile', 'docker-compose.yml', '.dockerignore', '.gitignore',
    'ui\*.py', 'tests\*.py', 'deploy\*', 'docs\*'
)
$excluirDirs = '(^|\\)(__pycache__|\.venv[^\\]*|venv|env|logs|dist|wheels|tools|\.git|\.claude|\.idea|\.vscode)(\\|$)'
$excluirArchivos = '^(\.env|.*\.pyc|.*\.log|.*_limpio\.(csv|xlsx)|reporte_comparacion\.xlsx|.*\.bak)$'

$staging = Join-Path ([IO.Path]::GetTempPath()) "validadorcmdb-build-$([guid]::NewGuid().ToString('N'))"
$destino = Join-Path $staging $nombre
New-Item -ItemType Directory -Force -Path $destino | Out-Null
try {
    Write-Paso "Preparando $nombre en $staging"
    $archivos = foreach ($patron in $incluir) {
        $dir = Split-Path $patron -Parent
        $filtro = Split-Path $patron -Leaf
        $base = if ($dir) { Join-Path $raiz $dir } else { $raiz }
        if (-not (Test-Path $base)) { continue }
        $recursivo = $patron.EndsWith('\*')   # 'deploy\*' y 'docs\*' incluyen subcarpetas
        Get-ChildItem -Path $base -Filter $filtro -File -Force -Recurse:$recursivo
    }
    $copiados = 0
    foreach ($a in ($archivos | Sort-Object FullName -Unique)) {
        $relativo = $a.FullName.Substring($raiz.Length).TrimStart('\')
        if ($relativo -match $excluirDirs -or $a.Name -match $excluirArchivos) { continue }
        $final = Join-Path $destino $relativo
        New-Item -ItemType Directory -Force -Path (Split-Path $final -Parent) | Out-Null
        Copy-Item $a.FullName $final
        $copiados++
    }

    # --- 2. Archivos imprescindibles ------------------------------------------------------
    $obligatorios = @(
        'app.py', 'configuracion.py', 'seguridad.py', 'run_server.py', 'catalogos.py', 'validators.py',
        'reglas_cmdb.py', 'validacion_base.py', 'VERSION', 'requirements-lock.txt', '.env.example',
        'deploy\iis\web.config.plantilla', 'deploy\windows\parametros.psd1', 'deploy\windows\comun.ps1',
        'deploy\windows\release.ps1', 'deploy\windows\00-verificar-requisitos.ps1',
        'deploy\windows\01-instalar-aplicacion.ps1', 'deploy\windows\02-configurar-iis.ps1',
        'deploy\windows\actualizar.ps1', 'deploy\windows\rollback.ps1',
        'deploy\windows\servicio\ValidadorCMDB.xml.plantilla', 'tests\run_all.py'
    )
    $faltan = @($obligatorios | Where-Object { -not (Test-Path (Join-Path $destino $_)) })
    if ($faltan.Count) { throw "Faltan archivos imprescindibles en el proyecto: $($faltan -join ', ')" }
    if (Get-ChildItem $destino -Recurse -Force -File | Where-Object { $_.Name -eq '.env' }) {
        throw 'El paquete contendria un archivo .env: revise las exclusiones.'
    }
    Write-Paso "$copiados archivos copiados; estan todos los imprescindibles" 'Green'

    # --- 3. Pruebas sobre la copia ----------------------------------------------------------
    if (-not $OmitirPruebas) {
        Write-Paso "Ejecutando las pruebas sobre la copia con $Python"
        $previo = @{ CMDB_ENV_FILE = $env:CMDB_ENV_FILE; LOG_DIR = $env:LOG_DIR }
        # La copia no lleva .env: sin CMDB_ENV_FILE las pruebas usan los valores por defecto.
        Remove-Item Env:\CMDB_ENV_FILE -ErrorAction SilentlyContinue
        $env:LOG_DIR = Join-Path $staging 'logs-pruebas'
        Push-Location $destino
        try {
            # En PowerShell 5.1 el stderr de un programa con 2>&1 se vuelve error si la preferencia es Stop.
            $ErrorActionPreference = 'Continue'
            & $Python -X utf8 -B -m tests.run_all 2>&1 | ForEach-Object { "$_" } |
                Where-Object { $_ -notmatch 'ScriptRunContext|^\s*$' } | Out-Host
            $codigo = $LASTEXITCODE
            $ErrorActionPreference = 'Stop'
            if ($codigo -ne 0) { throw 'Las pruebas fallaron sobre el paquete: no se genera el ZIP.' }
        } finally {
            Pop-Location
            foreach ($k in $previo.Keys) {
                if ($null -eq $previo[$k]) { Remove-Item "Env:\$k" -ErrorAction SilentlyContinue }
                else { Set-Item "Env:\$k" $previo[$k] }
            }
        }
        Get-ChildItem $destino -Recurse -Force -Directory |
            Where-Object { $_.Name -in '__pycache__', 'logs' } | Remove-Item -Recurse -Force
        Write-Paso 'Pruebas correctas sobre el paquete' 'Green'
    }

    # --- 4. ZIP y SHA-256 -------------------------------------------------------------------
    New-Item -ItemType Directory -Force -Path $Salida | Out-Null
    if (Test-Path $zip) { Remove-Item $zip -Force }
    $flujo = [IO.File]::Open($zip, [IO.FileMode]::CreateNew)
    try {
        $archivoZip = New-Object IO.Compression.ZipArchive($flujo, [IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($f in Get-ChildItem $staging -Recurse -Force -File | Where-Object { $_.FullName.StartsWith($destino) } |
                     Sort-Object FullName) {
                $entrada = $f.FullName.Substring($staging.Length).TrimStart('\').Replace('\', '/')
                [IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                    $archivoZip, $f.FullName, $entrada, [IO.Compression.CompressionLevel]::Optimal) | Out-Null
            }
        } finally { $archivoZip.Dispose() }
    } finally { $flujo.Dispose() }
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    Set-Content -Path "$zip.sha256" -Value "$hash  $nombre.zip" -Encoding ASCII
    Write-Paso "Paquete: $zip" 'Green'
    Write-Paso "SHA-256: $hash" 'Green'
} finally {
    Remove-Item -Recurse -Force $staging -ErrorAction SilentlyContinue
}
