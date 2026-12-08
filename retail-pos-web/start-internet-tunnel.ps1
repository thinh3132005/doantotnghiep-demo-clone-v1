# Start public Cloudflare HTTPS Tunnel for RetailPro POS Backend (port 8010)
# Allows Android APK (RetailPro-POS.apk) to connect over 4G/5G or any Wi-Fi anywhere.

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $root "tools\cloudflared.exe"

Write-Output "Dang mo Cloudflare HTTPS Tunnel toi RetailPro POS (127.0.0.1:8010)..."
Write-Output "Giu cua so nay mo khi su dung app tren dien thoai bang 4G/5G hoac Wi-Fi khac."
Write-Output ""

& $exe tunnel --no-autoupdate --protocol http2 --url http://127.0.0.1:8010
