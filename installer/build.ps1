param([string]$Repository='thinh3132005/doantotnghiep-demo-clone-v1',
      [string]$OutputDir="$env:USERPROFILE\Downloads")
$ErrorActionPreference='Stop'
if ($Repository -cnotmatch '^[A-Za-z0-9_-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*$') {throw 'Invalid repository'}
$rev=git -C $PSScriptRoot rev-parse HEAD
if ($rev -cnotmatch '^[0-9a-f]{40}$') {throw 'Invalid revision'}
$bootstrap=[IO.Path]::GetTempFileName()
try {
    $source=[IO.File]::ReadAllText("$PSScriptRoot\bootstrap.sh").Replace("__REVISION__",$rev).Replace("__REPO__",$Repository).Replace([string][char]13,"")
    [IO.File]::WriteAllText($bootstrap,$source,[Text.UTF8Encoding]::new($false))
    $out=Join-Path (Resolve-Path $OutputDir).Path 'MartVi-Setup.exe'
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:exe /platform:x64 /optimize+ "/resource:$bootstrap,bootstrap" "/out:$out" "$PSScriptRoot\Program.cs"
    if ($LASTEXITCODE) {throw 'Build failed'}
    & $out --self-test
    if ($LASTEXITCODE) {throw 'Self-test failed'}
    $hash=(Get-FileHash -LiteralPath $out -Algorithm SHA256).Hash
    Set-Content -Encoding Ascii -LiteralPath "$out.sha256" -Value "$hash  MartVi-Setup.exe"
    Write-Host "$out  $hash"
} finally {Remove-Item -LiteralPath $bootstrap}
