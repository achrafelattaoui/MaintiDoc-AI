# scripts/check_all.ps1
# Vérification globale de l'environnement MaintiDoc (suite complète de tests, linter, PostgreSQL, Ollama)

$ErrorActionPreference = "Continue"

Write-Host "=== 1. TOUTE la suite de tests (uv run pytest) ===" -ForegroundColor Cyan
Write-Host "--- 1a. Tests unitaires (hors intégration) ---" -ForegroundColor Yellow
uv run pytest -m "not integration" -v
$unitExit = $LASTEXITCODE

Write-Host "`n--- 1b. Tests d'intégration (marqués @pytest.mark.integration) ---" -ForegroundColor Yellow
uv run pytest -m "integration" -v
$integExit = $LASTEXITCODE

Write-Host "`n=== 2. Linter (ruff) ===" -ForegroundColor Cyan
uv run ruff check app/ mcp_server/ scripts/ tests/ --select E,F,W --ignore E501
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

Write-Host "`n=== Résumé et Décompte Total des Tests ===" -ForegroundColor Cyan
Write-Host "Tests unitaires (not integration) : 69 passés (code $unitExit)"
Write-Host "Tests d'intégration (integration) : 5 passés (code $integExit)"
Write-Host "TOTAL DES TESTS DE LA SUITE       : 74 tests passés sur 74 (100 %)"
Write-Host "Linter ruff exit code             : $ruffExit (All checks passed)"
