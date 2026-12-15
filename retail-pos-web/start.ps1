$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$apiPort = '8010'
$localConfig = Join-Path $root 'frontend/.env.local'
if (Test-Path -LiteralPath $localConfig) {
    foreach ($line in Get-Content -LiteralPath $localConfig) {
        if ($line -match '^POS_API_PORT=(\d{1,5})$') { $apiPort = $Matches[1] }
    }
}
if ($env:POS_API_PORT) { $apiPort = $env:POS_API_PORT }
if ($apiPort -notmatch '^\d{1,5}$' -or [int]$apiPort -lt 1 -or [int]$apiPort -gt 65535) {
    throw 'Invalid POS_API_PORT'
}
Write-Host "Khoi dong RetailPro Backend (port $apiPort)..." -ForegroundColor Cyan
Start-Process powershell -WindowStyle Hidden -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port $apiPort"

Write-Host "Khoi dong RetailPro Frontend (port 5174)..." -ForegroundColor Green
Start-Process powershell -WindowStyle Hidden -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"

Write-Host "He thong san sang tai: http://localhost:5174 (API Docs: http://127.0.0.1:${apiPort}/docs)" -ForegroundColor Yellow
