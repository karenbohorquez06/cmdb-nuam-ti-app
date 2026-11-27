<#
.SYNOPSIS
    Respalda la configuracion (.env, web.config, servicio, certificado publico), el historial de
    versiones y el codigo de la version activa (sin entorno virtual) en backups\respaldo-<fecha>.zip.
    Con -IncluirLogs agrega los logs. La aplicacion no tiene base de datos ni guarda archivos de
    usuarios: no hay datos de negocio que respaldar.
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'), [switch]$IncluirLogs)
. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
New-Item -ItemType Directory -Force -Path $P.Backups | Out-Null
$sello = Get-Date -Format 'yyyyMMdd-HHmmss'
$tmp = Join-Path $env:TEMP "validadorcmdb-respaldo-$sello"
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
try {
    if (Test-Path $P.Config) { Copy-Item $P.Config (Join-Path $tmp 'config') -Recurse }
    $wc = Join-Path $P.IisRoot 'web.config'
    if (Test-Path $wc) {
        New-Item -ItemType Directory -Force -Path (Join-Path $tmp 'iis') | Out-Null
        Copy-Item $wc (Join-Path $tmp 'iis')
    }
    $xmls = @(Get-ChildItem $P.Service -Filter '*.xml' -ErrorAction SilentlyContinue)
    if ($xmls.Count -gt 0) {
        New-Item -ItemType Directory -Force -Path (Join-Path $tmp 'service') | Out-Null
        $xmls | Copy-Item -Destination (Join-Path $tmp 'service')
    }
    $hist = Join-Path $P.Releases 'historial.txt'
    if (Test-Path $hist) { Copy-Item $hist $tmp }
    $actual = Get-ReleaseActual $P
    if ($actual) {
        robocopy $actual (Join-Path $tmp "release\$(Split-Path $actual -Leaf)") /E /XD .venv __pycache__ logs `
            /NFL /NDL /NJH /NJS /NP | Out-Null
    }
    if ($IncluirLogs -and (Test-Path $P.Logs)) { Copy-Item $P.Logs (Join-Path $tmp 'logs') -Recurse }
    $zip = Join-Path $P.Backups "respaldo-$sello.zip"
    Compress-Archive -Path (Join-Path $tmp '*') -DestinationPath $zip
    Write-Paso "Respaldo creado: $zip" 'OK'
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
Get-ChildItem $P.Backups -Filter 'respaldo-*.zip' | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $P.BackupsToKeep | Remove-Item -Force
