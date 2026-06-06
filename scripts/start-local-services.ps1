param(
    [switch]$SkipFrontend,
    [switch]$SkipCelery
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$PidDir = Join-Path $Root ".dev-pids"
$LogDir = Join-Path $Root "logs"

New-Item -ItemType Directory -Force -Path $PidDir, $LogDir | Out-Null

function Test-Port {
    param([int]$Port)
    $pattern = "127.0.0.1:$Port|0.0.0.0:$Port|\[::\]:$Port"
    $connection = netstat -ano -p tcp | Select-String -Pattern $pattern | Select-String -Pattern "LISTENING"
    return [bool]$connection
}

function Wait-Port {
    param(
        [int]$Port,
        [int]$TimeoutSeconds = 20
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Port $Port) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Join-ProcessArguments {
    param([string[]]$ArgumentList)

    return ($ArgumentList | ForEach-Object {
        if ($_ -eq "") {
            '""'
        } elseif ($_ -match '[\s"]') {
            '"' + ($_ -replace '"', '\"') + '"'
        } else {
            $_
        }
    }) -join " "
}

function Start-TrackedProcess {
    param(
        [string]$Name,
        [string]$FilePath,
        [string[]]$ArgumentList,
        [string]$WorkingDirectory,
        [string]$PidFile,
        [int]$Port = 0
    )

    if ($Port -gt 0 -and (Test-Port $Port)) {
        Write-Host "$Name already listening on port $Port"
        return
    }

    $arguments = Join-ProcessArguments $ArgumentList
    $logPath = Join-Path $LogDir "$Name.log"
    $command = "`"`"$FilePath`" $arguments > `"$logPath`" 2>&1`""
    $process = Start-Process `
        -FilePath "cmd.exe" `
        -ArgumentList @("/d", "/c", $command) `
        -WorkingDirectory $WorkingDirectory `
        -WindowStyle Hidden `
        -PassThru

    Set-Content -Path $PidFile -Value $process.Id
    Write-Host "Started $Name as PID $($process.Id)"
}

$redis = Join-Path $env:USERPROFILE "scoop\apps\redis\current\redis-server.exe"
$postgres = Join-Path $env:USERPROFILE "scoop\apps\postgresql\current\bin\postgres.exe"
$postgresData = Join-Path $env:USERPROFILE "scoop\persist\postgresql\data"

if ((Test-Path $postgres) -and (Test-Path $postgresData) -and -not (Test-Port 5432)) {
    Start-TrackedProcess `
        -Name "postgres" `
        -FilePath $postgres `
        -ArgumentList @("-D", $postgresData, "-h", "127.0.0.1", "-p", "5432") `
        -WorkingDirectory $Root `
        -PidFile (Join-Path $PidDir "postgres.pid") `
        -Port 5432
} elseif (Test-Port 5432) {
    Write-Host "PostgreSQL already listening on port 5432"
} else {
    Write-Host "PostgreSQL executable or data directory not found"
}
Wait-Port 5432 20 | Out-Null

if ((Test-Path $redis) -and -not (Test-Port 6379)) {
    Start-TrackedProcess `
        -Name "redis" `
        -FilePath $redis `
        -ArgumentList @("--bind", "127.0.0.1", "--port", "6379", "--save", "", "--appendonly", "no") `
        -WorkingDirectory $Root `
        -PidFile (Join-Path $PidDir "redis.pid") `
        -Port 6379
} elseif (Test-Port 6379) {
    Write-Host "Redis already listening on port 6379"
} else {
    Write-Host "Redis executable not found at $redis"
}
Wait-Port 6379 10 | Out-Null

Start-TrackedProcess `
    -Name "backend" `
    -FilePath (Join-Path $Backend "venv\Scripts\python.exe") `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkingDirectory $Backend `
    -PidFile (Join-Path $PidDir "backend.pid") `
    -Port 8000
Wait-Port 8000 20 | Out-Null

if (-not $SkipCelery) {
    Start-TrackedProcess `
        -Name "celery" `
        -FilePath (Join-Path $Backend "venv\Scripts\python.exe") `
        -ArgumentList @("-m", "celery", "-A", "celery_worker.celery_app", "worker", "--loglevel=info", "--pool=solo") `
        -WorkingDirectory $Backend `
        -PidFile (Join-Path $PidDir "celery.pid")
}

if (-not $SkipFrontend) {
    Start-TrackedProcess `
        -Name "frontend" `
        -FilePath "npm.cmd" `
        -ArgumentList @("run", "dev") `
        -WorkingDirectory $Frontend `
        -PidFile (Join-Path $PidDir "frontend.pid") `
        -Port 3000
}

Write-Host ""
Write-Host "Verify:"
Write-Host "  curl.exe http://localhost:8000/health"
Write-Host "  curl.exe -I http://localhost:3000/login"
