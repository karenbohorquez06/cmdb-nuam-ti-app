<#
.SYNOPSIS
    Prepara el paquete para servidores SIN Internet. Ejecutelo en un equipo CON Internet
    (Windows x64) dentro del paquete descomprimido. Descarga:
      - wheels\ : todas las dependencias de Python para Windows x64 / CPython 3.13
      - tools\  : WinSW (servicio), URL Rewrite y ARR (IIS)
    Luego comprima de nuevo la carpeta y copiela al servidor: los instaladores detectan wheels\ y tools\.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\preparar-instalacion-offline.ps1 -Python "C:\Program Files\Python313\python.exe"
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'), [string]$Python = 'python')
. (Join-Path $PSScriptRoot 'comun.ps1')
$P = Get-Parametros $Parametros
$wheels = Join-Path $script:PaqueteRaiz 'wheels'
$tools = Join-Path $script:PaqueteRaiz 'tools'
New-Item -ItemType Directory -Force -Path $wheels, $tools | Out-Null

Write-Paso 'Descargando dependencias de Python (win_amd64, CPython 3.13)'
Invoke-Nativo $Python @('-m', 'pip', 'download', '-r', (Join-Path $script:PaqueteRaiz 'requirements-lock.txt'),
    '-d', $wheels, '--only-binary=:all:', '--platform', 'win_amd64', '--python-version', '3.13',
    '--implementation', 'cp') 'pip download'

$componentes = @(
    @{ Url = $P.WinSWUrl; Nombre = 'WinSW-x64.exe' },
    @{ Url = $P.UrlRewriteUrl; Nombre = 'rewrite_amd64_en-US.msi' },
    @{ Url = $P.ArrUrl; Nombre = 'requestRouter_amd64.msi' }
)
foreach ($c in $componentes) {
    $destino = Join-Path $tools $c.Nombre
    if (-not (Test-Path $destino)) {
        Write-Paso "Descargando $($c.Nombre)"
        Invoke-WebRequest -Uri $c.Url -OutFile $destino -UseBasicParsing
    }
}
$sumas = Get-ChildItem $wheels, $tools -File | ForEach-Object {
    '{0}  {1}' -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.Name }
Set-Content -Path (Join-Path $script:PaqueteRaiz 'SHA256SUMS-offline.txt') -Value $sumas -Encoding ASCII
Write-Paso ("Listo: {0} paquetes en wheels\ y componentes en tools\ (hashes en SHA256SUMS-offline.txt)" -f
    (Get-ChildItem $wheels -File).Count) 'OK'
