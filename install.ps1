# Instalace familiara na Windows 10/11 z tohoto repozitáře: balíček přes uv, pak `familiar install`.
#
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-Autostart] [-DryRun]
#
# Potřebuje uv (winget install astral-sh.uv); Python 3.12 si uv stáhne sám. uv dá familiar.exe,
# familiarw.exe (bez konzole) a familiar-emit.exe do ~/.local/bin, `familiar install` pak doplní
# hooky do ~/.claude/settings.json, zástupce v nabídce Start a s -Autostart i do Po spuštění.
param([switch]$Autostart, [switch]$DryRun)
$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot

$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error 'chybí uv: winget install astral-sh.uv (pak otevři nový terminál)'
}

$args_ = @('install', '--source', $repo, '--via', 'uv')
if ($Autostart) { $args_ += '--autostart' }
if ($DryRun) {
    Write-Host "nanečisto: uv tool install --python 3.12 --reinstall-package familiar $repo"
    $args_ += '--dry-run'
} else {

    if (Get-Command familiar -ErrorAction SilentlyContinue) {
        familiar stop | Out-Null     # spuštěný familiar.exe nejde přepsat

    }
    uv tool install --python 3.12 --force --reinstall-package familiar $repo
    if ($LASTEXITCODE -ne 0) { Write-Error 'uv tool install selhal' }
}

$bin = Join-Path $env:USERPROFILE '.local\bin'
& (Join-Path $bin 'familiar.exe') @args_
if (-not $DryRun) {
    & (Join-Path $bin 'familiar.exe') start
    Write-Host 'hotovo: familiar doctor zkontroluje instalaci; hooky platí v nových session claude'
}
