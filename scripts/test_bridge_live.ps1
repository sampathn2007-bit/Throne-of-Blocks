$ErrorActionPreference = "Stop"
$Base = "http://127.0.0.1:8000"

$status = Invoke-RestMethod "$Base/status"
if (-not $status.bridge_connected) {
    throw "Bridge is not connected (bridge_connected=false). Start run-brain.ps1 / run-project.ps1 and join a throne_of_blocks world first."
}
Write-Host "[PASS] bridge_connected=true (last_tps=$($status.last_tps))"

$msgs = Invoke-RestMethod "$Base/messages?limit=30" | ForEach-Object { $_ }
$state = $msgs | Where-Object { $_.msg_type -eq "state_update" -and $_.payload.character -eq "c_1" } | Select-Object -First 1
if (-not $state) {
    throw "No state_update found for c_1 yet. Make sure the game is unpaused and wait 2 seconds."
}

$sx = [int]$state.payload.pos.x
$sy = [int]$state.payload.pos.y
$sz = [int]$state.payload.pos.z
$tx = $sx + 6
Write-Host "[INFO] c_1 start pos=($sx, $sy, $sz) -> target=($tx, $sy, $sz)"

$sayId = "ord_say_" + [guid]::NewGuid().ToString("N").Substring(0, 8)
$gotoId = "ord_goto_" + [guid]::NewGuid().ToString("N").Substring(0, 8)

$sayBody = @{
    type = "say"
    payload = @{
        order_id = $sayId
        character = "c_1"
        text = "Live bridge test OK!"
    }
} | ConvertTo-Json -Depth 6

$gotoBody = @{
    type = "ruler_action"
    payload = @{
        order_id = $gotoId
        character = "c_1"
        steps = @(@{ op = "goto"; pos = @{ x = $tx; y = $sy; z = $sz } })
    }
} | ConvertTo-Json -Depth 6

Invoke-RestMethod -Method Post -Uri "$Base/dev/send" -ContentType "application/json" -Body $sayBody | Out-Null
Invoke-RestMethod -Method Post -Uri "$Base/dev/send" -ContentType "application/json" -Body $gotoBody | Out-Null

Start-Sleep -Seconds 4
$after = Invoke-RestMethod "$Base/messages?limit=25" | ForEach-Object { $_ }
$sayDone = $after | Where-Object { $_.msg_type -eq "order_result" -and $_.payload.order_id -eq $sayId -and $_.payload.status -eq "completed" }
$gotoDone = $after | Where-Object { $_.msg_type -eq "order_result" -and $_.payload.order_id -eq $gotoId -and $_.payload.status -eq "completed" }
$latestState = $after | Where-Object { $_.msg_type -eq "state_update" -and $_.payload.character -eq "c_1" } | Select-Object -First 1

if (-not $sayDone) { throw "say ($sayId) did not complete." }
Write-Host "[PASS] say completed ($sayId)"

if (-not $gotoDone) { throw "goto ($gotoId) did not complete." }
Write-Host "[PASS] goto completed ($gotoId)"

$ax = [int]$latestState.payload.pos.x
if ($ax -ne $tx) { throw "c_1 x expected $tx, got $ax" }
Write-Host "[PASS] c_1 moved to ($ax, $($latestState.payload.pos.y), $($latestState.payload.pos.z))"
Write-Host "[PASS] Live M1 bridge test PASSED."