$ErrorActionPreference = "Stop"

$services = @(
    "services/identity-service",
    "services/workspace-service",
    "services/authorization-service"
)

if (-not $env:TEST_DATABASE_URL -and -not $env:TEST_USE_SQLITE) {
    $env:TEST_USE_SQLITE = "True"
}

$rootDir = Get-Location
$pythonExe = Join-Path $rootDir ".venv\Scripts\python.exe"
$pytestExe = Join-Path $rootDir ".venv\Scripts\pytest.exe"

foreach ($svc in $services) {
    Write-Host "`n=== Checking & Testing $svc ===" -ForegroundColor Cyan
    Push-Location $svc
    try {
        & $pythonExe manage.py check --settings=config.settings.testing
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        & $pytestExe
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    finally {
        Pop-Location
    }
}
