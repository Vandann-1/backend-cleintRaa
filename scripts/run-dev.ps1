param(
    [ValidateSet("all", "identity", "workspace", "authorization")]
    [string]$Service = "all",
    [switch]$SkipMigrate
)

$ErrorActionPreference = "Stop"
$rootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$pythonExe = Join-Path $rootDir ".venv\Scripts\python.exe"

if (-not (Test-Path $pythonExe)) {
    Write-Error "Virtual environment not found at $pythonExe"
}

$serviceConfigs = @(
    @{ Name = "identity"; Path = "services\identity-service"; Port = 8001 },
    @{ Name = "workspace"; Path = "services\workspace-service"; Port = 8002 },
    @{ Name = "authorization"; Path = "services\authorization-service"; Port = 8003 }
)

if ($Service -ne "all") {
    $serviceConfigs = $serviceConfigs | Where-Object { $_.Name -eq $Service }
}

if (-not $SkipMigrate) {
    foreach ($svc in $serviceConfigs) {
        $managePy = Join-Path $rootDir "$($svc.Path)\manage.py"
        Write-Host "Migrating $($svc.Name)-service..." -ForegroundColor Cyan
        & $pythonExe $managePy migrate --noinput
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}

if ($serviceConfigs.Count -eq 1) {
    $svc = $serviceConfigs[0]
    $managePy = Join-Path $rootDir "$($svc.Path)\manage.py"
    Write-Host "Starting $($svc.Name)-service at http://127.0.0.1:$($svc.Port) ..." -ForegroundColor Green
    & $pythonExe $managePy runserver "127.0.0.1:$($svc.Port)"
    exit $LASTEXITCODE
}

$processes = @()
try {
    foreach ($svc in $serviceConfigs) {
        $managePy = Join-Path $rootDir "$($svc.Path)\manage.py"
        Write-Host "Starting $($svc.Name)-service at http://127.0.0.1:$($svc.Port)/api/v1/docs/" -ForegroundColor Green
        $proc = Start-Process -FilePath $pythonExe `
            -ArgumentList $managePy, "runserver", "127.0.0.1:$($svc.Port)", "--noreload" `
            -PassThru -NoNewWindow
        $processes += $proc
    }

    Write-Host "`nAll 3 Django services running (no Docker). Press Ctrl+C to stop." -ForegroundColor Yellow
    Wait-Process -Id ($processes | ForEach-Object { $_.Id })
}
finally {
    foreach ($proc in $processes) {
        if ($proc -and -not $proc.HasExited) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
