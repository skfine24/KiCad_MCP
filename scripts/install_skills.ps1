#Requires -Version 5.1
<#
.SYNOPSIS
    Install or update the KiCad_MCP PCB engineering skills for OpenCode.

.DESCRIPTION
    Copies the six skills from this repository's skills/ directory into the
    OpenCode skills directory.

    Install mode adds missing skills and skips existing ones.
    Update mode replaces existing skills only after explicit approval
    (-Force, or an interactive prompt).

    Unrelated skills, including the existing kicad skill, are never touched.
    Every SKILL.md is verified after installation.

.PARAMETER Mode
    Install (default) or Update.

.PARAMETER TargetDir
    OpenCode skills directory. Defaults to
    %USERPROFILE%\.config\opencode\skills.

.PARAMETER Force
    Replace existing skills in Update mode without prompting.

.PARAMETER DryRun
    Print planned actions without changing files.

.EXAMPLE
    .\scripts\install_skills.ps1

.EXAMPLE
    .\scripts\install_skills.ps1 -Mode Update -Force

.EXAMPLE
    .\scripts\install_skills.ps1 -DryRun
#>
[CmdletBinding()]
param(
    [ValidateSet('Install', 'Update')]
    [string]$Mode = 'Install',

    [string]$TargetDir = (Join-Path $env:USERPROFILE '.config\opencode\skills'),

    [switch]$Force,

    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

$SkillNames = @(
    'general-pcb-design',
    'drone-pcb-design',
    'pcb-schematic-review',
    'pcb-placement-review',
    'pcb-routing-review',
    'pcb-manufacturing-review'
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
$SourceDir = Join-Path $RepoRoot 'skills'

function Get-FrontmatterValue {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][string]$Key
    )

    $lines = Get-Content -LiteralPath $Path -Encoding UTF8
    if ($lines.Count -lt 3 -or $lines[0].Trim() -ne '---') {
        throw "SKILL.md has no YAML frontmatter: $Path"
    }

    $end = -1
    for ($i = 1; $i -lt $lines.Count; $i++) {
        if ($lines[$i].Trim() -eq '---') {
            $end = $i
            break
        }
    }
    if ($end -lt 0) {
        throw "SKILL.md frontmatter is not closed: $Path"
    }

    for ($i = 1; $i -lt $end; $i++) {
        if ($lines[$i] -match "^$([regex]::Escape($Key)):\s*(.+)$") {
            return $Matches[1].Trim()
        }
    }
    return $null
}

# Validate the source tree before touching the target.
foreach ($name in $SkillNames) {
    $skillFile = Join-Path (Join-Path $SourceDir $name) 'SKILL.md'
    if (-not (Test-Path -LiteralPath $skillFile)) {
        throw "Missing source skill: $skillFile"
    }

    $frontmatterName = Get-FrontmatterValue -Path $skillFile -Key 'name'
    if ($frontmatterName -ne $name) {
        throw "Frontmatter name '$frontmatterName' does not match directory '$name' in $skillFile"
    }

    $description = Get-FrontmatterValue -Path $skillFile -Key 'description'
    if ([string]::IsNullOrWhiteSpace($description)) {
        throw "Missing description in $skillFile"
    }
}

if (-not (Test-Path -LiteralPath $TargetDir)) {
    if ($DryRun) {
        Write-Host "[dry-run] create $TargetDir"
    }
    else {
        New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    }
}

$installed = [System.Collections.Generic.List[string]]::new()
$updated = [System.Collections.Generic.List[string]]::new()
$skipped = [System.Collections.Generic.List[string]]::new()

foreach ($name in $SkillNames) {
    $source = Join-Path $SourceDir $name
    $target = Join-Path $TargetDir $name
    $exists = Test-Path -LiteralPath $target

    if (-not $exists) {
        if ($DryRun) {
            Write-Host "[dry-run] install $name"
        }
        else {
            Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
            Write-Host "Installed $name"
        }
        $installed.Add($name)
        continue
    }

    if ($Mode -eq 'Install') {
        Write-Warning "Skill '$name' already exists at $target; skipped. Use -Mode Update to replace it."
        $skipped.Add($name)
        continue
    }

    # Update mode: explicit approval required.
    if (-not $Force) {
        $interactive = [Environment]::UserInteractive -and -not [Console]::IsInputRedirected
        if (-not $interactive) {
            Write-Warning "Skill '$name' exists and -Force was not supplied; skipped. Re-run with -Force to update."
            $skipped.Add($name)
            continue
        }

        $answer = Read-Host "Replace existing skill '$name' at $target? [y/N]"
        if ($answer -notmatch '^(y|yes)$') {
            Write-Warning "Kept existing skill '$name'."
            $skipped.Add($name)
            continue
        }
    }

    if ($DryRun) {
        Write-Host "[dry-run] update $name"
    }
    else {
        Remove-Item -LiteralPath $target -Recurse -Force
        Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
        Write-Host "Updated $name"
    }
    $updated.Add($name)
}

if ($DryRun) {
    Write-Host ""
    Write-Host "Dry-run: target verification skipped."
}
else {
    $failures = @()
    foreach ($name in $SkillNames) {
        $skillFile = Join-Path (Join-Path $TargetDir $name) 'SKILL.md'
        if (-not (Test-Path -LiteralPath $skillFile)) {
            $failures += "missing $skillFile"
            continue
        }

        $frontmatterName = Get-FrontmatterValue -Path $skillFile -Key 'name'
        if ($frontmatterName -ne $name) {
            $failures += "name mismatch in $skillFile ('$frontmatterName')"
        }
    }

    if ($failures.Count -gt 0) {
        foreach ($failure in $failures) {
            Write-Error $failure
        }
        throw "Skill installation verification failed."
    }

    Write-Host "Verified $($SkillNames.Count)/$($SkillNames.Count) SKILL.md files in $TargetDir"
}

$otherSkills = @()
if (Test-Path -LiteralPath $TargetDir) {
    $otherSkills = Get-ChildItem -LiteralPath $TargetDir -Directory |
        Where-Object { $SkillNames -notcontains $_.Name } |
        Select-Object -ExpandProperty Name
}

Write-Host ""
Write-Host "Summary ($Mode$(if ($DryRun) { ', dry-run' }))"
Write-Host "  installed: $($installed.Count)$(if ($installed.Count) { ' (' + ($installed -join ', ') + ')' })"
Write-Host "  updated:   $($updated.Count)$(if ($updated.Count) { ' (' + ($updated -join ', ') + ')' })"
Write-Host "  skipped:   $($skipped.Count)$(if ($skipped.Count) { ' (' + ($skipped -join ', ') + ')' })"
Write-Host "  untouched unrelated skills: $($otherSkills.Count)$(if ($otherSkills.Count) { ' (' + ($otherSkills -join ', ') + ')' })"
