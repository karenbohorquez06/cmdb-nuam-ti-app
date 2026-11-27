# Funciones de instalacion de versiones (releases), servicio y permisos.
# Las usan 01-instalar-aplicacion.ps1, actualizar.ps1 y rollback.ps1. No se ejecuta solo.

function Get-SidCuenta {
    param([string]$Cuenta)
    switch -Regex ($Cuenta) {
        'LocalService$|LOCAL SERVICE$' { return 'S-1-5-19' }
        'NetworkService$|NETWORK SERVICE$' { return 'S-1-5-20' }
        'LocalSystem$|SYSTEM$' { return 'S-1-5-18' }
    }
    $nt = New-Object Security.Principal.NTAccount($Cuenta)
    return $nt.Translate([Security.Principal.SecurityIdentifier]).Value
}

function New-Directorios {
    param($P)
    foreach ($d in @($P.InstallRoot, $P.Releases, $P.Config, $P.Logs, (Join-Path $P.Logs 'servicio'),
                     $P.Service, $P.IisRoot, $P.Backups, $P.Tools)) {
        New-Item -ItemType Directory -Force -Path $d | Out-Null
    }
}

function Assert-Python {
    param($P)
    if (-not (Test-Path $P.PythonExe)) { throw "No existe $($P.PythonExe). Instale Python 3.13 x64 o corrija PythonExe." }
    $ver = & $P.PythonExe -c "import sys; print('%d.%d' % sys.version_info[:2])"
    if ($ver -ne '3.13') { throw "Se requiere Python 3.13 y $($P.PythonExe) es $ver" }
}

