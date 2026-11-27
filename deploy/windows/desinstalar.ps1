<#
.SYNOPSIS
    Desinstala el Validador CMDB: servicio, sitio y grupo de aplicaciones de IIS y reglas de firewall.
    Antes crea un respaldo con logs. Los archivos se conservan salvo que se indique -EliminarArchivos.
    No desinstala IIS, URL Rewrite, ARR ni Python (pueden usarlos otras aplicaciones).
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'),
      [switch]$EliminarArchivos, [switch]$EliminarCertificado)
. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
& (Join-Path $PSScriptRoot 'respaldar.ps1') -Parametros $Parametros -IncluirLogs
$respaldo = Get-ChildItem $P.Backups -Filter 'respaldo-*.zip' | Sort-Object LastWriteTime -Descending | Select-Object -First 1

$exe = Join-Path $P.Service "$($P.ServiceName).exe"
if (Get-Service -Name $P.ServiceName -ErrorAction SilentlyContinue) {
    Stop-Service -Name $P.ServiceName -Force -ErrorAction SilentlyContinue
    Wait-EstadoServicio $P.ServiceName 'Stopped'
    if (Test-Path $exe) { & $exe uninstall | Out-Null } else { sc.exe delete $P.ServiceName | Out-Null }
    Write-Paso "Servicio $($P.ServiceName) eliminado" 'OK'
}
if (Get-Module -ListAvailable -Name WebAdministration) {
    Import-Module WebAdministration
    if (Test-Path "IIS:\Sites\$($P.SiteName)") { Remove-Website -Name $P.SiteName; Write-Paso 'Sitio IIS eliminado' 'OK' }
    if (Test-Path "IIS:\AppPools\$($P.SiteName)") { Remove-WebAppPool -Name $P.SiteName }
}
Get-NetFirewallRule -DisplayName 'Validador CMDB*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Write-Paso 'Reglas de firewall eliminadas' 'OK'
if ($EliminarCertificado) {
    Get-ChildItem Cert:\LocalMachine\My, Cert:\LocalMachine\Root |
        Where-Object { $_.FriendlyName -like 'ValidadorCMDB *' -or $_.Subject -eq "CN=$($P.PublicHostName)" } |
        Remove-Item
    Write-Paso 'Certificado autofirmado eliminado' 'OK'
}
if ($EliminarArchivos) {
    $copia = Join-Path $env:PUBLIC $respaldo.Name
    Copy-Item $respaldo.FullName $copia
    Remove-Item -Recurse -Force $P.InstallRoot
    Write-Paso "Archivos eliminados. Ultimo respaldo copiado en $copia" 'OK'
} else {
    Write-Paso "Archivos conservados en $($P.InstallRoot) (use -EliminarArchivos para borrarlos)"
}
