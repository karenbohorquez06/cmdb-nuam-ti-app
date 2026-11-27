<#
.SYNOPSIS
    Vuelve a una version anterior ya instalada en releases\ (por defecto, la previa a la actual).
.EXAMPLE
    .\rollback.ps1                 # vuelve a la version anterior
    .\rollback.ps1 -Version 1.0.0  # vuelve a una version concreta
    .\rollback.ps1 -Listar         # muestra las versiones disponibles y el historial
    .\rollback.ps1 -RestaurarConfigDesde C:\Apps\ValidadorCMDB\backups\respaldo-AAAAMMDD-HHMMSS.zip
#>
param([string]$Parametros = (Join-Path $PSScriptRoot 'parametros.psd1'), [string]$Version, [switch]$Listar,
      [string]$RestaurarConfigDesde)
. (Join-Path $PSScriptRoot 'comun.ps1')
. (Join-Path $PSScriptRoot 'release.ps1')
Assert-Administrador
$P = Get-Parametros $Parametros
Start-LogDespliegue $P
$actual = Get-ReleaseActual $P
$hist = Join-Path $P.Releases 'historial.txt'

if ($Listar) {
    foreach ($d in Get-ChildItem $P.Releases -Directory | Sort-Object LastWriteTime -Descending) {
        $marca = if ($d.FullName -eq $actual) { '* (activa)' } else { '' }
        Write-Host "$($d.Name) $marca"
    }
    if (Test-Path $hist) { Write-Host ''; Write-Host 'Historial de activaciones:'; Get-Content $hist -Tail 10 }
    return
}

if ($Version) {
    $destino = Join-Path $P.Releases $Version
    if (-not (Test-Path (Join-Path $destino '.venv\Scripts\python.exe'))) {
        throw "La version $Version no esta instalada en $($P.Releases). Use -Listar."
    }
} else {
    $previas = @()
    if (Test-Path $hist) {
        $previas = @(Get-Content $hist | ForEach-Object { ($_ -split ' activa ')[1] } | Where-Object { $_ })
        [array]::Reverse($previas)
    }
    $nombre = $previas | Where-Object {
        ((Join-Path $P.Releases $_) -ne $actual) -and (Test-Path (Join-Path $P.Releases $_)) } | Select-Object -First 1
    if (-not $nombre) { throw 'No hay una version anterior disponible. Use -Listar y -Version.' }
    $destino = Join-Path $P.Releases $nombre
}

Write-Paso "=== Rollback: $(Split-Path $actual -Leaf) -> $(Split-Path $destino -Leaf) ==="
if ($RestaurarConfigDesde) {
    & (Join-Path $PSScriptRoot 'restaurar.ps1') -Parametros $Parametros -Respaldo $RestaurarConfigDesde -SinReiniciar
}
if (-not (Switch-Release $P $destino)) {
    Write-Paso 'La version de destino no responde; se reactiva la version previa al rollback' 'ERROR'
    Switch-Release $P $actual | Out-Null
    exit 1
}
Write-Paso '=== Rollback completado ===' 'OK'
