$ErrorActionPreference = "Stop"

$repo = "ncosentino/google-keyword-planner-mcp"
$assetName = "kwp-mcp-go-windows-amd64.exe"
$targetDir = Join-Path $PSScriptRoot "..\bin"
$targetFile = Join-Path $targetDir $assetName

New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
Write-Host "Checking latest Keyword Planner MCP release..."

$release = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases/latest" -Headers @{
    "User-Agent" = "Keyword-Expander-Setup"
}
$asset = $release.assets | Where-Object { $_.name -eq $assetName } | Select-Object -First 1

if (-not $asset) {
    throw "Windows x64 binary '$assetName' was not found in the latest release."
}

Write-Host "Downloading $($release.tag_name)..."
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $targetFile
Write-Host "Installed to $targetFile"
