<#
.SYNOPSIS
Records this PC's apps, settings and tracked files in your settings repo, then opens a pull request.

.DESCRIPTION
  apps       everything winget can see, in machines/NAME/winget.txt (less what windows/winget.txt
             already lists)
  settings   the current value of each setting in windows/settings.conf and
             machines/NAME/settings.conf
  files      the current copy of each file under shared/files, windows/files and
             machines/NAME/files

Then commits on a new branch (or the current one, if it isn't main), checks the commit for
secrets with gitleaks, pushes, and opens a pull request.

.PARAMETER Machine
This machine's folder in machines/ (asked the first time, then remembered).

.PARAMETER Only
Record one part: apps, settings or files.

.PARAMETER NoPr
Write the files only: no branch, commit or pull request.
#>
param([string]$Machine, [ValidateSet('', 'apps', 'settings', 'files')][string]$Only = '', [switch]$NoPr)

. (Join-Path $PSScriptRoot 'common.ps1')

function Test-Wants([string]$Part) { return (-not $Only) -or ($Only -eq $Part) }

$tools = New-Object System.Collections.Generic.List[string]
if (Test-Wants 'apps') { $tools.Add('winget') }
if (-not $NoPr) { $tools.AddRange([string[]]@('git', 'gh', 'gitleaks')) }
foreach ($tool in $tools) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool is missing: run kitroll apply -Only apps" }
}

$Repo = Get-Repo
$Machine = Get-Machine $Machine
$machineDir = Join-Path $Repo "machines/$Machine"
$today = Get-Date -Format 'yyyy-MM-dd'
$work = New-WorkFolder
$notes = New-Object System.Collections.Generic.List[string]
Set-Location $Repo

try {
    $newBranch = $null
    if (-not $NoPr) {
        $branch = (& git branch --show-current)
        if ($branch -eq 'main') {
            Invoke-Native git pull --ff-only --quiet origin main
            $branch = "capture/$Machine-" + (Get-Date -Format 'yyyy-MM-dd-HHmm')
            Invoke-Native git switch --quiet --create $branch
            $newBranch = $branch
        }
    }

    New-Item -ItemType Directory -Force -Path $machineDir | Out-Null
    $conf = Join-Path $machineDir 'machine.conf'
    if (-not (Test-Path $conf)) { Write-Lines $conf @('os = windows') }

    # --- apps ----------------------------------------------------------------------------------

    if (Test-Wants 'apps') {
        Write-Host 'Recording apps'
        $shared = @(Read-WingetList (Join-Path $Repo 'windows/winget.txt'))
        $here = @(Get-WingetApps $work | Sort-Object -Unique)
        $lines = @(
            "# Apps on $Machine beyond windows/winget.txt. kitroll capture rewrites this file from what"
            '# is installed: move a line to windows/winget.txt when every PC should have it.'
            ''
        ) + @($here | Where-Object { $shared -notcontains $_ })
        Write-Lines (Join-Path $machineDir 'winget.txt') $lines
        foreach ($app in $shared) {
            if ($here -notcontains $app) { $notes.Add("In windows/winget.txt but not installed here: ``$app``") }
        }
    }

    # --- settings ------------------------------------------------------------------------------

    if (Test-Wants 'settings') {
        Write-Host 'Recording settings'
        $claimed = @{}
        # Most specific first, so a machine's own line wins over the one in windows/.
        foreach ($file in @((Join-Path $machineDir 'settings.conf'), (Join-Path $Repo 'windows/settings.conf'))) {
            if (-not (Test-Path $file)) { continue }
            $key = $null
            $out = foreach ($line in Get-Content $file) {
                $s = ConvertFrom-SettingLine $line $file
                if (-not $s) { $line; continue }
                if ($s.Section) { $key = $s.Section; $line; continue }
                if (-not $key) { throw "${file}: a setting before any [key]: $line" }
                $id = "$key`t$($s.Name)"
                if ($claimed.ContainsKey($id)) { $line; continue }
                $claimed[$id] = $true
                $now = Get-SettingNow $key $s.Name
                if (-not $now) {
                    $notes.Add("Not set here, left as it was: [$key] $($s.Name)"); $line
                } elseif ($now.Type -eq 'unsupported') {
                    $notes.Add("Not a dword, qword or string here, left as it was: [$key] $($s.Name)"); $line
                } else {
                    $value = if ($now.Value -ne '') { ' ' + $now.Value } else { '' }
                    "$($s.Indent)$($s.Name) = $($now.Type)$value"
                }
            }
            if ((@(Get-Content $file) -join "`n") -cne (@($out) -join "`n")) { Write-Lines $file @($out) }
        }
    }

    # --- files ---------------------------------------------------------------------------------

    if (Test-Wants 'files') {
        Write-Host 'Recording files'
        foreach ($f in @(Get-TrackedFiles $machineDir)) {
            $src = Join-Path $HOME $f.Rel
            $dst = Join-Path $f.Layer "files/$($f.Rel)"
            if (Test-Denied $f.Rel) {
                $notes.Add("Not copied, it may hold a secret: ``~/$($f.Rel)``")
            } elseif (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
                $notes.Add("Tracked but not on this machine: ``~/$($f.Rel)``")
            } elseif ((Get-FileHash -LiteralPath $src).Hash -ne (Get-FileHash -LiteralPath $dst).Hash) {
                Copy-Item -LiteralPath $src -Destination $dst -Force
            }
        }
    }

    # --- pull request --------------------------------------------------------------------------

    if ($NoPr) {
        Write-Host 'Done: files written, nothing committed.'
        $notes | ForEach-Object { Write-Host "- $_" }
        return
    }

    Invoke-Native git add --all
    & git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) {
        Write-Host 'Nothing changed since the last capture.'
        if ($newBranch) { Invoke-Native git switch --quiet main; Invoke-Native git branch --quiet --delete $newBranch }
        return
    }
    & gitleaks git --pre-commit --staged --redact --no-banner
    if ($LASTEXITCODE) { throw 'gitleaks found what looks like a secret, so nothing was committed. Remove it, then run this again.' }

    $stat = (& git diff --cached --stat=100) -replace '^\s+', '' -join "`n"
    Invoke-Native git commit --quiet -m "Capture $Machine, $today" -m $stat
    Invoke-Native git push --quiet --set-upstream origin HEAD
    # Describe the whole pull request, which may hold earlier captures too.
    $stat = (& git diff --stat=100 origin/main...HEAD) -replace '^\s+', '' -join "`n"

    $body = @("Captured from **$Machine** by ``kitroll capture`` on $today.", '', '```', $stat, '```')
    if ($notes.Count) { $body += @('', '### Worth a look', '') + @($notes | ForEach-Object { "- $_" }) }
    $body += @('', "A change under ``shared/`` or ``windows/`` reaches every PC once merged. To keep it to this",
        "machine instead, move it into ``machines/$Machine/`` on this branch.")
    $bodyFile = Join-Path $work 'body.md'
    Write-Lines $bodyFile $body

    $url = Get-OpenPr
    if ($url) {
        Invoke-Native gh pr edit --body-file $bodyFile | Out-Null
        Write-Host "Updated $url"
    } else {
        Invoke-Native gh pr create --base main --title "Capture $Machine, $today" --body-file $bodyFile
    }
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
