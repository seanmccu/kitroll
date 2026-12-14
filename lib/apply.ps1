<#
.SYNOPSIS
Sets this PC up from your settings repo: apps, then settings, then files.

.DESCRIPTION
Each layer in turn (shared, windows, then machines/NAME, the most specific winning):
  apps       installs what windows/winget.txt and machines/NAME/winget.txt list (never upgrades
             or removes anything); winget asks you to accept each app's license
  settings   writes each registry value in windows/settings.conf and machines/NAME/settings.conf
  files      copies each file under shared/files, windows/files and machines/NAME/files into
             the home folder; a file it replaces is kept in ~/.kitroll-backup first

Safe to run again: it changes only what differs.

.PARAMETER Machine
This machine's folder in machines/ (asked the first time, then remembered).

.PARAMETER DryRun
Show what would change, change nothing.

.PARAMETER Only
Apply one part: apps, settings or files.
#>
param([string]$Machine, [switch]$DryRun, [ValidateSet('', 'apps', 'settings', 'files')][string]$Only = '')

. (Join-Path $PSScriptRoot 'common.ps1')

function Test-Wants([string]$Part) { return (-not $Only) -or ($Only -eq $Part) }

$Repo = Get-Repo
$Machine = Get-Machine $Machine
$machineDir = Join-Path $Repo "machines/$Machine"
if (-not (Test-Path $machineDir)) { Write-Host "No machines/$Machine yet: applying the shared layers only." }
$work = New-WorkFolder

try {
    if (Test-Wants 'apps') {
        Write-Host '== Apps'
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            throw 'winget is missing: install App Installer from the Microsoft Store, then run this again.'
        }
        $wanted = @(Read-WingetList (Join-Path $Repo 'windows/winget.txt')) + @(Read-WingetList (Join-Path $machineDir 'winget.txt'))
        $here = @(Get-WingetApps $work)
        $missing = @($wanted | Select-Object -Unique | Where-Object { $here -notcontains $_ })
        if (-not $missing.Count) { Write-Host 'Everything is installed.' }
        foreach ($app in $missing) {
            $source, $id = $app -split '/', 2
            Write-Host "Installing $id from $source"
            if (-not $DryRun) {
                & winget install --id $id --source $source --exact
                if ($LASTEXITCODE) { Write-Warning "winget could not install $app (exit code $LASTEXITCODE)" }
            }
        }
    }

    if (Test-Wants 'settings') {
        Write-Host '== Settings'
        # In order, so a machine's own line wins.
        $final = [ordered]@{}
        foreach ($file in @((Join-Path $Repo 'windows/settings.conf'), (Join-Path $machineDir 'settings.conf'))) {
            foreach ($s in @(Read-Settings $file)) { $final["$($s.Key)`t$($s.Name)"] = $s }
        }
        $changed = $false
        foreach ($s in $final.Values) {
            $now = Get-SettingNow $s.Key $s.Name
            if ($now -and $now.Type -eq $s.Type -and $now.Value -ceq $s.Value) { continue }
            $was = if ($now) { "$($now.Type) $($now.Value)" } else { 'unset' }
            Write-Host "[$($s.Key)] $($s.Name): $was -> $($s.Type) $($s.Value)"
            $changed = $true
            if (-not $DryRun) { Set-Setting $s.Key $s.Name $s.Type $s.Value }
        }
        if (-not $changed) { Write-Host 'Every setting already matches.' }
        elseif (-not $DryRun) { Write-Host 'Some settings take effect only after you sign out and back in.' }
    }

    if (Test-Wants 'files') {
        Write-Host '== Files'
        $backup = Join-Path $HOME ('.kitroll-backup/' + (Get-Date -Format 'yyyy-MM-dd-HHmmss'))
        $changed = $false
        foreach ($f in @(Get-TrackedFiles $machineDir)) {
            if (Test-Denied $f.Rel) { throw "$($f.Layer)/files/$($f.Rel) may hold a secret: remove it from your settings repo" }
            $src = Join-Path $f.Layer "files/$($f.Rel)"
            $dst = Join-Path $HOME $f.Rel
            if ((Test-Path -LiteralPath $dst -PathType Leaf) -and (Get-FileHash -LiteralPath $src).Hash -eq (Get-FileHash -LiteralPath $dst).Hash) { continue }
            $changed = $true
            Write-Host "~/$($f.Rel) (from $(Split-Path -Leaf $f.Layer))"
            if ($DryRun) { continue }
            if (Test-Path -LiteralPath $dst) {
                $saved = Join-Path $backup $f.Rel
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $saved) | Out-Null
                Copy-Item -LiteralPath $dst -Destination $saved
            }
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
            Copy-Item -LiteralPath $src -Destination $dst -Force
        }
        if (-not $changed) { Write-Host 'Every file already matches.' }
        elseif ((-not $DryRun) -and (Test-Path $backup)) { Write-Host "The files it replaced are in $backup" }
    }

    if ($DryRun) { Write-Host 'Dry run: nothing was changed.' }
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
