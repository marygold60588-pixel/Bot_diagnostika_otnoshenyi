# Register Windows Scheduled Task: AtStartup, SYSTEM, no interactive session.
# Does not enable AutoLogon and does not store a user password.
# Run from bot folder:
#   powershell -ExecutionPolicy Bypass -File deploy\install_autostart.ps1

$ErrorActionPreference = "Stop"

$TaskName = "PraktikumTelegramBot"
$BotRoot = Split-Path $PSScriptRoot -Parent
$StartScript = Join-Path $PSScriptRoot "start_bot.ps1"
$LogDir = Join-Path $BotRoot "logs"

if (-not (Test-Path -LiteralPath $StartScript)) {
    throw "Start script not found: $StartScript"
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principalNow = New-Object Security.Principal.WindowsPrincipal($identity)
$isAdmin = $principalNow.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "Administrator rights required for AtStartup as SYSTEM. Requesting elevation..."
    $powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $resultFile = Join-Path $LogDir "install_autostart_result.txt"
    if (Test-Path -LiteralPath $resultFile) {
        Remove-Item -LiteralPath $resultFile -Force
    }
    $proc = Start-Process -FilePath $powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", $MyInvocation.MyCommand.Path
    )
    if ($proc.ExitCode -ne 0) {
        throw "Elevated installer failed with exit code $($proc.ExitCode). Approve the UAC prompt and retry."
    }
    if (Test-Path -LiteralPath $resultFile) {
        Get-Content -LiteralPath $resultFile -Encoding UTF8
    }
    exit $proc.ExitCode
}

$Action = New-ScheduledTaskAction `
    -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$StartScript`"" `
    -WorkingDirectory $BotRoot

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 2) `
    -MultipleInstances IgnoreNew

$Settings.DisallowStartOnRemoteAppSession = $false
$Settings.StopIfGoingOnBatteries = $false
$Settings.IdleSettings.StopOnIdleEnd = $false

$Principal = New-ScheduledTaskPrincipal `
    -UserId "NT AUTHORITY\SYSTEM" `
    -LogonType ServiceAccount `
    -RunLevel Highest

$Trigger = New-ScheduledTaskTrigger -AtStartup
$Trigger.Delay = "PT45S"

try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Principal $Principal `
        -Description "Autostart Telegram bot @praktikum_otnosheniy_bot at Windows startup (SYSTEM, single instance, no interactive logon)" `
        -Force | Out-Null
} catch {
    throw @"
Failed to register AtStartup task as SYSTEM. Administrator rights are required.
The existing task was left unchanged.
No AtLogon fallback is used (that was the previous bug).
Original error: $($_.Exception.Message)
"@
}

$task = Get-ScheduledTask -TaskName $TaskName
if ($task.Principal.LogonType -ne "ServiceAccount") {
    throw "Task LogonType is $($task.Principal.LogonType), expected ServiceAccount."
}
$triggerTypes = @($task.Triggers | ForEach-Object { $_.CimClass.CimClassName })
if ($triggerTypes -notcontains "MSFT_TaskBootTrigger") {
    throw "Task trigger is [$($triggerTypes -join ', ')], expected MSFT_TaskBootTrigger (AtStartup)."
}

Write-Host "Scheduled task registered: $TaskName"
Write-Host "Trigger: AtStartup"
Write-Host "Principal: NT AUTHORITY\SYSTEM / LogonType=ServiceAccount / RunLevel=$($task.Principal.RunLevel)"
Write-Host "Runs without user logon. Password not stored. AutoLogon not enabled."
Write-Host "Multiple instances: IgnoreNew (start_bot.ps1 stops stale processes of this bot only)"
Write-Host "Start script: $StartScript"
Write-Host "Service log: $LogDir\bot_service.log"
Write-Host "Python stdout: $LogDir\bot_stdout.log"
Write-Host "Python stderr: $LogDir\bot_stderr.log"
Write-Host ""
Write-Host "Manual test:"
Write-Host "  Start-ScheduledTask -TaskName $TaskName"

@"
STATUS=OK
Trigger=AtStartup
CimTrigger=$($task.Triggers[0].CimClass.CimClassName)
LogonType=$($task.Principal.LogonType)
UserId=$($task.Principal.UserId)
RunLevel=$($task.Principal.RunLevel)
State=$($task.State)
"@ | Set-Content -LiteralPath (Join-Path $LogDir "install_autostart_result.txt") -Encoding UTF8
