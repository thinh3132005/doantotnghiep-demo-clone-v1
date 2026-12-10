<#
.SYNOPSIS
    Script 1 lenh de build, dong bo code & khoi dong lai 3 he thong len VPS (217.216.37.150).
    Mac dinh GIU NGUYEN database va file .env dang chay tren VPS (khong lam mat du lieu that).

.EXAMPLE
    .\deploy-vps.ps1                              # Build & deploy ca 3 he thong (POS + SIA-Lite + Kho)
    .\deploy-vps.ps1 -Target pos                  # Chi deploy RetailPro POS
    .\deploy-vps.ps1 -Target sialite -SkipBuild   # Chi update backend Python cua SIA-Lite (nhanh ~5s)
    .\deploy-vps.ps1 -Target warehouse -PushGit -Message "feat: cap nhat kho"
    .\deploy-vps.ps1 -Target pos -SyncDb          # Ghi de luon DB local len VPS (co tu dong backup DB cu)
#>
[CmdletBinding()]
param(
    [ValidateSet("all", "pos", "sialite", "warehouse")]
    [string]$Target = "all",

    [switch]$SkipBuild,
    [switch]$SkipDeps,
    [switch]$SyncDb,
    [switch]$PushGit,

    [string]$Message = "chore: update code"
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
$WorkspaceRoot = $PSScriptRoot
$VpsHost = "thinh-vps"
$VpsIp = "217.216.37.150"
$SiaRoot = "C:\datn\free-react-tailwind-admin-dashboard-main\free-react-tailwind-admin-dashboard-main"

$Targets = if ($Target -eq "all") { @("pos", "sialite", "warehouse") } else { @($Target) }

function Write-Step($Text) {
    Write-Host ""
    Write-Host "==> $Text" -ForegroundColor Cyan
}

function Invoke-GitPushIfRepo([string]$RepoPath, [string]$Label) {
    if (-not (Test-Path (Join-Path $RepoPath ".git"))) {
        Write-Host "  [Bo qua Git] $Label chua la Git repository." -ForegroundColor DarkGray
        return
    }
    Push-Location $RepoPath
    try {
        $status = git status --porcelain
        if (-not $status) {
            Write-Host "  [Git] $Label khong co thay doi moi de commit." -ForegroundColor DarkGray
            return
        }
        Write-Host "  [Git] Dang commit & push $Label..." -ForegroundColor Yellow
        git add -A
        git commit -m $Message
        if ($LASTEXITCODE -ne 0) { throw "git commit that bai cho $Label" }
        git push
        if ($LASTEXITCODE -ne 0) { throw "git push that bai cho $Label" }
        Write-Host "  [Git] Da push thanh cong: $Label" -ForegroundColor Green
    } finally {
        Pop-Location
    }
}

function Invoke-FrontendBuild([string]$FrontendDir, [string]$Label) {
    Write-Host "  [Build] Dang build giao dien $Label..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) {
            throw "npm run build that bai cho $Label"
        }
    } finally {
        Pop-Location
    }
}

# 1. Tuy chon push GitHub truoc khi deploy
if ($PushGit) {
    Write-Step "1. Dong bo len GitHub (-PushGit)"
    if ($Targets -contains "pos") { Invoke-GitPushIfRepo (Join-Path $WorkspaceRoot "retail-web-app") "RetailPro POS" }
    if ($Targets -contains "sialite") { Invoke-GitPushIfRepo $SiaRoot "SIA-Lite BI" }
    if ($Targets -contains "warehouse") { Invoke-GitPushIfRepo (Join-Path $WorkspaceRoot "datn-retail-latest") "Kho Trung Tam" }
}

# 2. Build Frontend (neu khong -SkipBuild)
if (-not $SkipBuild) {
    Write-Step "Build Frontend React"
    if ($Targets -contains "pos") {
        Invoke-FrontendBuild (Join-Path $WorkspaceRoot "retail-web-app\frontend") "RetailPro POS"
    }
    if ($Targets -contains "sialite") {
        Invoke-FrontendBuild $SiaRoot "SIA-Lite BI"
    }
    if ($Targets -contains "warehouse") {
        Invoke-FrontendBuild (Join-Path $WorkspaceRoot "datn-retail-latest\frontend") "Kho Trung Tam"
    }
} else {
    Write-Step "Bo qua build Frontend (-SkipBuild)"
}

