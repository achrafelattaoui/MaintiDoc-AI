# scripts/check_all.ps1
# Vérification globale de l'environnement MaintiDoc (tests, linter, PostgreSQL, Ollama)

$ErrorActionPreference = "Continue"

Write-Host "=== 1. Tests unitaires (pytest) ===" -ForegroundColor Cyan
.\.venv\Scripts\pytest.exe tests/test_agent.py tests/test_mcp_security.py -v
$pytestExit = $LASTEXITCODE

Write-Host "`n=== 2. Linter (ruff) ===" -ForegroundColor Cyan
.\.venv\Scripts\ruff.exe check app/ mcp_server/ scripts/ tests/ --select E,F,W --ignore E501
$ruffExit = $LASTEXITCODE

Write-Host "`n=== 3. Statut PostgreSQL ===" -ForegroundColor Cyan
$pgCheck = docker ps --filter "name=postgres" --format "{{.Names}} : {{.Status}}" 2>$null
if ($pgCheck) {
    Write-Host $pgCheck
} else {
    Write-Host "PostgreSQL (Docker) non détecté ou arrêté. Vérification port 5432..."
    Test-NetConnection -ComputerName 127.0.0.1 -Port 5432 -InformationLevel Quiet
}

Write-Host "`n=== 4. Statut Ollama et modèles ===" -ForegroundColor Cyan
ollama list
ollama ps

Write-Host "`n=== Résumé ===" -ForegroundColor Cyan
Write-Host "pytest exit code : $pytestExit"
Write-Host "ruff exit code   : $ruffExit"
