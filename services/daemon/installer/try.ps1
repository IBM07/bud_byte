# Tries the real installer on a throwaway Windows (CI). It uninstalls at the end, which deletes
# BudByte's key and settings, so it refuses to run where BudByte is already installed.
param([Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = 'Stop'
$app = "$env:LOCALAPPDATA\Programs\BudByte"
$data = "$env:LOCALAPPDATA\BudByte"
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'

function Assert($ok, $what) { if (-not $ok) { throw "FAILED: $what" }; Write-Host "ok: $what" }
function Invoke-Setup($file, $what) {
    $p = Start-Process $file '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru -Wait
    Assert ($p.ExitCode -eq 0) $what
}
function Test-Login { [bool](Get-ItemProperty $run -Name BudByte -ErrorAction SilentlyContinue) }
function Wait-Until($test, $what) {
    foreach ($i in 1..60) { if (& $test) { break }; Start-Sleep -Milliseconds 500 }
    Assert (& $test) $what
}

if ((Test-Path $app) -or (Test-Path $data)) { throw 'BudByte is installed here: not touching it.' }
$Setup = (Resolve-Path $Setup).Path

Invoke-Setup $Setup 'installs without administrator rights'
Assert (Test-Login) 'starts at sign-in'
$first = Start-Process "$app\BudByte.exe" '--quiet' -PassThru
Wait-Until { Test-Path "$data\budbyte.log" } 'starts'
Start-Sleep 5
Assert (-not $first.HasExited) 'keeps running'
$log = Get-Content "$data\budbyte.log" -Raw
Assert ("$log" -notmatch 'ERROR') 'reports no errors'

Remove-ItemProperty $run -Name BudByte  # the owner turned it off
Invoke-Setup $Setup 'updates while it runs'
Assert $first.HasExited 'the update closed the old one'
Assert (-not (Test-Login)) 'the update keeps "start at sign-in" off'

Start-Process "$app\BudByte.exe" '--quiet'
Wait-Until { Get-Process BudByte -ErrorAction SilentlyContinue } 'starts after the update'
Start-Sleep 3
Invoke-Setup "$app\unins000.exe" 'uninstalls while it runs'
Wait-Until { -not (Test-Path $app) } 'removes the program'
Assert (-not (Test-Path $data)) 'removes the settings'
Assert (-not (Get-Process BudByte -ErrorAction SilentlyContinue)) 'nothing keeps running'
