# Shared by the Windows commands. Written for Windows PowerShell 5.1, which every Windows PC has.

$ErrorActionPreference = 'Stop'
$Kitroll = Split-Path -Parent $PSScriptRoot

# Returns the settings repo: $env:KITROLL_REPO, or the folder holding kitroll.conf at or above
# the current one.
function Get-Repo {
    if ($env:KITROLL_REPO) {
        if (-not (Test-Path (Join-Path $env:KITROLL_REPO 'kitroll.conf'))) {
            throw "$env:KITROLL_REPO has no kitroll.conf: is it a settings repo? (kitroll init makes one)"
        }
        return (Resolve-Path $env:KITROLL_REPO).Path
    }
    $dir = (Get-Location).Path
    while ($dir) {
        if (Test-Path (Join-Path $dir 'kitroll.conf')) { return $dir }
        $dir = Split-Path -Parent $dir
    }
    throw 'run this inside your settings repo, or pass -Repo DIR (kitroll init makes one)'
}

# Paths under the home folder that hold secrets. Nothing matching these is ever copied into the repo.
$DenyPatterns = @(
    '.ssh/*', '.gnupg/*', '.aws/*', '.azure/*', '.kube/*', '.docker/config.json',
    '.netrc', '.npmrc', '.pypirc', '.git-credentials', '.config/gh/hosts.yml',
    'AppData/Roaming/GitHub CLI/hosts.yml', '.config/1Password/*', '.claude.json*', '.parsec/user.bin', 'AppData/Roaming/Parsec/user.bin',
    '*.pem', '*.key', '*.p12', '*.pfx', '*id_rsa*', '*id_ed25519*', '*id_ecdsa*',
    '*.env', '*.env.*', '*secret*', '*token*', '*credential*', '*password*'
)

function Test-Denied([string]$Rel) {
    $r = $Rel -replace '\\', '/'
    foreach ($p in $DenyPatterns) { if ($r -like $p) { return $true } }
    return $false
}

# Runs a program and stops if it fails.
function Invoke-Native {
    $exe, $rest = $args
    & $exe @rest
    if ($LASTEXITCODE) { throw "$exe failed with exit code $LASTEXITCODE" }
}

# Returns this machine's folder name in machines/. Remembers it in .machine and asks the first time.
function Get-Machine([string]$Name) {
    $file = Join-Path $Repo '.machine'
    if (-not $Name -and (Test-Path $file)) { $Name = (Get-Content $file -TotalCount 1).Trim() }
    if (-not $Name) {
        $suggest = ($env:COMPUTERNAME.ToLower() -replace '[^a-z0-9]+', '-').Trim('-')
        $Name = Read-Host "Folder name for this machine in machines/ [$suggest]"
        if (-not $Name) { $Name = $suggest }
    }
    if ($Name -cnotmatch '^[a-z0-9][a-z0-9-]*$') { throw "a machine name is lowercase letters, digits and dashes: $Name" }
    Set-Content -Path $file -Value $Name -Encoding Ascii
    $conf = Join-Path $Repo "machines/$Name/machine.conf"
    if ((Test-Path $conf) -and -not (Select-String -Path $conf -Pattern '^os = windows$' -Quiet)) {
        throw "machines/$Name is not a Windows PC (see its machine.conf)"
    }
    return $Name
}

# Layers from least to most specific. A later layer wins.
function Get-Layers([string]$MachineDir) { @((Join-Path $Repo 'shared'), (Join-Path $Repo 'windows'), $MachineDir) }

# Parses one line of a settings.conf. Returns $null for a comment or blank line, a [key] header as
# @{ Section }, and a setting as @{ Indent; Name; Type; Value }.
function ConvertFrom-SettingLine([string]$Line, [string]$File) {
    if ($Line -match '^\s*(#|$)') { return $null }
    if ($Line -match '^\[(.+)\]$') { return @{ Section = $Matches[1] } }
    if ($Line -notmatch '^(\s*)(.+?) = (\S+)(?: (.*))?$') { throw "${File}: expected 'name = type value': $Line" }
    return @{ Indent = $Matches[1]; Name = $Matches[2]; Type = $Matches[3]; Value = [string]$Matches[4] }
}

# Returns each setting in a settings.conf as @{ Key; Name; Type; Value }.
function Read-Settings([string]$File) {
    if (-not (Test-Path $File)) { return }
    $key = $null
    foreach ($line in Get-Content $File) {
        $s = ConvertFrom-SettingLine $line $File
        if (-not $s) { continue }
        if ($s.Section) { $key = $s.Section; continue }
        if (-not $key) { throw "${File}: a setting before any [key]: $line" }
        @{ Key = $key; Name = $s.Name; Type = $s.Type; Value = $s.Value }
    }
}

