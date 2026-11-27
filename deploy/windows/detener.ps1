<# Detiene el servicio del Validador CMDB. Los usuarios conectados perderan la sesion. #>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'))
. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
Stop-Service -Name $P.ServiceName -Force
Wait-EstadoServicio $P.ServiceName 'Stopped'
Write-Paso "Servicio $($P.ServiceName) detenido" 'OK'
