# API fuzz testing with schemathesis against the OpenAPI schema (constitution Art. 8.1 / Art. 13).
# Needs the server running (python manage.py runserver) and demo data (seed_demo).
# Uses student10 so fuzzing never touches the accounts used in the demo.
param([string]$BaseUrl = "http://localhost:8000", [int]$Examples = 10)

$password = if ($env:DEMO_PASSWORD) { $env:DEMO_PASSWORD } else { "Campus#2026" }  # pragma: allowlist secret
$body = @{ email = "student10@campus.edu.pk"; password = $password } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/v1/auth/login/" -ContentType "application/json" -Body $body).access
if (-not $token) { Write-Error "Login failed - is the server running and seeded?"; exit 1 }

New-Item -ItemType Directory -Force reports | Out-Null
# Auth endpoints are excluded so the fuzzer cannot change or blacklist the test user's credentials.
schemathesis run "$BaseUrl/api/schema/" `
  --checks not_a_server_error `
  --max-examples $Examples `
    --rate-limit "90/m" `
  --exclude-path-regex "/api/v1/auth/" `
  -H "Authorization: Bearer $token" 2>&1 | Tee-Object -FilePath reports\fuzz.txt
exit $LASTEXITCODE
