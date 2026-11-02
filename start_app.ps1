Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "       AreneSha AI Labs - YOLOv8 Vision Platform        " -ForegroundColor Yellow
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Launching AreneSha Vision Platform on http://127.0.0.1:8000 ..." -ForegroundColor Yellow
Set-Location -Path "$PSScriptRoot\backend"
python app.py
