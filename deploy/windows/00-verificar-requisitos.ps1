<#
.SYNOPSIS
    Verifica que el servidor cumple los requisitos antes de instalar el Validador CMDB.
    No modifica nada. Devuelve codigo 1 si hay algun requisito obligatorio sin cumplir.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\00-verificar-requisitos.ps1
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'))
. (Join-Path $PSScriptRoot 'comun.ps1')
$P = Get-Parametros $Parametros
$fallos = 0

function Resultado([string]$Nombre, [bool]$Ok, [string]$Detalle, [switch]$Aviso) {
    if ($Ok) { Write-Paso "$Nombre : $Detalle" 'OK' }
    elseif ($Aviso) { Write-Paso "$Nombre : $Detalle" 'WARN' }
    else { Write-Paso "$Nombre : $Detalle" 'ERROR'; $script:fallos++ }
}

# Administrador
$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
Resultado 'Consola de administrador' $esAdmin 'necesaria para instalar'

# Sistema operativo
$os = Get-CimInstance Win32_OperatingSystem
Resultado 'Sistema operativo' ([int]$os.BuildNumber -ge 17763) "$($os.Caption) build $($os.BuildNumber) (minimo Windows Server 2019, build 17763)"
Resultado 'Arquitectura' ($os.OSArchitecture -match '64') $os.OSArchitecture

# CPU, RAM y disco
$cpus = (Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Resultado 'CPU' ($cpus -ge 2) "$cpus nucleos logicos (minimo 2, recomendado 4)"
Resultado 'Memoria RAM' ($ramGB -ge 4) "$ramGB GB (minimo 4 GB, recomendado 8 GB)"
$unidad = (Split-Path $P.InstallRoot -Qualifier)
$disco = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$unidad'"
$libreGB = if ($disco) { [math]::Round($disco.FreeSpace / 1GB, 1) } else { 0 }
Resultado "Disco libre en $unidad" ($libreGB -ge 5) "$libreGB GB (minimo 5 GB, recomendado 20 GB)"

# PowerShell
Resultado 'PowerShell' ($PSVersionTable.PSVersion.Major -ge 5) "version $($PSVersionTable.PSVersion)"

# Python
if (Test-Path $P.PythonExe) {
    $ver = & $P.PythonExe -c "import sys, platform; print('%d.%d.%d %s' % (sys.version_info[:3] + (platform.architecture()[0],)))"
    Resultado 'Python' ($ver -match '^3\.13\.\d+ 64bit') "$ver en $($P.PythonExe) (requerido 3.13 de 64 bits)"
    Resultado 'Ubicacion de Python' ($P.PythonExe -notmatch '\\Users\\') 'debe estar instalado para todos los usuarios (la cuenta del servicio no lee C:\Users)'
    & $P.PythonExe -m venv --help *> $null
    Resultado 'Modulo venv' ($LASTEXITCODE -eq 0) 'disponible'
} else {
    Resultado 'Python' $false "no se encontro $($P.PythonExe). Instale Python 3.13 x64 para todos los usuarios o corrija PythonExe en parametros.psd1"
}

# Puertos
foreach ($puerto in @($P.AppPort, 80, 443)) {
    $uso = Get-NetTCPConnection -LocalPort $puerto -State Listen -ErrorAction SilentlyContinue
    if ($uso) {
        $proc = ($uso | Select-Object -First 1).OwningProcess
        $nombre = (Get-Process -Id $proc -ErrorAction SilentlyContinue).ProcessName
        $esIis = ($puerto -ne $P.AppPort) -and ($proc -eq 4)
        Resultado "Puerto $puerto" $esIis "en uso por $nombre (PID $proc). Si es IIS (System, PID 4) es normal; si no, liberelo" -Aviso
    } else {
        Resultado "Puerto $puerto" $true 'libre'
    }
}

# Dominio (para Autenticacion de Windows)
$cs = Get-CimInstance Win32_ComputerSystem
Resultado 'Equipo unido a dominio' ([bool]$cs.PartOfDomain) "dominio: $($cs.Domain) (requerido para el inicio de sesion con Active Directory)"
Resultado 'Nombre del servidor' ($env:COMPUTERNAME -eq $P.ServerShortName) "hostname=$env:COMPUTERNAME, parametros.psd1 ServerShortName=$($P.ServerShortName)" -Aviso

# Parametros sin completar
$pendientes = @('ServerShortName', 'PublicHostName') | Where-Object { $P[$_] -match 'CAMBIAR' }
$pendientes += @($P.AllowedGroups | Where-Object { $_ -match 'CAMBIAR' })
Resultado 'parametros.psd1 completo' (@($pendientes).Count -eq 0) "valores por completar: $($pendientes -join ', ')"

# DNS del nombre publico
try {
    $dns = Resolve-DnsName -Name $P.PublicHostName -ErrorAction Stop | Where-Object { $_.IPAddress } | Select-Object -First 1
    Resultado 'DNS interno' ($dns.IPAddress -eq $P.ServerIP) "$($P.PublicHostName) -> $($dns.IPAddress) (esperado $($P.ServerIP))" -Aviso
} catch {
    Resultado 'DNS interno' $false "$($P.PublicHostName) aun no resuelve; cree el registro A (ver manual de publicacion)" -Aviso
}

# IP configurada en el servidor
$ips = @(Get-NetIPAddress -AddressFamily IPv4 | Select-Object -ExpandProperty IPAddress)
Resultado 'IP del servidor' ($ips -contains $P.ServerIP) "IPs locales: $($ips -join ', '); esperada $($P.ServerIP)" -Aviso

# Internet (para instalar dependencias en linea)
try {
    Invoke-WebRequest -Uri 'https://pypi.org/simple/pip/' -UseBasicParsing -TimeoutSec 10 -Method Head | Out-Null
    Resultado 'Acceso a PyPI' $true 'disponible (instalacion en linea)'
} catch {
    Resultado 'Acceso a PyPI' $false 'sin acceso: use la instalacion offline (carpeta wheels)' -Aviso
}

if ($fallos -gt 0) { Write-Paso "$fallos requisito(s) obligatorio(s) sin cumplir." 'ERROR'; exit 1 }
Write-Paso 'Requisitos obligatorios cumplidos.' 'OK'
