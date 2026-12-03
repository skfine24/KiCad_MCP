<#
.SYNOPSIS
Build and install Freerouting from the official Git repository.

.DESCRIPTION
Clones the requested release tag from https://github.com/freerouting/freerouting,
builds the executable JAR with the Gradle wrapper, and installs it under
%USERPROFILE%\.kicad-mcp\freerouting so the KiCad MCP server auto-detects it.

.PARAMETER Version
Freerouting release tag without the leading "v" (default 2.6.0).

.PARAMETER JavaHome
JDK 25+ home. Auto-detected from JAVA_HOME and Program Files when omitted.

.PARAMETER WorkDir
Clone/build directory (default %TEMP%\freerouting-build).

.PARAMETER InstallDir
Install directory (default %USERPROFILE%\.kicad-mcp\freerouting).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\install_freerouting_from_git.ps1
#>
[CmdletBinding()]
param(
    [string]$Version = "2.6.0",
    [string]$JavaHome = "",
    [string]$WorkDir = (Join-Path $env:TEMP "freerouting-build"),
    [string]$InstallDir = (Join-Path $env:USERPROFILE ".kicad-mcp\freerouting")
)

# Native tools (git, java, gradlew) write progress/version text to stderr.
# Windows PowerShell 5.1 would turn that into a terminating error under "Stop",
# so keep "Continue" and validate $LASTEXITCODE explicitly after each call.
$ErrorActionPreference = "Continue"
$repoUrl = "https://github.com/freerouting/freerouting.git"
$tag = "v$Version"

function Resolve-Jdk25 {
    param([string]$Requested)
    $candidates = @()
    if ($Requested) { $candidates += $Requested }
    if ($env:JAVA_HOME) { $candidates += $env:JAVA_HOME }
    foreach ($root in @("$env:ProgramFiles\Eclipse Adoptium", "$env:ProgramFiles\Java")) {
        if (Test-Path -LiteralPath $root) {
            $candidates += Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match '^jdk' } | ForEach-Object { $_.FullName }
        }
    }
    $managed = Join-Path $env:USERPROFILE ".kicad-mcp\jdk"
    if (Test-Path -LiteralPath $managed) {
        $candidates += Get-ChildItem -LiteralPath $managed -Directory -ErrorAction SilentlyContinue |
            ForEach-Object { $_.FullName }
    }
    $viable = @()
    foreach ($candidate in $candidates) {
        $java = Join-Path $candidate "bin\java.exe"
        if (-not (Test-Path -LiteralPath $java)) { continue }
        $text = & $java -version 2>&1 | Out-String
        if ($text -match 'version "([0-9]+(?:\.[0-9]+)*)') {
            $version = [version]$Matches[1]
            if ($version.Major -ge 25) {
                $viable += [pscustomobject]@{
                    Version = $version
                    Home = (Resolve-Path -LiteralPath $candidate).Path
                }
            }
        }
    }
    if ($viable.Count -eq 0) {
        throw "JDK 25+ not found. Install Eclipse Temurin 25 or pass -JavaHome."
    }
    return ($viable | Sort-Object -Property Version -Descending | Select-Object -First 1).Home
}

$jdk = Resolve-Jdk25 -Requested $JavaHome
Write-Host "Using JDK: $jdk"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "git is required. Install Git for Windows."
}
if (-not (Test-Path -LiteralPath $WorkDir)) {
    New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
}

$src = Join-Path $WorkDir "freerouting-$Version"
if (Test-Path -LiteralPath $src) {
    Write-Host "Fetching $tag in existing clone..."
    git -C $src fetch --depth 1 origin "refs/tags/${tag}:refs/tags/${tag}"
    git -C $src checkout -f $tag
} else {
    Write-Host "Cloning $repoUrl at $tag..."
    git clone --depth 1 --branch $tag $repoUrl $src
}
if ($LASTEXITCODE -ne 0) { throw "git clone/checkout failed." }

$env:JAVA_HOME = $jdk
$env:Path = (Join-Path $jdk "bin") + ";" + $env:Path
Push-Location $src
try {
    Write-Host "Building executable JAR (Gradle wrapper)..."
    & ".\gradlew.bat" --no-daemon --console=plain executableJar
    if ($LASTEXITCODE -ne 0) { throw "Gradle build failed." }
} finally {
    Pop-Location
}

$built = Join-Path $src "build\libs\freerouting-current-executable.jar"
if (-not (Test-Path -LiteralPath $built)) { throw "Built JAR not found: $built" }

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$dest = Join-Path $InstallDir "freerouting-$Version.jar"
Copy-Item -LiteralPath $built -Destination $dest -Force

# Read the manifest version from the JAR.
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($dest)
try {
    $entry = $zip.GetEntry("META-INF/MANIFEST.MF")
    if (-not $entry) { throw "JAR has no META-INF/MANIFEST.MF" }
    $reader = New-Object System.IO.StreamReader($entry.Open())
    $manifest = $reader.ReadToEnd()
    $reader.Dispose()
} finally {
    $zip.Dispose()
}
$manifestVersion = $null
foreach ($line in ($manifest -split "`r?`n")) {
    if ($line -match '^Implementation-Version:\s*(.+)$') {
        $manifestVersion = $Matches[1].Trim()
        break
    }
}
if (-not $manifestVersion) { $manifestVersion = $Version }

$commit = (git -C $src rev-parse HEAD).Trim()
$sha256 = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash.ToLowerInvariant()
$javaVersion = (& (Join-Path $jdk "bin\java.exe") -version 2>&1 | Select-Object -First 1).ToString()
$installedAt = (Get-Date).ToString("o")

$metadata = [ordered]@{
    schema = "kicad-mcp-freerouting-install/v1"
    version = $manifestVersion
    tag = $tag
    commit = $commit
    repository = $repoUrl
    jar = $dest
    sha256 = $sha256
    java_home = $jdk
    java_version = $javaVersion
    installed_at = $installedAt
    build_task = "executableJar"
}
$metaPath = Join-Path $InstallDir "install.json"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText(
    $metaPath,
    ($metadata | ConvertTo-Json -Depth 4),
    $utf8NoBom
)

Write-Host "Installed Freerouting $manifestVersion"
Write-Host "  JAR: $dest"
Write-Host "  SHA256: $sha256"
Write-Host "  Commit: $commit"
Write-Host "  Metadata: $metaPath"
exit 0
