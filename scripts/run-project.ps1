$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$LegacyModsDir = Join-Path $env:APPDATA ".minecraft\mods"
$ModsDir = Join-Path $env:APPDATA ".minecraft\mods\fabric\26.3"
$JarPattern = "throne-of-blocks-*.jar"
$SourceJar = Get-ChildItem (Join-Path $RepoRoot "mod\build\libs") -Filter $JarPattern -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notlike "*-sources.jar" } |
    Select-Object -First 1

if (-not (Test-Path $ModsDir)) {
    throw "Target mods folder not found: $ModsDir"
}

# Remove any leftover jar from a previous crash (both new sorter folder and root mods folder)
Get-ChildItem $LegacyModsDir -Filter $JarPattern -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem $ModsDir -Filter $JarPattern -ErrorAction SilentlyContinue | Remove-Item -Force
Write-Host "[run-project] MOD OFF (cleanup check complete)"

if (-not $SourceJar) {
    throw "Built mod jar not found in mod\build\libs\. Run .\gradlew build inside mod\ first."
}

$TargetJar = Join-Path $ModsDir $SourceJar.Name
try {
    Copy-Item $SourceJar.FullName $TargetJar -Force
    Write-Host "[run-project] MOD ON -> $TargetJar"
    Write-Host "[run-project] Launch Minecraft (Fabric 26.3, 2560 MB, world name containing 'throne_of_blocks'). Press Ctrl+C when finished."
    & (Join-Path $PSScriptRoot "run-brain.ps1")
}
finally {
    if (Test-Path $TargetJar) {
        Remove-Item $TargetJar -Force
    }
    Write-Host "[run-project] MOD OFF (removed $TargetJar)"
}