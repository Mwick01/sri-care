# Run from the repository root, after rebuilding the Phase 2 containers.
# Use an unregistered seeded customer. This script changes its demo password.
param([string]$BaseUrl = 'http://localhost:8080/api/v1', [string]$Mobile = '0770000001')
$ErrorActionPreference = 'Stop'
function Send-Json($Path, $Body, $Headers = @{}) {
    Invoke-RestMethod -Method Post -Uri "$BaseUrl$Path" -ContentType 'application/json' -Body ($Body | ConvertTo-Json -Compress) -Headers $Headers
}
Write-Host 'Requesting registration OTP. Open http://localhost:8025 and find the latest simulated SMS for this mobile number.'
Send-Json '/auth/register/request-otp' @{ mobile_number=$Mobile } | Out-Host
$Otp = Read-Host 'Enter registration OTP from Mailpit'
$Verified = Send-Json '/auth/register/verify-otp' @{mobile_number=$Mobile;otp=$Otp}
Send-Json '/auth/register' @{mobile_number=$Mobile;verification_token=$Verified.verification_token;password='SriCareDemo123!'} | Out-Host
$Login = Send-Json '/auth/login' @{mobile_number=$Mobile;password='SriCareDemo123!'}
$Headers = @{Authorization="Bearer $($Login.access_token)"}
Write-Host 'Profile:'
Invoke-RestMethod -Uri "$BaseUrl/customers/me" -Headers $Headers | Out-Host
Write-Host 'Service catalogue:'
$Services = Invoke-RestMethod -Uri "$BaseUrl/services" -Headers $Headers
$Services | Format-Table service_id,name,service_type,price
$Roaming = $Services | Where-Object {$_.service_code -eq 'ROAMING'} | Select-Object -First 1
if (-not $Roaming) { throw 'Missing ROAMING service' }
$Id=$Roaming.service_id
Write-Host 'Activating and deactivating international roaming:'
Send-Json "/services/$Id/activate" @{} $Headers | Out-Host
Send-Json "/services/$Id/deactivate" @{} $Headers | Out-Host
Invoke-RestMethod -Uri "$BaseUrl/subscriptions" -Headers $Headers | Format-Table subscription_id,name,status,provisioning_ref
Write-Host 'Changing demo password:'
Send-Json '/auth/password/change' @{current_password='SriCareDemo123!';new_password='SriCareDemo456!'} $Headers | Out-Host
$Login = Send-Json '/auth/login' @{mobile_number=$Mobile;password='SriCareDemo456!'}
Write-Host 'Requesting password recovery OTP. Open Mailpit again.'
Send-Json '/auth/password/forgot' @{mobile_number=$Mobile} | Out-Host
$Otp = Read-Host 'Enter PASSWORD_RESET OTP from Mailpit'
Send-Json '/auth/password/reset' @{mobile_number=$Mobile;otp=$Otp;new_password='SriCareDemo123!'} | Out-Host
$Login = Send-Json '/auth/login' @{mobile_number=$Mobile;password='SriCareDemo123!'}
Write-Host 'PASS: registration, login, profile, service catalogue, activation, deactivation, password change and recovery.' -ForegroundColor Green
Write-Host "Demo credentials: $Mobile / SriCareDemo123! (local only)"
Write-Host 'Check RabbitMQ queues: sms.queue and push.queue should contain service events until workers are implemented.'
