$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

$ControlFile = Join-Path $RepoRoot "src\DEBIAN\control"
$VersionLine = Select-String -Path $ControlFile -Pattern "^Version:\s*(.+)$" | Select-Object -First 1
$Version = if ($VersionLine) { $VersionLine.Matches[0].Groups[1].Value.Trim() } else { "2.4.0" }

# Secret leak guard before packaging (exclude __pycache__/.pyc and match real Google API key pattern)
$FilesToScan = Get-ChildItem -Path "src\opt\vx-voice-input" -Recurse -File | Where-Object {
    $_.FullName -notmatch "__pycache__" -and $_.Extension -ne ".pyc"
}
$Leak = Select-String -Path $FilesToScan -Pattern "AIza[0-9A-Za-z_-]{20,}" -ErrorAction SilentlyContinue
if ($Leak) {
    throw "FAIL: Hardcoded API key pattern detected!"
}

python -m pip install --upgrade pip pyinstaller -r requirements.txt
python -m PyInstaller --noconfirm --clean packaging/windows/vx-voice-input.spec

New-Item -ItemType Directory -Force -Path "dist" | Out-Null
$BuiltExe = Join-Path $RepoRoot "dist\VX-Voice-Input.exe"
if (-not (Test-Path $BuiltExe)) {
    throw "Expected executable not found: $BuiltExe"
}

# Build traditional Windows Setup Installer via Inno Setup 6 (pre-installed on GitHub windows-latest)
$IsccPath = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $IsccPath) {
    $Candidate = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if (Test-Path $Candidate) {
        $IsccPath = $Candidate
    }
}

# Build Microsoft Store MSIX package while standalone VX-Voice-Input.exe is present
$MsixScript = Join-Path $PSScriptRoot "build-msix.ps1"
if (Test-Path $MsixScript) {
    & $MsixScript -Version $Version
}

if ($IsccPath) {
    & $IsccPath "/DAppVersion=$Version" "packaging\windows\installer.iss"
    Remove-Item -Force $BuiltExe
    $SetupExe = Join-Path $RepoRoot "dist\VX-Voice-Input-$Version-Windows-x64-Setup.exe"
    if (-not (Test-Path $SetupExe)) {
        throw "Expected installer not found: $SetupExe"
    }
    Write-Host "Built Installer: $SetupExe"
} else {
    $TargetExe = Join-Path $RepoRoot "dist\VX-Voice-Input-$Version-Windows-x64.exe"
    Move-Item -Force $BuiltExe $TargetExe
    Write-Host "Built Portable (ISCC not found): $TargetExe"
}
