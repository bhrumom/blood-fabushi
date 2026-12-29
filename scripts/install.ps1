# Blood-Fabushi One-Line Installer (Windows x86_64)
# Usage:
#   irm https://raw.githubusercontent.com/bhrumom/blood-fabushi/main/scripts/install.ps1 | iex
$ErrorActionPreference = "Stop"

$Repo = "bhrumom/blood-fabushi"
$Version = if ($env:FABUSHI_VERSION) { $env:FABUSHI_VERSION } else { "v4.0.0-beta.2" }
$VerNoV = $Version.TrimStart("v")
$SetupName = "Fabushi-$VerNoV-windows-x86_64-setup.exe"
$Url = "https://github.com/$Repo/releases/download/$Version/$SetupName"
$TmpFile = Join-Path $env:TEMP $SetupName

Write-Host "Downloading $SetupName from $Url..."
Invoke-WebRequest -Uri $Url -OutFile $TmpFile
Write-Host "Launching Blood-Fabushi $Version installer..."
Start-Process -FilePath $TmpFile -Wait
Remove-Item -Force $TmpFile -ErrorAction SilentlyContinue
Write-Host "Blood-Fabushi $Version installation complete."
