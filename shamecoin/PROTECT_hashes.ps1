# Used by LOCK_SHAMECOIN.bat / CHECK_SHAMECOIN.bat. Mode "make" writes the list of file fingerprints,
# mode "check" compares the files now against that list.
param([string]$Mode, [string]$Root)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath $Root).Path
$web  = Join-Path (Split-Path $Root -Parent) 'SHAMECOIN_WEBSITE'
$list = Join-Path $Root 'LOCKED_FILES_SHA256.txt'

function Get-Protected {
    $items = @()
    $items += Get-ChildItem -LiteralPath $Root -File | Where-Object { $_.Name -eq 'shame.py' -or $_.Name -eq 'RELEASE_SIGNATURE.json' -or $_.Name -eq 'CHECKSUMS.txt' }
    $items += Get-ChildItem -LiteralPath (Join-Path $Root 'shamecoin') -File | Where-Object { $_.Extension -in '.py', '.cl', '.html' }
    if (Test-Path -LiteralPath $web) {
        $items += Get-ChildItem -LiteralPath $web -File | Where-Object { $_.Extension -eq '.py' }
        $site = Join-Path $web 'site'
        if (Test-Path -LiteralPath $site) { $items += Get-ChildItem -LiteralPath $site -File | Where-Object { $_.Extension -eq '.html' } }
    }
    $items | Sort-Object FullName
}

if ($Mode -eq 'make') {
    $lines = foreach ($f in Get-Protected) { '{0}  {1}' -f (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash, $f.FullName }
    Set-Content -LiteralPath $list -Value $lines -Encoding UTF8
    Write-Host ("Fingerprinted {0} files -> {1}" -f @($lines).Count, $list)
    exit 0
}
if ($Mode -eq 'check') {
    if (-not (Test-Path -LiteralPath $list)) { Write-Host 'No fingerprint list yet (nothing has been locked).'; exit 2 }
    $bad = 0; $known = @{}
    foreach ($ln in Get-Content -LiteralPath $list) {
        if ($ln.Length -lt 70) { continue }
        $hash = $ln.Substring(0, 64); $path = $ln.Substring(66); $known[$path] = 1
        if (-not (Test-Path -LiteralPath $path)) { Write-Host "MISSING  $path"; $bad++; continue }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $hash) { Write-Host "CHANGED  $path"; $bad++ }
    }
    foreach ($f in Get-Protected) { if (-not $known.ContainsKey($f.FullName)) { Write-Host "NEW      $($f.FullName)"; $bad++ } }
    if ($bad -eq 0) { Write-Host 'All protected files are exactly as they were when locked.'; exit 0 }
    Write-Host "$bad difference(s) found."; exit 1
}
Write-Host 'Mode must be make or check.'; exit 3
