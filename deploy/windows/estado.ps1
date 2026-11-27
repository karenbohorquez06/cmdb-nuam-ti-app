<#
.SYNOPSIS
    Estado del Validador CMDB: servicio, version activa, health check directo y por IIS,
    consumo de recursos y ultimas lineas de log. Codigo de salida 0 = sano, 1 = con problemas.
    Puede programarse en el Programador de tareas o en la herramienta de monitoreo.
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'), [int]$LineasLog = 15)
. (Join-Path $PSScriptRoot 'comun.ps1')
$P = Get-Parametros $Parametros
$sano = $true

$svc = Get-Service -Name $P.ServiceName -ErrorAction SilentlyContinue
if ($svc) {
    $cim = Get-CimInstance Win32_Service -Filter "Name='$($P.ServiceName)'"
    Write-Host ('Servicio      : {0} ({1}, inicio {2}, cuenta {3})' -f $svc.Status, $svc.Name, $cim.StartMode, $cim.StartName)
    if ($svc.Status -ne 'Running') { $sano = $false }
} else {
    Write-Host 'Servicio      : NO INSTALADO' -ForegroundColor Red
    $sano = $false
}

Write-Host ('Version       : {0}' -f (Get-ReleaseActual $P))
$ok = Test-Salud $P.AppPort -Intentos 1
$textoOk = if ($ok) { 'OK' } else { 'FALLA' }
Write-Host ('Health directo: {0}  (http://127.0.0.1:{1}/_stcore/health)' -f $textoOk, $P.AppPort)
if (-not $ok) { $sano = $false }

$anterior = [Net.ServicePointManager]::ServerCertificateValidationCallback
[Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
try {
    $r = Invoke-WebRequest -Uri 'https://127.0.0.1/_stcore/health' -UseBasicParsing -TimeoutSec 5
    Write-Host "Health IIS    : OK (HTTP $($r.StatusCode))"
} catch {
    Write-Host "Health IIS    : FALLA o IIS no configurado ($($_.Exception.Message))" -ForegroundColor Yellow
} finally {
    [Net.ServicePointManager]::ServerCertificateValidationCallback = $anterior
}

$conn = Get-NetTCPConnection -LocalPort $P.AppPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($conn) {
    Write-Host ('Escucha       : {0}:{1} (PID {2})' -f $conn.LocalAddress, $conn.LocalPort, $conn.OwningProcess)
    if ($conn.LocalAddress -notin '127.0.0.1', '::1') {
        Write-Host '  ATENCION: la aplicacion escucha fuera de 127.0.0.1; revise APP_HOST' -ForegroundColor Red
        $sano = $false
    }
    $proc = Get-Process -Id $conn.OwningProcess -ErrorAction SilentlyContinue
    if ($proc) {
        Write-Host ('Memoria       : {0:N0} MB   CPU acumulada: {1:N0} s' -f ($proc.WorkingSet64 / 1MB), $proc.CPU)
    }
}
$disco = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$(Split-Path $P.InstallRoot -Qualifier)'"
Write-Host ('Disco libre   : {0:N1} GB' -f ($disco.FreeSpace / 1GB))

foreach ($log in 'app.log', 'auditoria.log') {
    $ruta = Join-Path $P.Logs $log
    if (Test-Path $ruta) {
        Write-Host ''
        Write-Host "--- Ultimas lineas de $log ---"
        Get-Content $ruta -Tail $LineasLog
    }
}
if ($sano) { Write-Host ''; Write-Host 'ESTADO: SANO' -ForegroundColor Green; exit 0 }
Write-Host ''
Write-Host 'ESTADO: CON PROBLEMAS' -ForegroundColor Red
exit 1
