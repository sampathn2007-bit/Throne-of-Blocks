$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$Expected = @(
    @{ Name = "1.7B model"; Path = "models\Ternary-Bonsai-1.7B-PQ2_0.gguf" },
    @{ Name = "4B model";   Path = "models\Bonsai-4B-Q1_0.gguf" },
    @{ Name = "llama-server"; Path = "tools\llama\llama-server.exe" }
)

$AllPresent = $true
foreach ($item in $Expected) {
    if (Test-Path $item.Path) {
        $f = Get-Item $item.Path
        $hash = (Get-FileHash $item.Path -Algorithm SHA256).Hash
        Write-Host ("[OK] {0}: {1} ({2:N1} MB) sha256={3}" -f $item.Name, $item.Path, ($f.Length / 1MB), $hash.Substring(0, 16))
    } else {
        Write-Host ("[MISSING] {0}: {1}" -f $item.Name, $item.Path)
        $AllPresent = $false
    }
}

if (-not $AllPresent) {
    Write-Host "Place the missing files from PrismML's release into models\ and tools\llama\ (hashes are printed once present; no unverified download URLs are hardcoded)."
    exit 1
}
Write-Host "[fetch-models] All required local assets verified."