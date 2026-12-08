# Run after Phase 2 and 3 tests have published their events.
param([string]$BaseUrl='http://localhost:8080/api/v1',[string]$Mobile='0770000001',[string]$Password='SriCareDemo123!')
$ErrorActionPreference='Stop'
$Login=Invoke-RestMethod -Method Post -Uri "$BaseUrl/auth/login" -ContentType 'application/json' -Body (@{mobile_number=$Mobile;password=$Password}|ConvertTo-Json -Compress)
$Headers=@{Authorization="Bearer $($Login.access_token)"}
$Expected=@(
    @{Topic='service.activated';Channels=@('SMS','PUSH')},
    @{Topic='service.deactivated';Channels=@('SMS','PUSH')},
    @{Topic='payment.completed';Channels=@('EMAIL','SMS','PUSH')},
    @{Topic='bill.generated';Channels=@('EMAIL','SMS','PUSH')},
    @{Topic='bill.reminder';Channels=@('EMAIL','SMS','PUSH')}
)
$Missing=@()
for ($i=0;$i -lt 30;$i++) {
    $Rows=@(Invoke-RestMethod "$BaseUrl/notifications?limit=500" -Headers $Headers)
    $Missing=@(foreach ($Test in $Expected) {
        foreach ($Channel in $Test.Channels) {
            if (-not ($Rows | Where-Object {$_.event_type -eq $Test.Topic -and $_.channel -eq $Channel -and $_.status -eq 'SENT'})) { "$($Test.Topic) / $Channel" }
        }
    })
    if ($Missing.Count -eq 0) {break}
    Start-Sleep -Seconds 2
}
$Rows | Format-Table event_type,channel,status,attempts,created_at
if ($Missing.Count -gt 0) {throw ('Expected delivery records missing: '+($Missing -join ', ')+'. Check worker logs and whether the prior events were published.')}
$Duplicates=$Rows | Group-Object event_id,channel | Where-Object {$_.Count -gt 1}
if ($Duplicates) {throw 'Duplicate event/channel records found'}
try {
    Invoke-RestMethod "$BaseUrl/notifications" | Out-Null
    throw 'Unauthenticated notification request accepted'
} catch {
    if (-not $_.Exception.Response -or [int]$_.Exception.Response.StatusCode -ne 401) {throw}
}
Write-Host 'PASS: expected channel delivery records, no duplicate event/channel records, authentication required.' -ForegroundColor Green
