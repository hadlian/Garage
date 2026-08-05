# Ravin M3 — one-time repository setup (Windows PowerShell)
#
#   Right-click -> Run with PowerShell, or:
#   powershell -ExecutionPolicy Bypass -File setup.ps1

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "git is not installed." -ForegroundColor Red
    Write-Host "Install it from https://git-scm.com/download/win then run this again."
    Read-Host "Press Enter to close"; exit 1
}

if (Test-Path ".git") {
    Write-Host "This folder is already a git repository — nothing to do." -ForegroundColor Yellow
    Read-Host "Press Enter to close"; exit 0
}

git init -b main | Out-Null
git add -A
git -c user.useConfigOnly=false commit -m @"
Initial commit — harness, PDM32 config and schematic builder

M150 pinout transcribed from RMod harness REV 01 (18 Jan 2026).
PDM32 outputs, ratings and trigger logic decoded from M3 PDM32 .zconf2.
Two confirmed faults recorded in README: inverted MoTeC feed on PDM
Grey 24/25, and the headlights output stuck at constant zero.
M150 calibration not yet documented — ecu_resources.json is a template.
"@ | Out-Null

Write-Host ""
Write-Host "Repository initialised." -ForegroundColor Green
git --no-pager log --oneline --stat -1
Write-Host ""
Write-Host "Next:"
Write-Host "  cd schematic; python3 build.py     rebuild the schematic"
Write-Host "  git log --oneline                  history"
Write-Host "  see CONVENTIONS.md                 how to write commits"
Write-Host ""
Read-Host "Press Enter to close"
