$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "Khoi dong RetailPro Backend (port 8010)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8010"

Write-Host "Khoi dong RetailPro Frontend (port 5174)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"

Write-Host "He thong san sang tai: http://localhost:5174 (API Docs: http://127.0.0.1:8010/docs)" -ForegroundColor Yellow
