# Runbook d'Exploitation Production (`PRODUCTION_RUNBOOK.md`)

## Démarrage en production
1. Vérifier `.env` (`ENVIRONMENT=production`, `DEMO_MODE=false`, secrets >= 32 caractères, `AUTH_USERS_JSON`, mot de passe PostgreSQL fort).
2. Construire et démarrer les services : `docker compose --profile prod up -d --build`.
3. Appliquer les migrations SQL si nouvelle base (`db/migrations/001..006`).
4. Vérifier `/health` (`200 OK`) et `/ready` (`{"status": "ready", "postgres": "connected"}`).

## Sauvegarde et Restauration
- **Sauvegarde :** `powershell -File scripts/backup_postgres.ps1` (crée `backups/maintidoc_<db>_<timestamp>.dump`).
- **Restauration :** `powershell -File scripts/restore_postgres.ps1 -BackupFile backups\<fichier>.dump` (restaure et vérifie le nombre de `documents` et `text_chunks`).

## Stratégie de Rollback
1. En cas d'anomalie applicative : revenir au tag Docker précédent (`docker compose --profile prod up -d --no-build`) sans modifier le volume `pgvector_data`.
2. En cas d'anomalie base de données : restaurer le dernier dump validé via `scripts/restore_postgres.ps1`.
