[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$node = (Get-Command node.exe -ErrorAction Stop).Source
$stateDirectory = Join-Path $root ".cache\deliverygap-local"
$statePath = Join-Path $root ".cache\local-services.json"

if (-not (Test-Path (Join-Path $root ".env.local"))) {
    throw "Create the ignored .env.local file and configure the Neon database first. See README.md."
}
if (-not (Test-Path $python)) {
    throw "Python environment is missing. Run: uv sync --frozen"
}
if (-not (Test-Path (Join-Path $root "apps\web\node_modules\next\dist\bin\next"))) {
    throw "Frontend dependencies are missing. Run: pnpm.cmd install --frozen-lockfile"
}
if (Test-Path $statePath) {
    throw "A local service manifest already exists. Run .\scripts\stop-local.ps1 before starting again."
}

$env:PYTHONPATH = "$(Join-Path $root 'apps\api');$root"
$env:INTERNAL_API_URL = "http://127.0.0.1:8000"
$env:NEXT_TELEMETRY_DISABLED = "1"
$env:NEXT_DIST_DIR = "deliverygap-local-demo"

$origin = (& $python -c "from app.config import get_settings; print(get_settings().app_origin)" 2>$null)
if ($LASTEXITCODE -ne 0) {
    throw "Application settings are invalid or the configured Neon database is unavailable."
}
$originUri = [Uri]$origin
if ($originUri.Scheme -ne "http" -or $originUri.Host -notin @("localhost", "127.0.0.1")) {
    throw "Local demo startup requires APP_ORIGIN to use http://localhost or http://127.0.0.1."
}

$alembic = Join-Path $root ".venv\Scripts\alembic.exe"
$currentOutput = (& $alembic -c (Join-Path $root "alembic.ini") current 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0) {
    throw "Could not read the configured database migration revision. See the migration instructions in README.md."
}
$headOutput = (& $alembic -c (Join-Path $root "alembic.ini") heads 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0) {
    throw "Could not read repository migration heads."
}
$currentRevision = [regex]::Match($currentOutput, "(?m)^([A-Za-z0-9_]+)(?:\s|$)").Groups[1].Value
$headRevision = [regex]::Match($headOutput, "(?m)^([A-Za-z0-9_]+)(?:\s|$)").Groups[1].Value
if (-not $currentRevision -or -not $headRevision -or $currentRevision -ne $headRevision) {
    throw "Database revision '$currentRevision' does not match repository head '$headRevision'. Review the pending migration, then run: .\.venv\Scripts\alembic.exe upgrade head"
}

$storageProbe = @'
from app.config import get_settings
from app.source_storage import get_storage
s = get_settings()
store = get_storage()
if s.source_storage_backend == "s3":
    store.client.head_bucket(Bucket=store.bucket)
print(s.source_storage_backend)
'@
$storage = ($storageProbe | & $python - 2>$null)
if ($LASTEXITCODE -ne 0) {
    throw "Configured private storage is unavailable. Check AWS_* values or explicitly set SOURCE_STORAGE_BACKEND=filesystem in .env.local."
}

$ports = @(3000, 8000)
foreach ($port in $ports) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Stop that specific local service before starting this demo."
    }
}

New-Item -ItemType Directory -Path $stateDirectory -Force | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$processes = @()
$started = @()

function Start-LocalProcess([string]$name, [string]$file, [string[]]$arguments, [string]$workingDirectory) {
    $stdout = Join-Path $stateDirectory "$stamp-$name.out.log"
    $stderr = Join-Path $stateDirectory "$stamp-$name.err.log"
    $process = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $workingDirectory `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
    $record = [pscustomobject]@{
        name = $name
        id = $process.Id
        startTicks = $process.StartTime.ToUniversalTime().Ticks
        marker = switch ($name) {
            "api" { "uvicorn app.main:app" }
            "worker" { "scripts.local_worker" }
            "web" { "next dev" }
        }
    }
    $script:processes += $record
    $script:started += $process.Id
    return $record
}

function Wait-ForHttp([string]$url, [int]$timeoutSeconds, [int]$processId, [string]$name) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (-not (Get-Process -Id $processId -ErrorAction SilentlyContinue)) {
            throw "$name exited before becoming ready. Logs are in $stateDirectory."
        }
        try {
            $response = Invoke-WebRequest -Uri $url -TimeoutSec 3 -UseBasicParsing
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400) {
                return
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    throw "$name did not become ready at $url. Logs are in $stateDirectory."
}

try {
    $api = Start-LocalProcess "api" $python @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") (Join-Path $root "apps\api")
    Wait-ForHttp "http://127.0.0.1:8000/api/v1/health/ready" 90 $api.id "API"

    $worker = Start-LocalProcess "worker" $python @("-m", "scripts.local_worker") $root
    Start-Sleep -Seconds 2
    if (-not (Get-Process -Id $worker.id -ErrorAction SilentlyContinue)) {
        throw "Local database-polling worker exited. Logs are in $stateDirectory."
    }

    $web = Start-LocalProcess "web" $node @("node_modules/next/dist/bin/next", "dev", "--hostname", "127.0.0.1", "--port", "3000") (Join-Path $root "apps\web")
    Wait-ForHttp "$($origin.TrimEnd('/'))/login" 120 $web.id "Web application"

    @($processes | ForEach-Object {
        [pscustomobject]@{
            name = $_.name
            id = $_.id
            startTicks = $_.startTicks
        }
    }) | ConvertTo-Json | Set-Content -Path $statePath -Encoding UTF8
    Write-Output "DeliveryGap local demo is ready."
    Write-Output "Web: $($origin.TrimEnd('/'))/login"
    Write-Output "API readiness: http://127.0.0.1:8000/api/v1/health/ready"
    Write-Output "Database migration: $currentRevision (repository head)"
    Write-Output "Source storage: $storage"
    Write-Output "Background jobs: local database-polling worker (Redis is not required)"
    Write-Output "Logs: $stateDirectory"
    Write-Output "Stop these services with: .\scripts\stop-local.ps1"
} catch {
    foreach ($processId in $started) {
        Stop-Process -Id $processId -ErrorAction SilentlyContinue
    }
    throw
}
