<#
.SYNOPSIS
    Instala el Validador CMDB como servicio de Windows (primera instalacion).
.DESCRIPTION
    1. Crea la estructura de directorios en InstallRoot.
    2. Copia la version del paquete a releases\<version>, crea el entorno virtual
       e instala las dependencias (en linea o desde la carpeta wheels del paquete).
    3. Ejecuta las pruebas automaticas (omitible con -OmitirPruebas).
    4. Crea config\.env a partir de .env.example y valida la configuracion.
    5. Registra el servicio de Windows (WinSW) con inicio automatico y reinicio ante fallos.
    6. Aplica permisos de minimo privilegio, arranca el servicio y verifica el health check.
    Para versiones posteriores use actualizar.ps1.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\01-instalar-aplicacion.ps1
#>
param(
    [string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'),
    [switch]$OmitirPruebas,
    [switch]$Force
)
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'release.ps1')

Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
Write-Paso "=== Instalacion del Validador CMDB $(Get-VersionPaquete) en $($P.InstallRoot) ==="

Assert-Python $P
New-Directorios $P
$release = New-Release $P -Force:$Force -OmitirPruebas:$OmitirPruebas
Initialize-EnvFile $P $release
Test-ConfigRelease $P $release

if (-not (Get-ReleaseActual $P)) { Set-Junction $P.Current $release }
Install-Servicio $P
Set-Permisos $P

if (-not (Switch-Release $P $release)) {
    throw 'La instalacion termino pero la aplicacion no responde. Revise los logs antes de continuar.'
}
Write-Paso '=== Instalacion completada. Siguiente paso: 02-configurar-iis.ps1 ===' 'OK'
