param(
    [string]$ContainerName = "maintidoc-postgres",
    [string]$Database = $(if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "maintidoc" }),
    [string]$User = $(if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "maintidoc_user" }),
    [string]$BackupDir = "backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$outFile = Join-Path $BackupDir "maintidoc_${Database}_${timestamp}.dump"

Write-Host "Sauvegarde PostgreSQL ($ContainerName / $Database) vers $outFile ..." -ForegroundColor Cyan
docker exec $ContainerName pg_dump -U $User -d $Database -F c -f /tmp/maintidoc_backup.dump
docker cp "${ContainerName}:/tmp/maintidoc_backup.dump" $outFile
docker exec $ContainerName rm -f /tmp/maintidoc_backup.dump

if (-not (Test-Path $outFile) -or (Get-Item $outFile).Length -eq 0) {
    throw "Échec de la sauvegarde : fichier vide ou manquant ($outFile)."
}

Write-Host "Sauvegarde réussie : $outFile ($((Get-Item $outFile).Length) octets)" -ForegroundColor Green
