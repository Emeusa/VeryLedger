$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$PidDir = Join-Path $Root ".dev-pids"

if (-not (Test-Path $PidDir)) {
    Write-Host "No .dev-pids directory found."
    exit 0
}

function Stop-ProcessTree {
    param([int]$ProcessId)

    Get-CimInstance Win32_Process |
        Where-Object { $_.ParentProcessId -eq $ProcessId } |
        ForEach-Object { Stop-ProcessTree -ProcessId $_.ProcessId }

    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($process) {
        Stop-Process -Id $ProcessId -Force
    }
}

Get-ChildItem -Path $PidDir -Filter "*.pid" | ForEach-Object {
    $name = $_.BaseName
    $pidValue = (Get-Content -Path $_.FullName -ErrorAction SilentlyContinue | Select-Object -First 1)
    if (-not $pidValue) {
        Remove-Item -LiteralPath $_.FullName -Force
        return
    }

    $process = Get-Process -Id ([int]$pidValue) -ErrorAction SilentlyContinue
    if ($process) {
        Write-Host "Stopping $name PID $pidValue"
        Stop-ProcessTree -ProcessId ([int]$pidValue)
    } else {
        Write-Host "$name PID $pidValue is not running"
    }

    Remove-Item -LiteralPath $_.FullName -Force
}
