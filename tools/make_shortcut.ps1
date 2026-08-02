# Ravin M3 — put a shortcut to the app on the Desktop.
#
#   powershell -ExecutionPolicy Bypass -File "tools\make_shortcut.ps1"
#
# Run it again after moving the repo; it overwrites the existing shortcut.
# -Remove deletes it.

param([switch]$Remove)

$ErrorActionPreference = 'Stop'

$repo    = Split-Path -Parent $PSScriptRoot
$target  = Join-Path $repo 'tools\Ravin M3.cmd'
$icon    = Join-Path $repo 'tools\ravin.ico'
$link    = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ravin M3.lnk'

if ($Remove) {
    if (Test-Path $link) { Remove-Item $link -Force; "removed $link" }
    else { "nothing to remove" }
    return
}

foreach ($p in @($target, $icon)) {
    if (-not (Test-Path $p)) { throw "missing: $p" }
}

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath       = $target
$s.WorkingDirectory = $repo
$s.IconLocation     = "$icon,0"
$s.Description      = 'Ravin M3 - configuration tools: audit, schematic, compare'
$s.WindowStyle      = 7    # minimised, so the batch console does not flash
$s.Save()

"created $link"
"  -> $target"