# 3. Dong goi tarball sach (loai tru .env, .venv, node_modules, __pycache__, va mac dinh KHONG dong goi file DB)
Write-Step "Dong goi ma nguon (SyncDb=$($SyncDb.IsPresent))"
$TempDir = Join-Path $env:TEMP ("retailpro-deploy-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

$PackScript = Join-Path $TempDir "pack.py"
@'
import sqlite3
import sys
import tarfile
from pathlib import Path

ws = Path(sys.argv[1])
sia_root = Path(sys.argv[2])
out_dir = Path(sys.argv[3])
sync_db = sys.argv[4].lower() == "true"
targets = [x.strip() for x in sys.argv[5].split(",") if x.strip()]

IGNORE = {"__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", ".git", ".DS_Store"}
IGNORE_EXT = {".pyc", ".pyo"}


def make_filter(allow_db: bool):
    def _flt(ti: tarfile.TarInfo):
        p = Path(ti.name)
        if any(part in IGNORE for part in p.parts):
            return None
        if p.name == ".env" or p.name.startswith(".env."):
            return None
        if p.suffix in IGNORE_EXT:
            return None
        if not allow_db and p.suffix in {".db", ".sqlite3", ".db-wal", ".db-shm"}:
            return None
        return ti
    return _flt


def snap_db(src: Path, dst: Path):
    if dst.exists():
        dst.unlink()
    s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    d = sqlite3.connect(str(dst))
    with d:
        s.backup(d)
    s.close()
    d.close()


if "pos" in targets:
    out = out_dir / "pos.tar.gz"
    flt = make_filter(False)
    with tarfile.open(out, "w:gz") as tf:
        tf.add(ws / "retail-web-app/backend/app", arcname="backend/app", filter=flt)
        tf.add(ws / "retail-web-app/backend/requirements.txt", arcname="backend/requirements.txt")
        tf.add(ws / "retail-web-app/frontend/dist", arcname="frontend_dist", filter=flt)
        for extra in ("version.json", "RetailPro-POS.apk"):
            ep = ws / "retail-web-app" / extra
            if ep.exists():
                tf.add(ep, arcname=extra)
        if sync_db:
            snap = out_dir / "retail_pos.db"
            snap_db(ws / "retail-web-app/backend/retail_pos.db", snap)
            tf.add(snap, arcname="backend/retail_pos.db")
    print(f"  pos.tar.gz: {out.stat().st_size / 1024 / 1024:.2f} MB")

if "sialite" in targets:
    out = out_dir / "sialite.tar.gz"
    flt = make_filter(False)
    with tarfile.open(out, "w:gz") as tf:
        tf.add(sia_root / "backend/app", arcname="backend/app", filter=flt)
        if (sia_root / "backend/assets").exists():
            tf.add(sia_root / "backend/assets", arcname="backend/assets", filter=flt)
        tf.add(sia_root / "backend/requirements.txt", arcname="backend/requirements.txt")
        tf.add(sia_root / "dist", arcname="frontend_dist", filter=flt)
        if sync_db:
            snap = out_dir / "sialite.db"
            snap_db(sia_root / "backend/sialite.db", snap)
            tf.add(snap, arcname="backend/sialite.db")
    print(f"  sialite.tar.gz: {out.stat().st_size / 1024 / 1024:.2f} MB")

if "warehouse" in targets:
    out = out_dir / "warehouse.tar.gz"
    flt = make_filter(False)
    with tarfile.open(out, "w:gz") as tf:
        tf.add(ws / "datn-retail-latest/backend", arcname="backend", filter=flt)
        tf.add(ws / "datn-retail-latest/frontend/dist", arcname="frontend_dist", filter=flt)
        if sync_db:
            snap = out_dir / ".local_github_db.sqlite3"
            snap_db(ws / "datn-retail-latest/.local_github_db.sqlite3", snap)
            tf.add(snap, arcname=".local_github_db.sqlite3")
    print(f"  warehouse.tar.gz: {out.stat().st_size / 1024 / 1024:.2f} MB")
'@ | Set-Content -Path $PackScript -Encoding UTF8

try {
    $syncFlag = if ($SyncDb) { "true" } else { "false" }
    $targetsCsv = ($Targets -join ",")
    & python $PackScript $WorkspaceRoot $SiaRoot $TempDir $syncFlag $targetsCsv
    if ($LASTEXITCODE -ne 0) { throw "Dong goi tarball that bai." }

    # 4. Tao script chay tren VPS (tranh loi quote cua Windows SSH) & tai len cung goi cap nhat
    Write-Step "Tai goi cap nhat len VPS ($VpsIp)"
    $TargetListStr = ($Targets -join " ")
    $SkipDepsVal = if ($SkipDeps) { "1" } else { "0" }

    $RemoteScriptContent = @"
#!/usr/bin/env bash
set -euo pipefail
TS=`$(date +%Y%m%d-%H%M%S)
BK_DIR="/opt/retailpro/backups/`$TS"
mkdir -p "`$BK_DIR"

# Tu dong backup DB hien tai tren VPS truoc moi lan cap nhat
[ -f /opt/retailpro/pos/backend/retail_pos.db ] && sqlite3 /opt/retailpro/pos/backend/retail_pos.db ".backup '`$BK_DIR/retail_pos.db'" || true
[ -f /opt/retailpro/sialite/backend/sialite.db ] && sqlite3 /opt/retailpro/sialite/backend/sialite.db ".backup '`$BK_DIR/sialite.db'" || true
[ -f /opt/retailpro/warehouse/.local_github_db.sqlite3 ] && sqlite3 /opt/retailpro/warehouse/.local_github_db.sqlite3 ".backup '`$BK_DIR/warehouse.sqlite3'" || true
ls -1dt /opt/retailpro/backups/* 2>/dev/null | tail -n +11 | xargs -r rm -rf

for T in $TargetListStr; do
    echo ">>> Deploying `$T ..."
    rm -rf "/opt/retailpro/`$T/frontend_dist"
    tar -xzf "/tmp/`$T.tar.gz" -C "/opt/retailpro/`$T"
    rm -f "/tmp/`$T.tar.gz"

    if [ "$SkipDepsVal" != "1" ]; then
        /opt/retailpro/`$T/venv/bin/pip install -r "/opt/retailpro/`$T/backend/requirements.txt" -q
    fi

    if [ "`$T" = "warehouse" ]; then
        cd /opt/retailpro/warehouse/backend
        /opt/retailpro/warehouse/venv/bin/python manage.py migrate --noinput
    fi

    systemctl restart "retailpro-`$T"
done

sleep 2
echo ">>> Service status:"
systemctl is-active nginx retailpro-pos retailpro-sialite retailpro-warehouse
echo ">>> Backup saved at: `$BK_DIR"
"@
    $RemoteScriptPath = Join-Path $TempDir "remote_deploy.sh"
    $Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($RemoteScriptPath, ($RemoteScriptContent -replace "`r`n", "`n"), $Utf8NoBom)

    $FilesToUpload = @($RemoteScriptPath)
    foreach ($t in $Targets) {
        $FilesToUpload += (Join-Path $TempDir "$t.tar.gz")
    }
    & scp @FilesToUpload "${VpsHost}:/tmp/"
    if ($LASTEXITCODE -ne 0) { throw "Upload SCP len VPS that bai." }

    # 5. Backup DB + giai nen + cai deps + restart service tren VPS
    Write-Step "Cap nhat va khoi dong lai dich vu tren VPS"
    & ssh $VpsHost "bash /tmp/remote_deploy.sh && rm -f /tmp/remote_deploy.sh"
    if ($LASTEXITCODE -ne 0) { throw "Cap nhat tren VPS that bai." }

    # 6. Kiem tra Health Check tu ben ngoai
    Write-Step "Kiem tra Health Check public"
    $Checks = @{
        "pos"       = @{ Name = "RetailPro POS"; Url = "http://${VpsIp}/api/health"; Web = "http://${VpsIp}" }
        "sialite"   = @{ Name = "SIA-Lite BI";   Url = "http://${VpsIp}:5173/api/health/"; Web = "http://${VpsIp}:5173" }
        "warehouse" = @{ Name = "Kho Trung Tam"; Url = "http://${VpsIp}:8000/api/health/"; Web = "http://${VpsIp}:8000" }
    }
    foreach ($t in $Targets) {
        $c = $Checks[$t]
        try {
            $resp = Invoke-WebRequest -Uri $c.Url -UseBasicParsing -TimeoutSec 10
            Write-Host ("  [OK {0}] {1,-16} -> {2}" -f $resp.StatusCode, $c.Name, $c.Web) -ForegroundColor Green
        } catch {
            Write-Host ("  [LOI]    {0,-16} -> {1} ({2})" -f $c.Name, $c.Url, $_.Exception.Message) -ForegroundColor Red
            throw "Health check that bai cho $t"
        }
    }

    $Stopwatch.Stop()
    Write-Host ""
    Write-Host ("HOAN TAT DEPLOY TRONG {0:N1}s!" -f $Stopwatch.Elapsed.TotalSeconds) -ForegroundColor Green
} finally {
    if (Test-Path $TempDir) {
        Remove-Item -Recurse -Force $TempDir -ErrorAction SilentlyContinue
    }
}
