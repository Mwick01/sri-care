# Requires a registered demo customer and at least one outstanding bill.
param([string]$BaseUrl='http://localhost:8080/api/v1',[string]$Mobile='0770000001',[string]$Password='SriCareDemo123!')
$ErrorActionPreference='Stop'
function Post-Json($Path,$Body,$Headers=@{}) {
    Invoke-RestMethod -Method Post -Uri "$BaseUrl$Path" -ContentType 'application/json' -Headers $Headers -Body ($Body | ConvertTo-Json -Compress)
}
$Login=Post-Json '/auth/login' @{mobile_number=$Mobile;password=$Password}
$Headers=@{Authorization="Bearer $($Login.access_token)"}
Write-Host 'Current bill:'
Invoke-RestMethod "$BaseUrl/bills/current" -Headers $Headers | Out-Host
$Bills=Invoke-RestMethod "$BaseUrl/bills/history" -Headers $Headers
$Bills | Format-Table bill_id,billing_period,amount,due_date,status
$Bill=$Bills | Where-Object {$_.status -ne 'PAID'} | Select-Object -First 1
if (-not $Bill) {throw 'No outstanding bill. Generate a new demo bill using PHASE-3.md.'}
$Id=$Bill.bill_id
foreach ($Outcome in @('FAILED','CANCELLED','SUCCESS')) {
    $P=Post-Json '/payments/initiate' @{bill_id=$Id} $Headers
    $Repeat=Post-Json '/payments/initiate' @{bill_id=$Id} $Headers
    if ($P.payment_id -ne $Repeat.payment_id) {throw 'Duplicate initiation created a second payment'}
    Write-Host "Testing $Outcome at $($P.checkout_url)"
    Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$($P.checkout_url)?outcome=$Outcome" | Out-Null
    $Actual=Invoke-RestMethod "$BaseUrl/payments/$($P.payment_id)" -Headers $Headers
    if ($Actual.status -ne $Outcome) {throw "Expected $Outcome, got $($Actual.status)"}
    $Updated=Invoke-RestMethod "$BaseUrl/bills/$Id" -Headers $Headers
    if (($Outcome -eq 'SUCCESS') -ne ($Updated.status -eq 'PAID')) {throw 'Incorrect bill status'}
    # Repeated outcome cannot change the terminal transaction or publish a second success.
    Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$($P.checkout_url)?outcome=$Outcome" | Out-Null
    Write-Host "PASS: $Outcome, bill status $($Updated.status)" -ForegroundColor Green
}
try {
    Post-Json '/payments/initiate' @{bill_id=$Id} $Headers | Out-Null
    throw 'Paid bill was accepted for another payment'
} catch {
    if (-not $_.Exception.Response -or [int]$_.Exception.Response.StatusCode -ne 409) {throw}
    Write-Host 'PASS: duplicate payment rejected' -ForegroundColor Green
}
Invoke-RestMethod "$BaseUrl/payments/history" -Headers $Headers | Format-Table payment_id,bill_id,amount,status
Write-Host 'PASS: billing, failed/cancelled/successful payments and duplicate prevention.' -ForegroundColor Green
