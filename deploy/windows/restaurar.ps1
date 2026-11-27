<#
.SYNOPSIS
    Restaura la configuracion (config\.env y web.config de IIS) desde un respaldo de respaldar.ps1
    y reinicia el servicio. El codigo se restaura con rollback.ps1.
.EXAMPLE
    .\restaurar.ps1 -Respaldo C:\Apps\ValidadorCMDB\backups\respaldo-20261126-101500.zip
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'),
      [Parameter(Mandatory = $true)][string]$Respaldo, [switch]$SinReiniciar)
. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
if (-not (Test-Path $Respaldo)) { throw "No existe el respaldo $Respaldo" }
$tmp = Join-Path $env:TEMP ('validadorcmdb-restaurar-' + (Get-Date -Format 'yyyyMMddHHmmss'))
Expand-Archive -Path $Respaldo -DestinationPath $tmp
try {
    $envRespaldo = Join-Path $tmp 'config\.env'
    if (Test-Path $envRespaldo) {
        Copy-Item $P.EnvFile "$($P.EnvFile).antes-de-restaurar" -Force -ErrorAction SilentlyContinue
        Copy-Item $envRespaldo $P.EnvFile -Force
        Write-Paso "Restaurado $($P.EnvFile)" 'OK'
    }
    $wc = Join-Path $tmp 'iis\web.config'
    if (Test-Path $wc) {
        Copy-Item $wc (Join-Path $P.IisRoot 'web.config') -Force
        Write-Paso 'Restaurado web.config de IIS' 'OK'
    }
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
if (-not $SinReiniciar) { & (Join-Path $PSScriptRoot 'reiniciar.ps1') -Parametros $Parametros }
