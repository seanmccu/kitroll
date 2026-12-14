# kitroll: keeps how your machines are set up in a git repo, and sets machines up from it.
# Windows PowerShell 5.1 or later. Takes the same options as each command's script in lib/.

$ErrorActionPreference = 'Stop'
$lib = Join-Path (Split-Path -Parent $PSScriptRoot) 'lib'

function Show-Usage {
    Write-Host @'
Usage: kitroll [-Repo DIR] COMMAND [options]

  init DIR   make DIR a settings repo
  capture    record this PC's apps, settings and files, and open a pull request
  apply      set this PC up from the settings repo

Get-Help (Join-Path <kitroll>\lib COMMAND.ps1) -Detailed shows a command's options. The settings
repo is -Repo DIR, then $env:KITROLL_REPO, then the repo you're in.
'@
}

if (-not $args.Count -or @('-h', '--help', 'help', '-Help') -contains $args[0]) { Show-Usage; exit 0 }
$command = [string]$args[0]
if (@('init', 'capture', 'apply') -notcontains $command) { Show-Usage; exit 2 }

# Turn "-Name value" and "-Switch" into a hashtable to pass on, since a script can't hand its own
# arguments to another script by name.
$named = @{}
$positional = @()
for ($i = 1; $i -lt $args.Count; $i++) {
    $arg = [string]$args[$i]
    if ($arg -match '^-([A-Za-z]+)$') {
        $next = if ($i + 1 -lt $args.Count) { [string]$args[$i + 1] } else { $null }
        if ($null -ne $next -and $next -notmatch '^-[A-Za-z]+$') { $named[$Matches[1]] = $next; $i++ }
        else { $named[$Matches[1]] = $true }
    } else {
        $positional += $arg
    }
}
if ($named.ContainsKey('Repo')) { $env:KITROLL_REPO = $named['Repo']; $named.Remove('Repo') }

& (Join-Path $lib "$command.ps1") @positional @named
