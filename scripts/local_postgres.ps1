param([ValidateSet('start','stop')][string]$Action = 'start', [string]$PgBin = 'C:\Program Files\PostgreSQL\18\bin')
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path $PSScriptRoot -Parent
$DataPath = Join-Path $ProjectRoot 'outputs\postgres-test'
$LogPath = Join-Path $ProjectRoot 'outputs\postgres-test.log'
# Cluster de dÃ©monstration local uniquement, sans donnÃ©es sensibles.
# trust permet les connexions locales sans mot de passe ; ne pas exposer ce port.
if ($Action -eq 'start') {
    New-Item -ItemType Directory -Force -Path (Join-Path $ProjectRoot 'outputs') | Out-Null
    if (-not (Test-Path (Join-Path $DataPath 'PG_VERSION'))) {
        & (Join-Path $PgBin 'initdb.exe') -D $DataPath -U salesforecast_test -A trust --encoding=UTF8 --locale=C
        if ($LASTEXITCODE -ne 0) { throw 'initdb a Ã©chouÃ©' }
    }
    & (Join-Path $PgBin 'pg_ctl.exe') -D $DataPath -l $LogPath -o '-h 127.0.0.1 -p 55432' -w start
} else {
    & (Join-Path $PgBin 'pg_ctl.exe') -D $DataPath -m fast -w stop
}
if ($LASTEXITCODE -ne 0) { throw 'pg_ctl a Ã©chouÃ©' }
