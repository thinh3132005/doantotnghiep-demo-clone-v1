$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Đang tạo môi trường Python ảo (.venv)..." -ForegroundColor Cyan
    python -m venv .venv
    .\.venv\Scripts\pip.exe install -r requirements.txt
}
Write-Host "Đang khởi chạy SIA-Lite Standalone FastAPI Backend tại http://127.0.0.1:8000 (Swagger: http://127.0.0.1:8000/docs)..." -ForegroundColor Green
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
