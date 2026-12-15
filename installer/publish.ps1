param([Parameter(Mandatory=$true)][string]$Tag)
$ErrorActionPreference='Stop'
if ($Tag -notmatch '^martvi-setup-v\d+\.\d+\.\d+$') {throw 'Expected martvi-setup-vX.Y.Z'}
Push-Location $PSScriptRoot
try {
    $url=git remote get-url --push origin
    if ($url -cnotmatch '^(?:https://github\.com/|git@github\.com:)([a-zA-Z0-9_-]+/[\w.-]+?)(?:\.git)?$') {throw 'Check GitHub origin'}
    $repo=$Matches[1]
    $status=git status --porcelain
    if ($LASTEXITCODE -or $status) {throw 'Commit reviewed changes first'}
    $rev=git rev-parse HEAD
    $visibility=gh repo view $repo --json visibility --jq .visibility
    if ($LASTEXITCODE -or $visibility -ne 'PUBLIC') {throw 'Public GitHub repository required'}
    & "$PSScriptRoot\build.ps1" -Repository $repo
    if ((Read-Host "Publish $rev to $repo main and $Tag? Type YES") -cne 'YES') {return}
    git push origin ($rev + ':refs/heads/main')
    if ($LASTEXITCODE) {throw 'Push failed'}
    $file="$env:USERPROFILE\Downloads\MartVi-Setup.exe"
    gh release create $Tag $file "$file.sha256" --repo $repo --target $rev --latest=false --title "MartVi Insight - Windows / Ubuntu ($Tag)" --notes "Windows x64, OpenSSH, Ubuntu x86_64. https://github.com/$repo/blob/$rev/installer/README.md"
    if ($LASTEXITCODE) {throw 'Release failed'}
} finally {Pop-Location}
