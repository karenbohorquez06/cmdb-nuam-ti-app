<# Reinicia el servicio del Validador CMDB (aplica cambios de config\.env) y verifica que responda. #>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'))
. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
Restart-Service -Name $P.ServiceName -Force
if (Test-Salud $P.AppPort) { Write-Paso "Servicio $($P.ServiceName) reiniciado y respondiendo" 'OK' }
else { Write-Paso 'La aplicacion no responde tras el reinicio; revise logs\app.log y logs\servicio' 'ERROR'; exit 1 }
