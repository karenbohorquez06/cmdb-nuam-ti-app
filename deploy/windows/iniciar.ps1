<# Inicia el servicio del Validador CMDB y verifica que responda. #>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'))
. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
Start-Service -Name $P.ServiceName
if (Test-Salud $P.AppPort) { Write-Paso "Servicio $($P.ServiceName) iniciado y respondiendo" 'OK' }
else { Write-Paso 'El servicio inicio pero la aplicacion no responde; revise logs\app.log y logs\servicio' 'ERROR'; exit 1 }
