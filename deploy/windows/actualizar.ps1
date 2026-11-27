<#
.SYNOPSIS
    Instala una version nueva sin perder la configuracion, con rollback automatico.
.DESCRIPTION
    Ejecutelo desde la carpeta deploy\windows del PAQUETE NUEVO (descomprimido), con el mismo
    parametros.psd1 de la instalacion:
    1. Respalda configuracion y version actual (respaldar.ps1).
    2. Prepara releases\<version nueva> con su entorno virtual y ejecuta las pruebas.
    3. Detiene el servicio, activa la version nueva y verifica el health check.
    4. Si falla, vuelve automaticamente a la version anterior.
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'), [switch]$OmitirPruebas, [switch]$Force)
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'release.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
$anterior = Get-ReleaseActual $P
if (-not $anterior) { throw 'No hay una version instalada. Use 01-instalar-aplicacion.ps1.' }
Write-Paso "=== Actualizacion: $(Split-Path $anterior -Leaf) -> $(Get-VersionPaquete) ==="

& (Join-Path $PSScriptRoot 'respaldar.ps1') -Parametros $Parametros
Assert-Python $P
$nueva = New-Release $P -Force:$Force -OmitirPruebas:$OmitirPruebas
Test-ConfigRelease $P $nueva
Set-Permisos $P
if (Switch-Release $P $nueva) {
    Remove-ReleasesAntiguas $P
    Write-Paso "=== Actualizacion completada. Version anterior disponible para rollback: $(Split-Path $anterior -Leaf) ===" 'OK'
} else {
    Write-Paso 'ROLLBACK AUTOMATICO: se vuelve a la version anterior' 'WARN'
    if (Switch-Release $P $anterior) { Write-Paso "Rollback correcto: sigue activa $(Split-Path $anterior -Leaf)" 'OK' }
    else { Write-Paso 'El rollback automatico tambien fallo. Siga el procedimiento manual de rollback.' 'ERROR' }
    exit 1
}
