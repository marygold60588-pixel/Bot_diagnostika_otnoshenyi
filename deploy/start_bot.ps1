# Single-instance launcher for THIS Telegram bot (Task Scheduler).
# Stops only app.main processes of this project, then starts one detached instance.

$ErrorActionPreference = "Stop"

$BotRoot = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $BotRoot ".venv\Scripts\python.exe"
$LogDir = Join-Path $BotRoot "logs"
$LogFile = Join-Path $LogDir "bot_service.log"
$StdoutLog = Join-Path $LogDir "bot_stdout.log"
$StderrLog = Join-Path $LogDir "bot_stderr.log"
$Marker = Join-Path $BotRoot "data\bot_service.pid"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $BotRoot "data") | Out-Null

function Write-Log([string]$Message) {
    $line = "{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $Message
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Output $line
}

function Get-BotProcesses {
    $root = $BotRoot.TrimEnd("\")
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.Name -match '^python(w)?\.exe$' -and
            $_.CommandLine -and
            ($_.CommandLine -like "*-m app.main*" -or $_.CommandLine -like "*-m*app.main*") -and
            ($_.CommandLine -like "*$root*" -or $_.CommandLine -like "*$Python*")
        }
}

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Log "ERROR: Python not found: $Python"
    exit 1
}

$existing = @(Get-BotProcesses)
if ($existing.Count -gt 0) {
    Write-Log "Stopping $($existing.Count) existing bot process(es) for $BotRoot"
    foreach ($proc in $existing) {
        try {
            Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
            Write-Log "Stopped PID $($proc.ProcessId)"
        } catch {
            Write-Log "WARN: could not stop PID $($proc.ProcessId): $_"
        }
    }
    Start-Sleep -Seconds 3
}

$leftover = @(Get-BotProcesses)
$deadline = (Get-Date).AddSeconds(10)
while ($leftover.Count -gt 0 -and (Get-Date) -lt $deadline) {
    foreach ($proc in $leftover) {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 1
    $leftover = @(Get-BotProcesses)
}
if ($leftover.Count -gt 0) {
    Write-Log "ERROR: stale bot process(es) still running: $($leftover.ProcessId -join ', ')"
    exit 1
}

foreach ($logPath in @($StdoutLog, $StderrLog)) {
    try {
        if (Test-Path -LiteralPath $logPath) {
            Remove-Item -LiteralPath $logPath -Force -ErrorAction Stop
        }
    } catch {
        Write-Log "WARN: could not reset $($logPath): $_"
    }
}

Write-Log "Starting bot: $Python -u -m app.main"
Write-Log "Python stdout: $StdoutLog"
Write-Log "Python stderr: $StderrLog"

$started = Start-Process `
    -FilePath $Python `
    -ArgumentList "-u", "-m", "app.main" `
    -WorkingDirectory $BotRoot `
    -RedirectStandardOutput $StdoutLog `
    -RedirectStandardError $StderrLog `
    -PassThru

Start-Sleep -Seconds 5

$running = @(Get-BotProcesses)
if ($running.Count -eq 0) {
    $tail = ""
    if (Test-Path -LiteralPath $StderrLog) {
        $tail = (Get-Content -LiteralPath $StderrLog -Raw -ErrorAction SilentlyContinue)
    }
    if (-not $tail -and (Test-Path -LiteralPath $StdoutLog)) {
        $tail = (Get-Content -LiteralPath $StdoutLog -Raw -ErrorAction SilentlyContinue)
    }
    Write-Log "ERROR: bot process did not stay running. Python output: $tail"
    exit 1
}

$leafPid = ($running | Sort-Object ProcessId -Descending | Select-Object -First 1).ProcessId
Set-Content -Path $Marker -Value $leafPid -Encoding ASCII
Write-Log "Bot started. Leaf PID=$leafPid. Running processes: $($running.Count). Launcher exits; python keeps running."
exit 0
