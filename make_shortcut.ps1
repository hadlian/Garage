# garage — put a shortcut to the window on the Desktop.
#
#   powershell -ExecutionPolicy Bypass -File "make_shortcut.ps1"
#
# Run it again after moving the repo; it overwrites the existing shortcut.
# -Remove deletes it.
#
# The same script the M3's tools have, aimed at the garage-wide window. The
# icon is the repo's own, borrowed from cars/m3/tools — it is the only one
# here, and a missing icon is not worth failing over, so it is optional.

param([switch]$Remove)

$ErrorActionPreference = 'Stop'

$repo   = $PSScriptRoot
$target = Join-Path $repo 'Garage.cmd'
$icon   = Join-Path $repo 'cars\m3\tools\ravin.ico'
$link   = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Garage GUI.lnk'

if ($Remove) {
    if (Test-Path $link) { Remove-Item $link -Force; "removed $link" }
    else { "nothing to remove" }
    return
}

if (-not (Test-Path $target)) { throw "missing: $target" }

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath       = $target
$s.WorkingDirectory = $repo
if (Test-Path $icon) { $s.IconLocation = "$icon,0" }
$s.Description      = 'garage - build, add configs and logs, compare, diff, publish'
$s.WindowStyle      = 7    # minimised, so the batch console does not flash
$s.Save()

"created $link"
"  -> $target"
