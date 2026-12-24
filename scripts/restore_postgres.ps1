param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [string]$ContainerName = "maintidoc-postgres",
    [string]$Database = $(if ($env:POSTGRES_DB) { $env:POSTGRES_DB } else { "maintidoc" }),
    [string]$User = $(if ($env:POSTGRES_USER) { $env:POSTGRES_USER } else { "maintidoc_user" })
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) {
    throw "Fichier de sauvegarde introuvable : $BackupFile"
}

Write-Host "Restauration PostgreSQL ($ContainerName / $Database) depuis $BackupFile ..." -ForegroundColor Cyan
docker cp $BackupFile "${ContainerName}:/tmp/maintidoc_restore.dump"
docker exec $ContainerName pg_restore -U $User -d $Database --clean --if-exists /tmp/maintidoc_restore.dump
docker exec $ContainerName rm -f /tmp/maintidoc_restore.dump
docker exec $ContainerName psql -U $User -d $Database -c "SELECT COUNT(*) AS documents FROM documents; SELECT COUNT(*) AS chunks FROM text_chunks;"

Write-Host "Restauration terminée et vérifiée." -ForegroundColor Green
