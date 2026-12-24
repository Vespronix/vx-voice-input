$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

$ControlFile = Join-Path $RepoRoot "src\DEBIAN\control"
$VersionLine = Select-String -Path $ControlFile -Pattern "^Version:\s*(.+)$" | Select-Object -First 1
$Version = if ($VersionLine) { $VersionLine.Matches[0].Groups[1].Value.Trim() } else { "2.3.0" }

# Secret leak guard before packaging
$Leak = Select-String -Path (Get-ChildItem -Path "src\opt\vx-voice-input" -Recurse -File) -Pattern "AIza" -ErrorAction SilentlyContinue
if ($Leak) {
    throw "FAIL: Hardcoded API key pattern detected!"
}

python -m pip install --upgrade pip pyinstaller -r requirements.txt
python -m PyInstaller --noconfirm --clean packaging/windows/vx-voice-input.spec

New-Item -ItemType Directory -Force -Path "dist" | Out-Null
$BuiltExe = Join-Path $RepoRoot "dist\VX-Voice-Input.exe"
$TargetExe = Join-Path $RepoRoot "dist\VX-Voice-Input-$Version-Windows-x64.exe"
if (-not (Test-Path $BuiltExe)) {
    throw "Expected executable not found: $BuiltExe"
}
Move-Item -Force $BuiltExe $TargetExe
Write-Host "Built: $TargetExe"
