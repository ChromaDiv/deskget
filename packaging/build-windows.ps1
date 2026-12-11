# Build DeskGet for Windows: a per-user installer and a portable zip in dist\.
#   powershell -ExecutionPolicy Bypass -File packaging\build-windows.ps1 -Version 2.0.0
param([string]$Version = "")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not $Version) { $Version = (Select-String -Path app\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value }

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m PyInstaller packaging\deskget.spec --noconfirm --clean
python -m PyInstaller packaging\host.spec --noconfirm
Copy-Item dist\deskget-host.exe dist\DeskGet\ -Force

# Smoke test: the frozen app starts and answers.
& dist\DeskGet\DeskGet.exe --version | Out-Host

Compress-Archive -Path dist\DeskGet\* -DestinationPath "dist\DeskGet-windows-x64-portable.zip" -Force
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup -y --no-progress | Out-Host }
& $iscc /DAppVersion=$Version packaging\deskget.iss | Out-Host
Get-ChildItem dist\*.exe, dist\*.zip | Format-Table Name, Length
