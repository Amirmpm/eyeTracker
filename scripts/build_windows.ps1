$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable exited with code $LASTEXITCODE"
    }
}

$pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($pythonLauncher) {
    $createVenvExecutable = $pythonLauncher.Source
    $createVenvArguments = @("-3.11", "-m", "venv")
} else {
    $pythonLauncher = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonLauncher) {
        throw "Install 64-bit Python 3.11 before building GazePilot."
    }
    $createVenvExecutable = $pythonLauncher.Source
    $createVenvArguments = @("-m", "venv")
}

$envDir = Join-Path $root ".build-venv"
if (Test-Path $envDir) {
    Remove-Item $envDir -Recurse -Force
}
$createVenvArguments += $envDir
& $createVenvExecutable @createVenvArguments
if ($LASTEXITCODE -ne 0) {
    throw "Could not create the isolated Windows build environment."
}
$venvPython = Join-Path $envDir "Scripts\python.exe"
Invoke-Checked -Executable $venvPython -Arguments @(
    "-c",
    "import sys; assert sys.version_info[:2] == (3, 11) and sys.maxsize > 2**32, sys.version"
)
Invoke-Checked -Executable $venvPython -Arguments @("-m", "pip", "install", "--upgrade", "pip")
Invoke-Checked -Executable $venvPython -Arguments @("-m", "pip", "install", "-r", "requirements-dev.txt")
Invoke-Checked -Executable $venvPython -Arguments @("-m", "pip", "check")

$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if (-not $iscc) {
    throw "Inno Setup 6 (iscc.exe) is required to produce the mandatory Windows installer."
}

$dist = Join-Path $root "dist"
if (Test-Path $dist) {
    Remove-Item $dist -Recurse -Force
}
New-Item -ItemType Directory -Path $dist | Out-Null

Invoke-Checked -Executable $venvPython -Arguments @("-m", "ruff", "check", ".")
Invoke-Checked -Executable $venvPython -Arguments @("-m", "ruff", "format", "--check", ".")
Invoke-Checked -Executable $venvPython -Arguments @("-m", "pytest", "-q")
Invoke-Checked -Executable $venvPython -Arguments @(
    "-m", "compileall", "-q", "gaze_tracker", "scripts", "tests", "run_app.py"
)
Invoke-Checked -Executable $venvPython -Arguments @("scripts\smoke_ui.py")
Invoke-Checked -Executable $venvPython -Arguments @("scripts\download_model.py")
Invoke-Checked -Executable $venvPython -Arguments @("scripts\create_icon.py")
Invoke-Checked -Executable $venvPython -Arguments @("-m", "gaze_tracker.app", "--healthcheck")
Invoke-Checked -Executable $venvPython -Arguments @(
    "-m", "PyInstaller", "--noconfirm", "--clean", "GazePilot.spec"
)

$portableExe = Join-Path $dist "GazePilot\GazePilot.exe"
Invoke-Checked -Executable $portableExe -Arguments @("--healthcheck")

$portable = Join-Path $dist "GazePilot-portable-0.1.0-win-x64.zip"
Compress-Archive -Path (Join-Path $dist "GazePilot\*") `
    -DestinationPath $portable -CompressionLevel Optimal

$portableSmokeDir = Join-Path $env:TEMP ("GazePilot-portable-smoke-" + [guid]::NewGuid())
Expand-Archive -Path $portable -DestinationPath $portableSmokeDir
$portableSmokeExe = Join-Path $portableSmokeDir "GazePilot.exe"
Invoke-Checked -Executable $portableSmokeExe -Arguments @("--healthcheck")
Remove-Item $portableSmokeDir -Recurse -Force

Invoke-Checked -Executable $iscc.Source -Arguments @("installer\GazePilot.iss")
$installer = Join-Path $dist "GazePilot-Setup-0.1.0-win-x64.exe"
$installSmokeDir = Join-Path $env:TEMP ("GazePilot-installer-smoke-" + [guid]::NewGuid())
Invoke-Checked -Executable $installer -Arguments @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOICONS", "/DIR=$installSmokeDir"
)
$installedExe = Join-Path $installSmokeDir "GazePilot.exe"
if (-not (Test-Path $installedExe)) {
    throw "The installer did not place GazePilot.exe in the requested directory."
}
Invoke-Checked -Executable $installedExe -Arguments @("--healthcheck")
$uninstaller = Join-Path $installSmokeDir "unins000.exe"
if (Test-Path $uninstaller) {
    Invoke-Checked -Executable $uninstaller -Arguments @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
    )
}
if (Test-Path $installSmokeDir) {
    Remove-Item $installSmokeDir -Recurse -Force
}

$releaseFiles = Get-ChildItem $dist -File | Where-Object { $_.Extension -in ".exe", ".zip" }
if (($releaseFiles | Measure-Object).Count -lt 2) {
    throw "Expected both the Windows installer and portable archive in dist."
}
$lines = foreach ($file in $releaseFiles) {
    $hash = Get-FileHash $file.FullName -Algorithm SHA256
    "$($hash.Hash.ToLower())  $($file.Name)"
}
$lines | Set-Content (Join-Path $dist "SHA256SUMS.txt") -Encoding ascii
Write-Host "Build, frozen-runtime checks, installer smoke test, and checksums completed in dist\"
