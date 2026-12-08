# Rebuild RetailPro-POS.apk with automatic sequential versioning (1.0.001 -> 1.0.002 -> ...)
# Usage:
#   .\build-apk.ps1            -> auto-bump patch (+1), e.g. 1.0.001 -> 1.0.002
#   .\build-apk.ps1 -NoBump    -> rebuild current version without bumping
#   .\build-apk.ps1 -Minor     -> bump minor (e.g. 1.0.005 -> 1.1.001)
#   .\build-apk.ps1 -Major     -> bump major (e.g. 1.1.005 -> 2.0.001)

param(
    [switch]$NoBump,
    [switch]$Minor,
    [switch]$Major
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontend = Join-Path $root "frontend"
$android = Join-Path $frontend "android"
$releasesDir = Join-Path $root "releases"
$versionJsonPath = Join-Path $root "version.json"
$versionTsPath = Join-Path $frontend "src\version.ts"
$buildGradlePath = Join-Path $android "app\build.gradle"

# 1. Load & bump version (format: major.minor.NNN, e.g. 1.0.001, 1.0.002...)
if (Test-Path $versionJsonPath) {
    $ver = Get-Content -Raw -Encoding UTF8 $versionJsonPath | ConvertFrom-Json
    $maj = [int]$ver.major
    $min = [int]$ver.minor
    $pat = [int]$ver.patch
} else {
    $maj = 1; $min = 0; $pat = 0
}

if (-not $NoBump) {
    if ($Major) {
        $maj += 1; $min = 0; $pat = 1
    } elseif ($Minor) {
        $min += 1; $pat = 1
    } else {
        $pat += 1
    }
}

$versionName = "{0}.{1}.{2:D3}" -f $maj, $min, $pat
$versionCode = ($maj * 10000) + ($min * 1000) + $pat

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$verObj = [ordered]@{
    major       = $maj
    minor       = $min
    patch       = $pat
    versionName = $versionName
    versionCode = $versionCode
}
[System.IO.File]::WriteAllText($versionJsonPath, ($verObj | ConvertTo-Json) + "`n", $utf8NoBom)

$versionTsText = @"
// Auto-updated by build-apk.ps1
export const APP_VERSION = "$versionName";
export const APP_VERSION_CODE = $versionCode;
"@
[System.IO.File]::WriteAllText($versionTsPath, $versionTsText + "`n", $utf8NoBom)

$gradleText = [System.IO.File]::ReadAllText($buildGradlePath, $utf8NoBom).TrimStart([char]0xFEFF)
$gradleText = [regex]::Replace($gradleText, 'versionCode\s+\d+', "versionCode $versionCode")
$gradleText = [regex]::Replace($gradleText, 'versionName\s+"[^"]+"', "versionName `"$versionName`"")
[System.IO.File]::WriteAllText($buildGradlePath, $gradleText, $utf8NoBom)

Write-Output "=== RetailPro POS APK Version: v$versionName (versionCode: $versionCode) ==="

# 2. Build Frontend + Capacitor + Gradle APK
$env:JAVA_HOME = "C:\Users\Admin\AppData\Local\Android\jdk-21"
$env:ANDROID_HOME = "C:\Users\Admin\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$env:PATH = "$env:JAVA_HOME\bin;$env:ANDROID_HOME\platform-tools;$env:PATH"

Set-Location $frontend
Write-Output "1/3 Building React + Vite frontend..."
npm run build
if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }

Write-Output "2/3 Syncing Capacitor Android assets..."
npx cap sync android
if ($LASTEXITCODE -ne 0) { throw "npx cap sync android failed" }

Write-Output "3/3 Building Android APK via Gradle..."
Set-Location $android
& .\gradlew.bat assembleDebug --no-daemon
if ($LASTEXITCODE -ne 0) { throw "gradlew assembleDebug failed" }

$srcApk = Join-Path $android "app\build\outputs\apk\debug\app-debug.apk"
$dstLatest = Join-Path $root "RetailPro-POS.apk"
New-Item -ItemType Directory -Force -Path $releasesDir | Out-Null
$dstArchived = Join-Path $releasesDir "RetailPro-POS-v$versionName.apk"

Copy-Item -Path $srcApk -Destination $dstLatest -Force
Copy-Item -Path $srcApk -Destination $dstArchived -Force

$info = Get-Item $dstLatest
Write-Output ("Done! Latest APK:   " + $info.FullName + " (" + [math]::Round($info.Length / 1MB, 2) + " MB)")
Write-Output ("Archived release:   " + $dstArchived)
