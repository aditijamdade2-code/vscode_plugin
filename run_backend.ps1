Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "       AreneSha AI Labs - Lyra CPU Engine" -ForegroundColor Cyan
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host ""
$conns = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $conns) {
    if ($c.OwningProcess) {
        Write-Host "Stopping previous server on Port 8000 (PID: $($c.OwningProcess))..." -ForegroundColor Yellow
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}
Start-Sleep -Seconds 1
Set-Location "$PSScriptRoot\backend"
Write-Host "Starting Engine on http://127.0.0.1:8000 ..." -ForegroundColor Green
python app.py
