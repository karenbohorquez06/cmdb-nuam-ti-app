<#
.SYNOPSIS
    Publica el Validador CMDB en la red corporativa con IIS como proxy inverso.
.DESCRIPTION
    - Instala IIS con WebSockets, Autenticacion de Windows y Autorizacion URL.
    - Instala URL Rewrite 2.1 y Application Request Routing 3.0 y habilita el proxy.
    - Crea el sitio y su grupo de aplicaciones con enlaces HTTP (80) y HTTPS (443).
    - Genera un certificado autofirmado (POC) o usa uno existente por huella digital.
    - Exige Autenticacion de Windows (Active Directory) y autoriza solo los grupos de AD indicados.
    - Abre 80/443 en el firewall solo para los origenes permitidos y bloquea el puerto interno.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\02-configurar-iis.ps1
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'))
. (Join-Path $PSScriptRoot 'comun.ps1')

Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
Write-Paso "=== Publicacion en IIS: sitio $($P.SiteName) ==="

$pendientes = @(@($P.PublicHostName, $P.ServerShortName) + $P.AllowedGroups | Where-Object { $_ -match 'CAMBIAR' })
if ($pendientes.Count -gt 0) { throw "Complete parametros.psd1 antes de publicar: $($pendientes -join ', ')" }

# --- 1. Roles de IIS ----------------------------------------------------------------
$features = 'Web-Server', 'Web-WebSockets', 'Web-Windows-Auth', 'Web-Url-Auth', 'Web-Filtering',
            'Web-Http-Logging', 'Web-Request-Monitor', 'Web-Http-Errors', 'Web-Static-Content', 'Web-Mgmt-Console'
Write-Paso "Instalando roles de IIS: $($features -join ', ')"
$r = Install-WindowsFeature -Name $features
if (-not $r.Success) { throw 'No se pudieron instalar los roles de IIS.' }
if ($r.RestartNeeded -eq 'Yes') { Write-Paso 'Windows pide reiniciar; reinicie y vuelva a ejecutar este script.' 'WARN' }
Import-Module WebAdministration

# --- 2. URL Rewrite y ARR -----------------------------------------------------------
function Install-Msi([string]$Url, [string]$Nombre, [string]$Modulo, [string]$Sha256) {
    if (Get-WebGlobalModule -Name $Modulo -ErrorAction SilentlyContinue) {
        Write-Paso "$Nombre ya esta instalado" 'OK'; return
    }
    $msi = Get-Archivo $Url $Nombre $P $Sha256
    Write-Paso "Instalando $Nombre"
    $proc = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart' -Wait -PassThru
    if ($proc.ExitCode -notin 0, 3010) { throw "La instalacion de $Nombre fallo (codigo $($proc.ExitCode))" }
}
Install-Msi $P.UrlRewriteUrl 'rewrite_amd64_en-US.msi' 'RewriteModule' $P.UrlRewriteSha256
Install-Msi $P.ArrUrl 'requestRouter_amd64.msi' 'ApplicationRequestRouting' $P.ArrSha256

$apphost = 'MACHINE/WEBROOT/APPHOST'
Write-Paso 'Habilitando el proxy de ARR'
Set-WebConfigurationProperty -PSPath $apphost -Filter 'system.webServer/proxy' -Name 'enabled' -Value 'True'
Set-WebConfigurationProperty -PSPath $apphost -Filter 'system.webServer/proxy' -Name 'preserveHostHeader' -Value 'True'
Set-WebConfigurationProperty -PSPath $apphost -Filter 'system.webServer/proxy' -Name 'reverseRewriteHostInResponseHeaders' -Value 'False'
Set-WebConfigurationProperty -PSPath $apphost -Filter 'system.webServer/proxy' -Name 'timeout' -Value '00:10:00'