function Get-RegistryPath([string]$Key) {
    if ($Key -notmatch '^HKCU\\') { throw "kitroll sets only your own settings, under HKCU\: $Key" }
    return 'HKEY_CURRENT_USER\' + $Key.Substring(5)
}

# Returns @{ Type; Value } as this PC has the setting, or $null if it isn't set. Type is
# unsupported for binary and multi-string values.
function Get-SettingNow([string]$Key, [string]$Name) {
    $item = Get-Item -LiteralPath ('Registry::' + (Get-RegistryPath $Key)) -ErrorAction SilentlyContinue
    if (-not $item -or ($item.GetValueNames() -notcontains $Name)) { return $null }
    $value = $item.GetValue($Name, $null, 'DoNotExpandEnvironmentNames')
    switch ($item.GetValueKind($Name)) {
        'DWord' { return @{ Type = 'dword'; Value = [string][BitConverter]::ToUInt32([BitConverter]::GetBytes([int32]$value), 0) } }
        'QWord' { return @{ Type = 'qword'; Value = [string][BitConverter]::ToUInt64([BitConverter]::GetBytes([int64]$value), 0) } }
        'String' { return @{ Type = 'string'; Value = [string]$value } }
        'ExpandString' { return @{ Type = 'expandstring'; Value = [string]$value } }
        default { return @{ Type = 'unsupported'; Value = '' } }
    }
}

function Set-Setting([string]$Key, [string]$Name, [string]$Type, [string]$Value) {
    $path = Get-RegistryPath $Key
    switch ($Type) {
        'dword' { $v = [BitConverter]::ToInt32([BitConverter]::GetBytes([uint32]$Value), 0); $kind = 'DWord' }
        'qword' { $v = [BitConverter]::ToInt64([BitConverter]::GetBytes([uint64]$Value), 0); $kind = 'QWord' }
        'string' { $v = $Value; $kind = 'String' }
        'expandstring' { $v = $Value; $kind = 'ExpandString' }
        default { throw "[$Key] ${Name}: type $Type is not one of dword, qword, string, expandstring" }
    }
    [Microsoft.Win32.Registry]::SetValue($path, $Name, $v, [Microsoft.Win32.RegistryValueKind]$kind)
}

# Returns @{ Layer; Rel } for each tracked file, only from the most specific layer that has it.
function Get-TrackedFiles([string]$MachineDir) {
    $seen = @{}
    $layers = Get-Layers $MachineDir
    [array]::Reverse($layers)
    foreach ($layer in $layers) {
        $root = Join-Path $layer 'files'
        if (-not (Test-Path $root)) { continue }
        $prefix = (Resolve-Path $root).Path.TrimEnd('\') + '\'
        Get-ChildItem -Path $root -Recurse -File -Force | Where-Object { $_.Name -ne '.gitkeep' } | Sort-Object FullName | ForEach-Object {
            $rel = $_.FullName.Substring($prefix.Length) -replace '\\', '/'
            if (-not $seen.ContainsKey($rel)) { $seen[$rel] = $true; @{ Layer = $layer; Rel = $rel } }
        }
    }
}

# Returns the apps winget can see on this PC, as source/id.
function Get-WingetApps([string]$Work) {
    $json = Join-Path $Work 'winget.json'
    & winget export --output $json --accept-source-agreements | Out-Null
    if (-not (Test-Path $json)) { throw 'winget export wrote nothing' }
    $data = Get-Content $json -Raw | ConvertFrom-Json
    foreach ($source in $data.Sources) {
        foreach ($p in $source.Packages) { "$($source.SourceDetails.Name)/$($p.PackageIdentifier)" }
    }
}

# Returns the source/id lines of a winget.txt.
function Read-WingetList([string]$File) {
    if (-not (Test-Path $File)) { return }
    Get-Content $File | ForEach-Object { ($_ -replace '#.*$', '').Trim() } | Where-Object { $_ }
}

# Writes lines as UTF-8 without a byte order mark, which Set-Content can't do in PowerShell 5.1.
function Write-Lines([string]$Path, [string[]]$Lines) {
    [IO.File]::WriteAllLines($Path, $Lines, (New-Object Text.UTF8Encoding $false))
}

# Returns the URL of the current branch's open pull request, or $null.
function Get-OpenPr {
    $ErrorActionPreference = 'Continue'
    $json = (& gh pr view --json url,state 2>$null) -join "`n"
    if ($LASTEXITCODE -or -not $json) { return $null }
    $pr = $json | ConvertFrom-Json
    if ($pr.state -eq 'OPEN') { return $pr.url }
    return $null
}

function New-WorkFolder {
    $dir = Join-Path ([IO.Path]::GetTempPath()) ('kitroll-' + [guid]::NewGuid())
    New-Item -ItemType Directory -Path $dir | Out-Null
    return $dir
}
