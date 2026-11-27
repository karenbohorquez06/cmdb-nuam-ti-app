# Funciones compartidas por los scripts de despliegue. No se ejecuta solo.
Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$script:LogDespliegue = $null
$script:PaqueteRaiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

function Assert-Administrador {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($id)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Ejecute este script en una consola de PowerShell abierta como Administrador.'
    }
}

function Get-Parametros {
    param([string]$Ruta = (Join-Path $PSScriptRoot 'parametros.psd1'))
    if (-not (Test-Path $Ruta)) { throw "No se encontro el archivo de parametros: $Ruta" }
    $p = Import-PowerShellDataFile -Path $Ruta
    $p.Releases = Join-Path $p.InstallRoot 'releases'
    $p.Current  = Join-Path $p.InstallRoot 'current'
    $p.Config   = Join-Path $p.InstallRoot 'config'
    $p.EnvFile  = Join-Path $p.Config '.env'
    $p.Logs     = Join-Path $p.InstallRoot 'logs'
    $p.Service  = Join-Path $p.InstallRoot 'service'
    $p.IisRoot  = Join-Path $p.InstallRoot 'iis'
    $p.Backups  = Join-Path $p.InstallRoot 'backups'
    $p.Tools    = Join-Path $p.InstallRoot 'tools'
    return $p
}

function Write-Paso {
    param([string]$Mensaje, [string]$Nivel = 'INFO')
    $linea = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Nivel, $Mensaje
    $color = @{ INFO = 'Cyan'; OK = 'Green'; WARN = 'Yellow'; ERROR = 'Red' }[$Nivel]
    Write-Host $linea -ForegroundColor $color
    if ($script:LogDespliegue) { Add-Content -Path $script:LogDespliegue -Value $linea -Encoding UTF8 }
}

function Start-LogDespliegue {
    param($P)
    New-Item -ItemType Directory -Force -Path $P.Logs | Out-Null
    $script:LogDespliegue = Join-Path $P.Logs 'despliegue.log'
}

function Get-VersionPaquete {
    $archivo = Join-Path $script:PaqueteRaiz 'VERSION'
    if (-not (Test-Path $archivo)) { throw "El paquete no tiene archivo VERSION: $archivo" }
    return (Get-Content $archivo -Raw).Trim()
}

function Get-ReleaseActual {
    param($P)
    if (-not (Test-Path $P.Current)) { return $null }
    $destino = (Get-Item $P.Current).Target
    if ($destino -is [array]) { $destino = $destino[0] }
    return $destino
}

function Set-Junction {
    param([string]$Enlace, [string]$Destino)
    if (Test-Path $Enlace) {
        # rmdir elimina la union sin tocar el contenido del destino
        cmd /c rmdir "$Enlace" | Out-Null
    }
    New-Item -ItemType Junction -Path $Enlace -Target $Destino | Out-Null
}

function Test-Salud {
    param([int]$Puerto, [int]$Intentos = 40)
    for ($i = 1; $i -le $Intentos; $i++) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Puerto/_stcore/health" -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200 -and $r.Content.Trim() -eq 'ok') { return $true }
        } catch { }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Get-Archivo {
    # Usa el archivo de <paquete>\tools o de <InstallRoot>\tools si existe; si no, lo descarga.
    # Si se indica el SHA-256 esperado, rechaza cualquier archivo que no coincida.
    param([string]$Url, [string]$Nombre, $P, [string]$Sha256)
    $archivo = $null
    foreach ($dir in @((Join-Path $script:PaqueteRaiz 'tools'), $P.Tools)) {
        $local = Join-Path $dir $Nombre
        if (Test-Path $local) { $archivo = $local; break }
    }
    if (-not $archivo) {
        New-Item -ItemType Directory -Force -Path $P.Tools | Out-Null
        $archivo = Join-Path $P.Tools $Nombre
        Write-Paso "Descargando $Nombre desde $Url"
        try {
            Invoke-WebRequest -Uri $Url -OutFile $archivo -UseBasicParsing
        } catch {
            throw "No se pudo descargar $Nombre. Sin Internet, copie el archivo en $($P.Tools) y reintente. Detalle: $_"
        }
    }
    $hash = (Get-FileHash $archivo -Algorithm SHA256).Hash
    if ($Sha256) {
        if ($hash -ne $Sha256.Trim().ToUpper()) {
            throw "El SHA-256 de $archivo ($hash) no coincide con el esperado en parametros.psd1. No se usa."
        }
        Write-Paso "$Nombre verificado (SHA-256 coincide)" 'OK'
    } else {
        Write-Paso "$Nombre sin SHA-256 esperado en parametros.psd1; hash actual: $hash" 'WARN'
    }
    return $archivo
}

function Invoke-Nativo {
    # Ejecuta un programa externo y falla si su codigo de salida no es 0.
    param([string]$Programa, [string[]]$Argumentos, [string]$Descripcion)
    & $Programa @Argumentos | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$Descripcion fallo con codigo $LASTEXITCODE" }
}

function Wait-EstadoServicio {
    param([string]$Nombre, [string]$Estado, [int]$Segundos = 60)
    $svc = Get-Service -Name $Nombre -ErrorAction SilentlyContinue
    if (-not $svc) { return }
    $svc.WaitForStatus($Estado, [TimeSpan]::FromSeconds($Segundos))
}