function New-Release {
    <# Copia el paquete a releases\<version>, crea su entorno virtual e instala dependencias. #>
    param($P, [switch]$Force, [switch]$OmitirPruebas)
    $version = Get-VersionPaquete
    $destino = Join-Path $P.Releases $version
    if (Test-Path $destino) {
        if ((Get-ReleaseActual $P) -eq $destino) { throw "La version $version ya es la version en uso. Cambie VERSION o haga rollback primero." }
        if (-not $Force) { throw "Ya existe $destino. Use -Force para reinstalarla." }
        Write-Paso "Eliminando instalacion previa de la version $version"
        Remove-Item -Recurse -Force $destino
    }
    Write-Paso "Copiando la aplicacion a $destino"
    robocopy $script:PaqueteRaiz $destino /E /XD .venv .venv-1 venv logs __pycache__ .git .claude dist wheels tools `
        /XF .env *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy fallo con codigo $LASTEXITCODE" }

    Write-Paso 'Creando entorno virtual de Python'
    Invoke-Nativo $P.PythonExe @('-m', 'venv', (Join-Path $destino '.venv')) 'Creacion del entorno virtual'
    $py = Join-Path $destino '.venv\Scripts\python.exe'
    $lock = Join-Path $destino 'requirements-lock.txt'
    $wheels = Join-Path $script:PaqueteRaiz 'wheels'
    if (Test-Path $wheels) {
        Write-Paso "Instalando dependencias SIN Internet desde $wheels"
        Invoke-Nativo $py @('-m', 'pip', 'install', '--no-index', '--find-links', $wheels, '-r', $lock,
                            '--disable-pip-version-check') 'Instalacion offline de dependencias'
    } else {
        Write-Paso 'Instalando dependencias desde PyPI (requiere Internet o proxy configurado)'
        Invoke-Nativo $py @('-m', 'pip', 'install', '-r', $lock, '--disable-pip-version-check') 'Instalacion de dependencias'
    }
    Invoke-Nativo $py @('-m', 'pip', 'check') 'Verificacion de dependencias (pip check)'
    Invoke-Nativo $py @('-m', 'compileall', '-q', '-x', '[\\/]\.venv[\\/]', $destino) 'Precompilacion'

    if (-not $OmitirPruebas) {
        Write-Paso 'Ejecutando pruebas automaticas de la version'
        $envAnterior = $env:CMDB_ENV_FILE
        Remove-Item Env:\CMDB_ENV_FILE -ErrorAction SilentlyContinue
        $env:LOG_DIR = Join-Path $env:TEMP 'validadorcmdb-pruebas'
        Push-Location $destino
        try {
            & $py -X utf8 -m tests.run_all | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'Las pruebas automaticas fallaron; la version no se activa.' }
        } finally {
            Pop-Location
            Remove-Item Env:\LOG_DIR -ErrorAction SilentlyContinue
            if ($envAnterior) { $env:CMDB_ENV_FILE = $envAnterior }
            Remove-Item -Recurse -Force (Join-Path $destino 'logs') -ErrorAction SilentlyContinue
        }
        Write-Paso 'Pruebas automaticas correctas' 'OK'
    }
    return $destino
}

function Set-ValorEnv {
    param([string]$Archivo, [string]$Clave, [string]$Valor)
    $lineas = New-Object System.Collections.Generic.List[string]
    $lineas.AddRange([string[]][IO.File]::ReadAllLines($Archivo))
    $encontrada = $false
    for ($i = 0; $i -lt $lineas.Count; $i++) {
        if ($lineas[$i] -match "^\s*$([regex]::Escape($Clave))\s*=") { $lineas[$i] = "$Clave=$Valor"; $encontrada = $true }
    }
    if (-not $encontrada) { $lineas.Add("$Clave=$Valor") }
    [IO.File]::WriteAllLines($Archivo, $lineas, (New-Object Text.UTF8Encoding $false))
}

function Get-OrigenesPublicos {
    param($P)
    $nombres = @($P.PublicHostName, $P.ServerShortName, $P.ServerIP) | Where-Object { $_ -and $_ -notmatch 'CAMBIAR' }
    return (($nombres | ForEach-Object { "https://$_" }) -join ',')
}

function Initialize-EnvFile {
    <# Crea config\.env a partir de .env.example la primera vez. Si ya existe, no lo sobrescribe. #>
    param($P, [string]$Release)
    if (Test-Path $P.EnvFile) {
        Write-Paso "Se conserva la configuracion existente: $($P.EnvFile)"
        return
    }
    Copy-Item (Join-Path $Release '.env.example') $P.EnvFile
    Set-ValorEnv $P.EnvFile 'APP_ENV' $P.AppEnv
    Set-ValorEnv $P.EnvFile 'APP_HOST' '127.0.0.1'
    Set-ValorEnv $P.EnvFile 'APP_PORT' $P.AppPort
    Set-ValorEnv $P.EnvFile 'MAX_UPLOAD_MB' $P.MaxUploadMB
    Set-ValorEnv $P.EnvFile 'LOG_DIR' $P.Logs
    Set-ValorEnv $P.EnvFile 'CORS_ALLOWED_ORIGINS' (Get-OrigenesPublicos $P)
    Write-Paso "Configuracion creada: $($P.EnvFile)" 'OK'
}

function Test-ConfigRelease {
    param($P, [string]$Release)
    $py = Join-Path $Release '.venv\Scripts\python.exe'
    $env:CMDB_ENV_FILE = $P.EnvFile
    Push-Location $Release
    try { Invoke-Nativo $py @('-X', 'utf8', 'run_server.py', '--check') 'Validacion de la configuracion (.env)' }
    finally { Pop-Location; Remove-Item Env:\CMDB_ENV_FILE -ErrorAction SilentlyContinue }
}

function Set-Permisos {
    <# Minimo privilegio: Administradores y SYSTEM control total; la cuenta del servicio solo
       lectura, salvo en logs; IIS solo lee la carpeta del sitio. Se corta la herencia de C:\. #>
    param($P)
    $sid = Get-SidCuenta $P.ServiceAccount
    Write-Paso "Aplicando permisos (cuenta del servicio: $($P.ServiceAccount), SID $sid)"
    Invoke-Nativo icacls @($P.InstallRoot, '/inheritance:r', '/grant:r', '*S-1-5-32-544:(OI)(CI)F',
                           '*S-1-5-18:(OI)(CI)F', "*${sid}:(OI)(CI)RX", '/T', '/C', '/Q') 'icacls raiz'
    Invoke-Nativo icacls @($P.Logs, '/grant', "*${sid}:(OI)(CI)M", '/T', '/C', '/Q') 'icacls logs'
    Invoke-Nativo icacls @($P.IisRoot, '/grant', '*S-1-5-32-568:(OI)(CI)RX', '/T', '/C', '/Q') 'icacls iis'
    # Los respaldos no son legibles por el servicio: se corta la herencia de la raiz.
    Invoke-Nativo icacls @($P.Backups, '/inheritance:r', '/grant:r', '*S-1-5-32-544:(OI)(CI)F',
                           '*S-1-5-18:(OI)(CI)F', '/T', '/C', '/Q') 'icacls backups'
}

function Install-Servicio {
    <# Registra (o vuelve a registrar) el servicio de Windows con WinSW. #>
    param($P)
    $winsw = Get-Archivo $P.WinSWUrl 'WinSW-x64.exe' $P $P.WinSWSha256
    $exe = Join-Path $P.Service "$($P.ServiceName).exe"
    $xml = Join-Path $P.Service "$($P.ServiceName).xml"
    $existe = [bool](Get-Service -Name $P.ServiceName -ErrorAction SilentlyContinue)
    if ($existe) {
        Write-Paso 'El servicio ya existe: se detiene y se vuelve a registrar con la configuracion actual'
        Stop-Service -Name $P.ServiceName -Force -ErrorAction SilentlyContinue
        Wait-EstadoServicio $P.ServiceName 'Stopped'
        Invoke-Nativo $exe @('uninstall') 'Baja del servicio anterior'
        Start-Sleep -Seconds 2
    }
    Copy-Item $winsw $exe -Force
    $plantilla = Get-Content (Join-Path $PSScriptRoot 'servicio\ValidadorCMDB.xml.plantilla') -Raw
    $contenido = $plantilla.Replace('{{SERVICE_NAME}}', $P.ServiceName).Replace('{{SERVICE_DISPLAY_NAME}}', $P.ServiceDisplayName).
        Replace('{{APP_PORT}}', [string]$P.AppPort).Replace('{{CURRENT}}', $P.Current).Replace('{{ENV_FILE}}', $P.EnvFile).
        Replace('{{LOGS}}', $P.Logs)
    [IO.File]::WriteAllText($xml, $contenido, (New-Object Text.UTF8Encoding $false))
    Invoke-Nativo $exe @('install') 'Registro del servicio'
    $cuenta = $P.ServiceAccount
    cmd /c "sc.exe config `"$($P.ServiceName)`" obj= `"$cuenta`" password= `"`"" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "No se pudo asignar la cuenta $cuenta al servicio (codigo $LASTEXITCODE)" }
    # Recuperacion del Administrador de servicios (complementa la de WinSW).
    Invoke-Nativo sc.exe @('failure', $P.ServiceName, 'reset=', '3600', 'actions=', 'restart/10000/restart/30000/restart/60000') 'sc failure'
    Invoke-Nativo sc.exe @('failureflag', $P.ServiceName, '1') 'sc failureflag'
    Write-Paso "Servicio $($P.ServiceName) registrado (inicio automatico retrasado, cuenta $cuenta)" 'OK'
}

function Switch-Release {
    <# Detiene el servicio, apunta current a la version indicada, arranca y verifica la salud.
       Devuelve $true si la version quedo sana. #>
    param($P, [string]$Release)
    Write-Paso "Activando la version: $Release"
    if (Get-Service -Name $P.ServiceName -ErrorAction SilentlyContinue) {
        Stop-Service -Name $P.ServiceName -Force -ErrorAction SilentlyContinue
        Wait-EstadoServicio $P.ServiceName 'Stopped'
    }
    Set-Junction $P.Current $Release
    Start-Service -Name $P.ServiceName
    if (Test-Salud $P.AppPort) {
        Add-Content -Path (Join-Path $P.Releases 'historial.txt') -Encoding UTF8 `
            -Value ('{0} activa {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), (Split-Path $Release -Leaf))
        Write-Paso "Version activa y respondiendo en http://127.0.0.1:$($P.AppPort)/_stcore/health" 'OK'
        return $true
    }
    Write-Paso 'La aplicacion no respondio al health check. Revise logs\app.log y logs\servicio.' 'ERROR'
    return $false
}

function Remove-ReleasesAntiguas {
    param($P)
    $actual = Get-ReleaseActual $P
    $viejas = Get-ChildItem $P.Releases -Directory | Where-Object { $_.FullName -ne $actual } |
        Sort-Object LastWriteTime -Descending | Select-Object -Skip ([Math]::Max($P.ReleasesToKeep - 1, 1))
    foreach ($v in $viejas) {
        Write-Paso "Eliminando version antigua $($v.Name)"
        Remove-Item -Recurse -Force $v.FullName
    }
}
