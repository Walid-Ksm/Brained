param(
    [switch]$Reset,
    [switch]$Cpu,
    [switch]$NoRag,
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$marker = "data/demo-project.txt"
$project = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { "" }
if ($project -and $project -notmatch '^brained-pfa-demo-[a-f0-9]{8}$') {
    throw "Unexpected demo project name."
}
if ($Reset -and $project) {
    docker compose -p $project -f docker-compose.yml -f docker-compose.demo.yml --profile phase4 --profile phase6 --profile rag stop
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    $project = ""
}
if (!$project) {
    $project = "brained-pfa-demo-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
    $project | Set-Content -Encoding ascii $marker
}
if (!$env:PYTHONPATH -and (Test-Path ".venv/nibabel")) {
    $env:PYTHONPATH = ".venv/phase4;.venv/phase3b;.venv"
}
& $Python scripts/demo_seed.py realm
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$compose = @("compose", "-p", $project, "-f", "docker-compose.yml", "-f", "docker-compose.demo.yml",
             "--profile", "phase4", "--profile", "phase6")
if (!$Cpu) { $compose += @("-f", "docker-compose.gpu.yml", "--profile", "gpu") }
$services = @("gateway", "classification")
if (!$NoRag) {
    $compose += @("--profile", "rag")
    $services += "rag"
    $env:DEMO_RAG_URL = "http://rag:8103"
} else { $env:DEMO_RAG_URL = "" }
docker @compose up -d --wait --build @services
if ($LASTEXITCODE) { exit $LASTEXITCODE }
# Switching profiles can replace analysis with a different container address.
# Restart the gateway to clear its cached upstream DNS entries.
docker @compose restart gateway
if ($LASTEXITCODE) { exit $LASTEXITCODE }
docker @compose up -d --wait --no-build gateway
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if (!$NoRag) {
    $container = (docker @compose ps -q ollama).Trim()
    $models = docker exec $container ollama list | Out-String
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    if ($models -match 'qwen2\.5:0\.5b-instruct\s+a8b0c5157701' -and $models -match 'bge-m3:567m-fp16\s+790764642607') {
        Write-Output "Ollama models already available."
    } elseif (Test-Path "data/ollama-models/manifests") {
        docker exec $container mkdir -p /root/.ollama/models
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
        docker cp "data/ollama-models/." "${container}:/root/.ollama/models"
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    } else {
        docker @compose exec -T ollama ollama pull qwen2.5:0.5b-instruct
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
        docker @compose exec -T ollama ollama pull bge-m3:567m-fp16
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
}
$seedArgs = @("scripts/demo_seed.py", "seed", "--project", $project)
if ($Cpu) { $seedArgs += "--cpu" }
& $Python @seedArgs
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Write-Output "Demo ready in $project. Use doctor-pfa or patient-pfa-061 with DEMO_PASSWORD."
