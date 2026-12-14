<#
.SYNOPSIS
Makes a folder a settings repo.

.DESCRIPTION
Makes DIR a settings repo: the folder layout, a .gitignore, and a git repository if DIR isn't in
one. A file that's already there is left alone, so it's safe to run again.

.PARAMETER Dir
The folder to make a settings repo.
#>
param([Parameter(Mandatory = $true, Position = 0)][string]$Dir)

. (Join-Path $PSScriptRoot 'common.ps1')

New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$Dir = (Resolve-Path $Dir).Path
$template = Join-Path $Kitroll 'template'
$prefix = (Resolve-Path $template).Path.TrimEnd('\') + '\'
foreach ($file in Get-ChildItem -Path $template -Recurse -File -Force | Where-Object { $_.Name -ne '.DS_Store' } | Sort-Object FullName) {
    $rel = $file.FullName.Substring($prefix.Length)
    if (@('gitignore', 'gitattributes') -contains $rel) { $rel = '.' + $rel }
    $dest = Join-Path $Dir $rel
    if (Test-Path -LiteralPath $dest) { continue }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
    Copy-Item -LiteralPath $file.FullName -Destination $dest
    Write-Host "  $rel"
}

$ErrorActionPreference = 'Continue'
& git -C $Dir rev-parse --git-dir 2>$null | Out-Null
$inRepo = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = 'Stop'
if (-not $inRepo) {
    Invoke-Native git -C $Dir init --quiet --initial-branch=main
    Write-Host '  (a new git repository)'
}

Write-Host @"

$Dir is a settings repo. Next:
  1. Push it to a private repository: after a first commit, gh repo create --private --source . --push
     Never a public one: it lists everything on your machines.
  2. kitroll capture   records this PC and opens a pull request.
"@
