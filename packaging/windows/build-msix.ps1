param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

if (-not $Version) {
    $ControlFile = Join-Path $RepoRoot "src\DEBIAN\control"
    $VersionLine = Select-String -Path $ControlFile -Pattern "^Version:\s*(.+)$" | Select-Object -First 1
    $Version = if ($VersionLine) { $VersionLine.Matches[0].Groups[1].Value.Trim() } else { "3.0.1" }
}

$Version4 = if ($Version -match '^\d+\.\d+\.\d+$') { "$Version.0" } else { $Version }

$IdentityName = if ($env:MSSTORE_IDENTITY_NAME) { $env:MSSTORE_IDENTITY_NAME } else { "Vespronix.VXVoiceInput" }
$PublisherId = if ($env:MSSTORE_PUBLISHER_ID) { $env:MSSTORE_PUBLISHER_ID } else { "CN=E5B7898F-1557-4894-8298-6E5F76AA577D" }
$PublisherDisplayName = if ($env:MSSTORE_PUBLISHER_DISPLAY_NAME) { $env:MSSTORE_PUBLISHER_DISPLAY_NAME } else { "Vespronix" }

$BuiltExe = Join-Path $RepoRoot "dist\VX-Voice-Input.exe"
if (-not (Test-Path $BuiltExe)) {
    throw "Cannot build MSIX: standalone executable not found at $BuiltExe"
}

$Stage = Join-Path ([System.IO.Path]::GetTempPath()) ("vx-msix-" + [System.Guid]::NewGuid().ToString("N"))
$AssetsDir = Join-Path $Stage "Assets"
New-Item -ItemType Directory -Force -Path $AssetsDir | Out-Null

try {
    Copy-Item -Force $BuiltExe (Join-Path $Stage "VX-Voice-Input.exe")

    $TemplatePath = Join-Path $PSScriptRoot "AppxManifest.xml.in"
    $Manifest = Get-Content -Raw -Encoding UTF8 $TemplatePath
    $Manifest = $Manifest.Replace("@IDENTITY_NAME@", $IdentityName)
    $Manifest = $Manifest.Replace("@PUBLISHER@", $PublisherId)
    $Manifest = $Manifest.Replace("@PUBLISHER_DISPLAY_NAME@", $PublisherDisplayName)
    $Manifest = $Manifest.Replace("@VERSION_4PART@", $Version4)
    Set-Content -Path (Join-Path $Stage "AppxManifest.xml") -Value $Manifest -Encoding UTF8

    # Ensure Pillow is available to generate required Microsoft Store PNG assets
    python -c "import PIL" 2>$null
    if ($LASTEXITCODE -ne 0) {
        python -m pip install --quiet pillow
    }

    $SrcIcon = Join-Path $RepoRoot "src\opt\vx-voice-input\app\icon.png"
    python -c @"
from pathlib import Path
from PIL import Image

src = Image.open(r'$SrcIcon').convert('RGBA')
assets = Path(r'$AssetsDir')
bg = (13, 17, 23, 255)  # #0d1117

def save_square(name, size):
    canvas = Image.new('RGBA', (size, size), bg)
    inner = max(1, int(size * 0.82))
    resized = src.resize((inner, inner), Image.Resampling.LANCZOS)
    off = ((size - inner) // 2, (size - inner) // 2)
    canvas.paste(resized, off, resized)
    canvas.save(assets / name, 'PNG')

save_square('StoreLogo.png', 50)
save_square('Square44x44Logo.png', 44)
save_square('Square150x150Logo.png', 150)

wide = Image.new('RGBA', (310, 150), bg)
inner = 110
resized = src.resize((inner, inner), Image.Resampling.LANCZOS)
wide.paste(resized, ((310 - inner) // 2, (150 - inner) // 2), resized)
wide.save(assets / 'Wide310x150Logo.png', 'PNG')
"@

    # Locate Windows SDK makeappx.exe
    $MakeAppx = (Get-Command makeappx.exe -ErrorAction SilentlyContinue).Source
    if (-not $MakeAppx) {
        $SdkCandidates = Get-ChildItem -Path "C:\Program Files (x86)\Windows Kits\10\bin" -Filter "makeappx.exe" -Recurse -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "\\x64\\makeappx\.exe$" } |
            Sort-Object FullName -Descending
        if ($SdkCandidates) {
            $MakeAppx = $SdkCandidates[0].FullName
        }
    }

    if (-not $MakeAppx) {
        throw "makeappx.exe not found in PATH or Windows Kits 10 SDK."
    }

    New-Item -ItemType Directory -Force -Path (Join-Path $RepoRoot "dist") | Out-Null
    $MsixOut = Join-Path $RepoRoot "dist\VX-Voice-Input-$Version-Windows-x64.msix"
    & $MakeAppx pack /d $Stage /p $MsixOut /o
    if (-not (Test-Path $MsixOut)) {
        throw "Expected MSIX package not found: $MsixOut"
    }
    Write-Host "Built MSIX: $MsixOut"
} finally {
    if (Test-Path $Stage) {
        Remove-Item -Recurse -Force $Stage
    }
}
