# Kịch bản khởi chạy trọn bộ Đồ án SIA-Lite (Frontend + Backend FastAPI) bằng 1 lệnh duy nhất
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

Write-Host "1/2 Đang khởi chạy Backend FastAPI (http://127.0.0.1:8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "$Root\backend\run_server.ps1"

Start-Sleep -Seconds 2
Write-Host "2/2 Đang khởi chạy Giao diện Web SIA-Lite (http://localhost:5173)..." -ForegroundColor Green
Set-Location $Root
npm run dev