# --- 3. Carpeta, web.config y grupo de aplicaciones ----------------------------------
New-Item -ItemType Directory -Force -Path $P.IisRoot | Out-Null
$maxBytes = [int64]$P.MaxUploadMB * 1MB + 10MB
$roles = ($P.AllowedGroups -join ',')
$plantilla = Get-Content (Join-Path $script:PaqueteRaiz 'deploy\iis\web.config.plantilla') -Raw
# HSTS solo con certificado de CA: con uno autofirmado el navegador no dejaria continuar.
# Sin includeSubDomains, para no afectar a otros sitios del dominio corporativo.
$hsts = if ($P.CertificateMode -eq 'Thumbprint') { '<add name="Strict-Transport-Security" value="max-age=31536000" />' } else { '' }
$webConfig = $plantilla.Replace('{{APP_PORT}}', [string]$P.AppPort).Replace('{{MAX_BYTES}}', [string]$maxBytes).
    Replace('{{ALLOWED_ROLES}}', [Security.SecurityElement]::Escape($roles)).Replace('{{HSTS}}', $hsts)
$destinoWc = Join-Path $P.IisRoot 'web.config'
if (Test-Path $destinoWc) { Copy-Item $destinoWc "$destinoWc.$(Get-Date -Format yyyyMMddHHmmss).bak" }
[IO.File]::WriteAllText($destinoWc, $webConfig, (New-Object Text.UTF8Encoding $false))
icacls $P.IisRoot /grant '*S-1-5-32-568:(OI)(CI)RX' /T /C /Q | Out-Null

$pool = $P.SiteName
if (-not (Test-Path "IIS:\AppPools\$pool")) { New-WebAppPool -Name $pool | Out-Null }
Set-ItemProperty "IIS:\AppPools\$pool" -Name managedRuntimeVersion -Value ''
Set-ItemProperty "IIS:\AppPools\$pool" -Name processModel.identityType -Value 'ApplicationPoolIdentity'
Set-ItemProperty "IIS:\AppPools\$pool" -Name startMode -Value 'AlwaysRunning'

# --- 4. Sitio y enlaces ---------------------------------------------------------------
if ($P.StopDefaultWebSite -and (Test-Path 'IIS:\Sites\Default Web Site')) {
    Write-Paso 'Deteniendo Default Web Site (usa los mismos puertos)' 'WARN'
    Stop-Website -Name 'Default Web Site'
    Set-ItemProperty 'IIS:\Sites\Default Web Site' -Name serverAutoStart -Value $false
}
if (-not (Test-Path "IIS:\Sites\$($P.SiteName)")) {
    New-Website -Name $P.SiteName -PhysicalPath $P.IisRoot -ApplicationPool $pool -Port 80 -IPAddress '*' | Out-Null
} else {
    Set-ItemProperty "IIS:\Sites\$($P.SiteName)" -Name physicalPath -Value $P.IisRoot
    Set-ItemProperty "IIS:\Sites\$($P.SiteName)" -Name applicationPool -Value $pool
}
if (-not (Get-WebBinding -Name $P.SiteName -Protocol https -Port 443)) {
    New-WebBinding -Name $P.SiteName -Protocol https -Port 443 -IPAddress '*'
}

# --- 5. Certificado TLS ---------------------------------------------------------------
if ($P.CertificateMode -eq 'Thumbprint') {
    $huella = ($P.CertificateThumbprint -replace '\s', '').ToUpper()
    $cert = Get-Item "Cert:\LocalMachine\My\$huella" -ErrorAction SilentlyContinue
    if (-not $cert) { throw "No existe el certificado $huella en LocalMachine\My. Importelo primero (ver manual)." }
} else {
    $cert = Get-ChildItem Cert:\LocalMachine\My | Where-Object {
        $_.FriendlyName -eq "ValidadorCMDB $($P.PublicHostName)" -and $_.NotAfter -gt (Get-Date).AddDays(30) } |
        Sort-Object NotAfter -Descending | Select-Object -First 1
    if (-not $cert) {
        Write-Paso 'Generando certificado autofirmado (solo para pruebas / POC)' 'WARN'
        $san = "2.5.29.17={text}DNS=$($P.PublicHostName)&DNS=$($P.ServerShortName)&IPAddress=$($P.ServerIP)"
        $cert = New-SelfSignedCertificate -Subject "CN=$($P.PublicHostName)" -TextExtension @($san) `
            -CertStoreLocation 'Cert:\LocalMachine\My' -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 `
            -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddYears(2) -FriendlyName "ValidadorCMDB $($P.PublicHostName)"
    }
    $cer = Join-Path $P.Config 'ValidadorCMDB-certificado.cer'
    Export-Certificate -Cert $cert -FilePath $cer -Type CERT | Out-Null
    # El propio servidor confia en el certificado (para las pruebas locales).
    Import-Certificate -FilePath $cer -CertStoreLocation 'Cert:\LocalMachine\Root' | Out-Null
    Write-Paso "Certificado publico para distribuir a los equipos cliente: $cer" 'WARN'
}
$binding = Get-WebBinding -Name $P.SiteName -Protocol https -Port 443
$binding.AddSslCertificate($cert.Thumbprint, 'My')
Write-Paso "Certificado enlazado: $($cert.Subject) (huella $($cert.Thumbprint), vence $($cert.NotAfter.ToString('yyyy-MM-dd')))" 'OK'

