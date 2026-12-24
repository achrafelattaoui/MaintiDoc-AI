# scripts/check_all.ps1
# Vérification globale de l'environnement MaintiDoc (tests, linter, PostgreSQL, Ollama)

$ErrorActionPreference = "Continue"
$pgPort = if ($env:POSTGRES_PORT) { $env:POSTGRES_PORT } else { "5433" }

Write-Host "=== 1. Tests hors intégration (.venv\Scripts\pytest.exe) ===" -ForegroundColor Cyan
$unitOut = & .venv\Scripts\pytest.exe -m "not integration" -q --tb=short 2>&1
$unitExit = $LASTEXITCODE
$unitOut | Write-Host

Write-Host "`n=== 2. Linter (ruff) ===" -ForegroundColor Cyan
& .venv\Scripts\ruff.exe check app/ mcp_server/ tests/ eval/ scripts/ --select E,F,W --ignore E501
$ruffExit = $LASTEXITCODE

Write-Host "`n=== 3. Statut PostgreSQL MaintiDoc (port $pgPort) ===" -ForegroundColor Cyan
$pgCheck = docker ps --filter "name=maintidoc-postgres" --format "{{.Names}} : {{.Status}}" 2>$null
if ($pgCheck) {
    Write-Host $pgCheck
} else {
    Write-Host "maintidoc-postgres non détecté. Vérification port $pgPort..."
    Test-NetConnection -ComputerName 127.0.0.1 -Port ([int]$pgPort) -InformationLevel Quiet
}

Write-Host "`n=== 4. Statut Ollama ===" -ForegroundColor Cyan
ollama list

Write-Host "`n=== Résumé ===" -ForegroundColor Cyan
$summaryLine = ($unitOut | Select-String -Pattern "\d+\s+passed" | Select-Object -Last 1)
if ($summaryLine) {
    Write-Host "Pytest (not integration) : $summaryLine (exit $unitExit)"
} else {
    Write-Host "Pytest (not integration) : exit $unitExit"
}
Write-Host "Ruff exit code           : $ruffExit"
