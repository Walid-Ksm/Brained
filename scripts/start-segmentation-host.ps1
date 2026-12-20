param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$settings = @{}
foreach ($line in Get-Content -LiteralPath ".env") {
    if ($line -match '^([^#=]+)=(.*)$') {
        $settings[$matches[1].Trim()] = $matches[2]
    }
}
$env:SEG_BACKEND = $settings["SEG_BACKEND"]
$env:SEG_NNUNET_SHA256 = $settings["SEG_NNUNET_SHA256"]
$env:SEG_NNUNET_CONFIG = $settings["SEG_NNUNET_CONFIG"]
$env:SEG_DEVICE = "cuda"
$env:OMP_NUM_THREADS = "4"
$env:SEG_S3_ENDPOINT = "http://127.0.0.1:9000"
$env:SEG_S3_BUCKET = "brained"
$env:AWS_ACCESS_KEY_ID = $settings["MINIO_ROOT_USER"]
if (!$env:AWS_ACCESS_KEY_ID) { $env:AWS_ACCESS_KEY_ID = "brained-local" }
$env:AWS_SECRET_ACCESS_KEY = $settings["MINIO_ROOT_PASSWORD"]
$env:AWS_DEFAULT_REGION = "us-east-1"
$env:OIDC_ISSUER = "http://localhost:8180/realms/brained"
$env:OIDC_JWKS = "$env:OIDC_ISSUER/protocol/openid-connect/certs"
$env:OIDC_AUDIENCE = "brained"
& $Python -m uvicorn app:app --app-dir ai/segmentation-service --host 127.0.0.1 --port 8101
exit $LASTEXITCODE
