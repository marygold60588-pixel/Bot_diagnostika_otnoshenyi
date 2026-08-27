# Stop bot processes for this project only.

$BotRoot = Split-Path $PSScriptRoot -Parent
$Python = Join-Path $BotRoot ".venv\Scripts\python.exe"
$Marker = Join-Path $BotRoot "data\bot_service.pid"
$root = $BotRoot.TrimEnd("\")

$procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object {
        $_.Name -match '^python(w)?\.exe$' -and
        $_.CommandLine -and
        ($_.CommandLine -like "*-m app.main*" -or $_.CommandLine -like "*-m*app.main*") -and
        ($_.CommandLine -like "*$root*" -or $_.CommandLine -like "*$Python*")
    }

if ($procs) {
    foreach ($p in $procs) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped PID $($p.ProcessId)"
    }
} else {
    Write-Host "No bot processes found for $BotRoot"
}

if (Test-Path -LiteralPath $Marker) {
    Remove-Item -LiteralPath $Marker -Force
}
