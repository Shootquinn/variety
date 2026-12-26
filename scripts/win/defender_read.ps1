# Defender detection list as JSON (TP-9.1b FSM-01 step 6; D9-16). Read only.
# Prints {"status": "ok" | "denied" | "error", "detections": [{"resources": [...], "threat_id": n,
# "time": "..."}], "error": "..."}; exit 0.
$ErrorActionPreference = "Stop"
try {
    $d = @(Get-MpThreatDetection)
    $list = @($d | Where-Object { $_ } | ForEach-Object {
        @{ resources = @($_.Resources); threat_id = $_.ThreatID; time = "$($_.InitialDetectionTime)" }
    })
    @{ status = "ok"; detections = $list } | ConvertTo-Json -Depth 4 -Compress
} catch {
    $msg = "$($_.Exception.Message)"
    $status = if ($msg -match "denied|0x80070005" -or $_.Exception -is [System.UnauthorizedAccessException]) { "denied" } else { "error" }
    @{ status = $status; detections = @(); error = $msg } | ConvertTo-Json -Depth 4 -Compress
}
exit 0
