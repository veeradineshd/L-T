$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $Root ".originx_pids.json"

if (Test-Path $PidFile) {
    $pids = Get-Content $PidFile | ConvertFrom-Json
    foreach ($prop in $pids.PSObject.Properties) {
        $pidVal = [int]$prop.Value
        try {
            Stop-Process -Id $pidVal -Force -ErrorAction Stop
            Write-Host "Stopped $($prop.Name) (PID $pidVal)"
        } catch {
            Write-Host "$($prop.Name) (PID $pidVal) already stopped."
        }
    }
    Remove-Item $PidFile -Force
} else {
    Write-Host "No .originx_pids.json found."
}
