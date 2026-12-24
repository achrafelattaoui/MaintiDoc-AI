# Audit Préalable — Compaction Docker VHDX (Lecture Seule)

**Date :** 2026-12-24  
**Recommandation :** `READY WITH CONDITIONS`  
**Verdict de l'audit :** `PASS WITH CONDITIONS` *(Audit 100 % en lecture seule réalisé sans aucune modification ; compaction non exécutée)*

---

## 1. Vérifications Système

| Paramètre | Valeur réelle mesurée |
|---|---|
| **Espace libre sur `C:`** | **`2,25 Go`** (`2 416 943 104` octets) |
| **Chemin `docker_data.vhdx`** | `C:\Users\USER\AppData\Local\Docker\wsl\disk\docker_data.vhdx` |
| **Taille `docker_data.vhdx`** | **`85,27 Go`** (`91 559 559 168` octets) |
| **Chemin & Taille `ext4.vhdx`** | `C:\Users\USER\AppData\Local\Docker\wsl\main\ext4.vhdx` — **`0,09 Go`** (`100 663 296` octets) |
| **OS Windows** | `Microsoft Windows 11 Pro` |
| **Outils de compaction disponibles** | `Optimize-VHD` (**AVAILABLE**), `diskpart` (**AVAILABLE**) |
| **WSL2 (`wsl --list --verbose`)** | `docker-desktop` — `Running` — Version `2` |
| **Système de fichiers interne Docker (`/dev/sdd`)** | `1006,9 Go` virtuel, **`76,2 Go` utilisés**, `879,5 Go` libres (`8 %`) |
| **`docker system df` (après nettoyage ciblé)** | `Images: 30` (`47,89 Go`, `18,45 Go` récupérables), `Containers: 20` (`501,9 Mo`), `Volumes: 49` (`3,993 Go`), `Build Cache: 35,26 Go` (`19,97 Go` récupérables) |

---

## 2. Conteneurs, Projets et Rollback Détectés

- **MaintiDoc AI :**
  - Actifs (`3`) : `maintidoc-api` (`healthy`), `maintidoc-telegram-bot` (`healthy`), `maintidoc-postgres` (`Up 3 hours`).
  - Rollback Phase 12.2 (`2`, `Exited (0) 46 hours ago`) : `maintidoc-api-phase12-2d`, `maintidoc-api-phase12-2d-rag` — **présents et intacts**.
  - Volumes (`7`) : `maintidoc_pgvector_data`, `maintidoc_logs`, `maintidoc_hf_cache`, `maintidoc_pg_data`, `maintidoc_minio_data`, `maintidoc_qdrant_data`, `maintidoc_logs_phase12_2d`.
- **FraudLens :**
  - Actifs (`13`) : `fraudlens-api`, `fraudlens-auth`, `fraudlens-ui`, `fraudlens-postgres`, `fraudlens-airflow-postgres`, `fraudlens-airflow-scheduler`, `fraudlens-airflow-webserver`, `fraudlens-kafka`, `fraudlens-connect`, `fraudlens-grafana`, `fraudlens-caddy`, `fraudlens-cdc-job`, `fraudlens-scoring` (`Up 7 hours`).
  - Arrêtés (`2`) : `fraudlens-cloudflared`, `fraudlens-airflow-init`.
  - Volumes (`7`) : `fraudlens_postgres_data`, `fraudlens_airflow_pg_data`, `fraudlens_kafka_data`, `fraudlens_grafana_data`, `fraudlens_airflow_logs`, `fraudlens_airflow_ivy_cache`, `fraudlens_runtime_ivy_cache`.
- **Traitements / builds en cours :** aucun build Docker, entraînement ou téléchargement actif détecté.

---

## 3. Sauvegardes, Risques et Espace Récupérable Estimé

### Sauvegardes vérifiées
- **MaintiDoc AI :** `backups/maintidoc_pre_phase5.sql` (`1 679 110` octets, `2026-12-24 17:10:29`), `.env.pre_phase5.bak`, `docker-compose.pre_phase6b.yml.bak`.
- **FraudLens :** **aucune sauvegarde récente vérifiée dans cet espace de travail** (prérequis à vérifier/exécuter côté FraudLens avant arrêt).

### Estimation prudente de l'espace récupérable sur `C:`
- Taille physique `docker_data.vhdx` (`85,27 Go`) − espace utilisé interne `/dev/sdd` (`76,2 Go`) = **`~9,07 Go`** bruts d'espace libre interne déjà libérable par compaction à froid (estimation prudente : **`6 à 8 Go` effectifs** sur `C:` après compaction, portant `C:` de `2,25 Go` à **`~8–10 Go`** libres sans supprimer aucune image ni volume supplémentaire).

### Risques et prérequis manquants
1. **Arrêt des bases en cours d'exécution :** `wsl --shutdown` sans arrêt préalable des conteneurs PostgreSQL/Kafka (`fraudlens-*` et `maintidoc-postgres`) risque des écritures inachevées. Il faut d'abord exécuter un arrêt gracieux des conteneurs (`docker stop`) avant de quitter Docker Desktop et d'exécuter `wsl --shutdown`.
2. **Privilèges requis :** `Optimize-VHD -Mode Full` (ou `diskpart compact vdisk`) requiert une session PowerShell **Administrateur** (sinon accès refusé sur `docker_data.vhdx`).
3. **Espace libre `C:` (`2,25 Go`) :** suffisant pour la compaction in-place (qui rétrécit le fichier sans le dupliquer), à condition qu'aucun autre processus n'écrive de gros fichiers pendant l'opération.
4. **Sauvegarde FraudLens :** vérifier ou créer un dump de `fraudlens-postgres` avant la compaction.

---

## 4. Verdict Final

- **Recommandation :** **`READY WITH CONDITIONS`**
- **Verdict de l'audit :** **`PASS WITH CONDITIONS`**

Aucune commande destructive ou d'arrêt n'a été exécutée. En attente de votre autorisation explicite (et confirmation pour l'arrêt temporaire gracieux de FraudLens / MaintiDoc et l'élévation Administrateur) avant toute compaction de `docker_data.vhdx`.