# --- 6. Autenticacion de Windows, variables del proxy ----------------------------------
$site = $P.SiteName
Set-WebConfigurationProperty -PSPath $apphost -Location $site -Filter 'system.webServer/security/authentication/anonymousAuthentication' -Name enabled -Value 'False'
Set-WebConfigurationProperty -PSPath $apphost -Location $site -Filter 'system.webServer/security/authentication/windowsAuthentication' -Name enabled -Value 'True'
# El health check queda anonimo (solo devuelve "ok") para el monitoreo.
Set-WebConfigurationProperty -PSPath $apphost -Location "$site/_stcore/health" -Filter 'system.webServer/security/authentication/anonymousAuthentication' -Name enabled -Value 'True'
Set-WebConfigurationProperty -PSPath $apphost -Location "$site/_stcore/health" -Filter 'system.webServer/security/authentication/windowsAuthentication' -Name enabled -Value 'False'
foreach ($var in 'HTTP_X_CMDB_USER', 'HTTP_X_FORWARDED_PROTO') {
    $existe = Get-WebConfigurationProperty -PSPath $apphost -Location $site -Filter 'system.webServer/rewrite/allowedServerVariables' -Name 'Collection' |
        Where-Object { $_.name -eq $var }
    if (-not $existe) {
        Add-WebConfigurationProperty -PSPath $apphost -Location $site -Filter 'system.webServer/rewrite/allowedServerVariables' -Name '.' -Value @{ name = $var }
    }
}
Write-Paso "Autenticacion de Windows activa; grupos autorizados: $roles" 'OK'

# --- 7. Firewall ----------------------------------------------------------------------
$regla = 'Validador CMDB - HTTP/HTTPS'
Get-NetFirewallRule -DisplayName $regla -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $regla -Direction Inbound -Protocol TCP -LocalPort 80, 443 -Action Allow `
    -Profile Domain, Private -RemoteAddress $P.FirewallRemoteAddress | Out-Null
$bloqueo = "Validador CMDB - bloquear puerto interno $($P.AppPort)"
Get-NetFirewallRule -DisplayName $bloqueo -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $bloqueo -Direction Inbound -Protocol TCP -LocalPort $P.AppPort -Action Block | Out-Null
Write-Paso "Firewall: 80/443 permitidos desde $($P.FirewallRemoteAddress -join ', '); $($P.AppPort) bloqueado" 'OK'

# --- 8. Arranque y verificacion -------------------------------------------------------
Start-WebAppPool -Name $pool -ErrorAction SilentlyContinue
Start-Website -Name $site
Start-Sleep -Seconds 2
$anterior = [Net.ServicePointManager]::ServerCertificateValidationCallback
[Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
try {
    $r = Invoke-WebRequest -Uri 'https://127.0.0.1/_stcore/health' -UseBasicParsing -TimeoutSec 15
    Write-Paso "Health check a traves de IIS: HTTP $($r.StatusCode) '$($r.Content.Trim())'" 'OK'
} catch {
    Write-Paso "El health check a traves de IIS fallo: $_. Revise que el servicio este iniciado (estado.ps1)." 'ERROR'
} finally {
    [Net.ServicePointManager]::ServerCertificateValidationCallback = $anterior
}

Write-Paso '=== Publicacion completada. URLs de acceso: ===' 'OK'
Write-Paso "  https://$($P.PublicHostName)   (requiere registro DNS interno)"
Write-Paso "  https://$($P.ServerShortName)"
Write-Paso "  https://$($P.ServerIP)"
Write-Paso '  (HTTP en el puerto 80 redirige a HTTPS; el puerto interno no es accesible desde la red)'
