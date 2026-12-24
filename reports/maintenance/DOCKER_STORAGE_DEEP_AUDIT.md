# Audit Approfondi Docker et WSL2 (Lecture Seule)

**Date :** 2026-12-24  
**Verdict :** `PASS` *(Audit 100 % en lecture seule terminé ; aucune image, conteneur, volume ou configuration modifié)*

---

## 1. État Global du Stockage

- **Espace libre sur `C:` :** **`2,25 Go`** (objectif cible : `>= 5 Go`).
- **Disque virtuel WSL2 Docker (`docker_data.vhdx`) :** **`85,27 Go`** (`C:\Users\USER\AppData\Local\Docker\wsl\disk\docker_data.vhdx`).
- **Disque WSL2 principal (`ext4.vhdx`) :** **`0,09 Go`** (`C:\Users\USER\AppData\Local\Docker\wsl\main\ext4.vhdx`).
- **Projets Compose actifs (`docker compose ls -a`) :**
  - `fraudlens` (`running(13), exited(2)`) — `C:\Users\USER\Downloads\RedFlag\docker-compose.yml` + `docker-compose.tunnel.yml` (**PROTÉGÉ**)
  - `projet_maintidoc` (`running(2)` + `maintidoc-postgres`) — `C:\Users\USER\Downloads\projet_MAINTiDOC\docker-compose.yml` (**PROTÉGÉ**)

---

## 2. Classification des Images Docker (A / B / C)

### A. Suppression potentiellement sûre (anciennes phases MaintiDoc remplacées)

| Image | ID | Taille | Taille unique | Conteneurs associés | Projet | Couches partagées | Risque | Espace Docker récupérable | Espace `C:` après compaction |
|---|---|---:|---:|---|---|---|---|---:|---:|
| `maintidoc-ai:phase12.2` | `efa7de68a7a6` | `10,9 Go` | `10,7 Go` | `maintidoc-api-phase12-2d`, `maintidoc-api-phase12-2d-rag` (`Exited` 47 h) | MaintiDoc (Phase 12.2D) | Base `python:3.11-slim` (`187,3 Mo`) | Faible (remplacée par `projet_maintidoc-api:latest`) | **`~10,7 Go`** | **`~10 Go`** |
| `maintidoc-ai:phase13.5` | `b8a01fe71317` | `2,56 Go` | `2,35 Go` | Aucun (`0`) | MaintiDoc (Phase 13.5) | Base `python:3.11-slim` (`206,6 Mo`) | Faible (remplacée par `projet_maintidoc-api:latest`) | **`~2,35 Go`** | **`~2,3 Go`** |
| `maintidoc-telegram-bot:phase18` | `d3cffcf2c46c` | `195 Mo` | `81,2 Ko` | Aucun (`0`) | MaintiDoc (Phase 18) | Partage `195,2 Mo` avec `projet_maintidoc-telegram_bot:latest` | Nul | `~81 Ko` | négligeable |

### B. Suppression nécessitant une validation (projets tiers hors FraudLens / MaintiDoc)

| Image | ID | Taille | Taille unique | Conteneurs | Projet propriétaire | Couches partagées | Risque | Espace Docker récupérable |
|---|---|---:|---:|---|---|---|---|---:|
| `quay.io/jupyter/pyspark-notebook:spark-4.0.0` | `938fdd57901e` | `6,75 Go` | `6,75 Go` | `0` | Spark / Big Data | `32 o` | Moyen (re-téléchargement `6,75 Go` si besoin) | **`~6,75 Go`** |
| `chatbot_stage-api:latest` | `3424771228d0` | `4,55 Go` | `4,55 Go` | `0` | `chatbot_stage` | `32 o` | Moyen (projet stage) | **`~4,55 Go`** |
| `chatbot_stage-backend:latest` | `3417c67072a6` | `430 Mo` | `430 Mo` | `0` | `chatbot_stage` | `0 o` | Moyen (projet stage) | **`~0,43 Go`** |
| `bde2020/hadoop-namenode:2.0.0-hadoop3.2.1-java8` | `51ad9293ec52` | `2,05 Go` | `46,3 Ko` | `0` | Hadoop / Big Data | **10 couches (`2,05 Go`) partagées avec `datanode`** | Moyen (ne libère `2,05 Go` que si les 2 sont supprimées) | **`~2,05 Go`** (avec `datanode`) |
| `bde2020/hadoop-datanode:2.0.0-hadoop3.2.1-java8` | `ddf6e9ad55af` | `2,05 Go` | `46,1 Ko` | `0` | Hadoop / Big Data | **10 couches (`2,05 Go`) partagées avec `namenode`** | Moyen | *(inclus ci-dessus)* |
| `mcr.microsoft.com/mssql/server:2022-latest` | `e07b9699a2b7` | `2,31 Go` | `2,31 Go` | `0` | `chatbot_stage` / SQL Server | `0 o` | Moyen | **`~2,31 Go`** |
| `confluentinc/cp-kafka:7.4.0` + `cp-zookeeper:7.4.0` | `187dac6627e7`, `90631f224b43` | `1,33 Go` × 2 | `235 Mo` × 2 | `0` | Big Data | `1,09 Go` partagés entre les 2 | Moyen | **`~1,56 Go`** (ensemble) |
| `mysql:8.0` | `7dcddc01f13b` | `1,10 Go` | `1,10 Go` | `0` | `elattaoui-bigdata` | `0 o` | Moyen | **`~1,10 Go`** |

### C. Images et Volumes À PRÉSERVER (FraudLens + MaintiDoc AI actifs)

- **FraudLens (`13` running, `2` exited, `7` volumes `fraudlens_*`) :** `fraudlens-runtime:latest` (`7,55 Go`), `fraudlens-airflow:latest` (`7,55 Go`), `fraudlens-ui:latest` (`845 Mo`), `quay.io/debezium/connect:3.2` (`2,18 Go`), `grafana/grafana:11.3.0` (`646 Mo`), `apache/kafka:3.8.0` (`594 Mo`), `postgres:16-alpine` (`420 Mo`), `cloudflare/cloudflared:latest` (`99,4 Mo`), `caddy:2.8-alpine` (`69,8 Mo`).
- **MaintiDoc AI (`3` conteneurs actifs, `7` volumes `maintidoc_*`) :** `projet_maintidoc-api:latest` (`2,56 Go`), `pgvector/pgvector:0.8.0-pg16` (`622 Mo`), `projet_maintidoc-whatsapp_bot:latest` (`205 Mo`), `projet_maintidoc-telegram_bot:latest` (`195 Mo`).

---

## 3. Procédure de Compaction à Froid de `docker_data.vhdx` (Non Exécutée)

La simple suppression d'images libère de l'espace **à l'intérieur** de `docker_data.vhdx` (`85,27 Go`), mais **ne réduit pas** sa taille sur le disque Windows `C:` sans compaction à froid :

1. **Sauvegardes préalables obligatoires :**
   - Vérifier les dumps PostgreSQL (`backups/maintidoc_pre_phase5.sql` déjà présent) et sauvegarder la base `fraudlens-postgres` si nécessaire.
   - Ne supprimer aucun volume (`fraudlens_*`, `maintidoc_*`).
2. **Conditions d'arrêt propre (uniquement après autorisation explicite) :**
   - Arrêter proprement les services applicatifs (`docker stop` ou arrêt Docker Desktop), puis **`wsl --shutdown`** pour libérer tout verrou sur `docker_data.vhdx`.
   - Vérifier avec `wsl --list --running` qu'aucune distribution WSL2 n'est active.
3. **Compaction à froid :**
   - Via `diskpart` (en mode administrateur) :
     `select vdisk file="C:\Users\USER\AppData\Local\Docker\wsl\disk\docker_data.vhdx"` -> `attach vdisk readonly` -> `compact vdisk` -> `detach vdisk`.
   - *(Ou `Optimize-VHD -Path ... -Mode Full` si le module Hyper-V PowerShell est disponible.)*
4. **Risques d'interruption :**
   - **Interrompre la compaction en cours ou lancer Docker pendant la compaction** peut corrompre `docker_data.vhdx` (perte de toutes les images et volumes Docker).
   - **Ne jamais compacter sans `wsl --shutdown` préalable.**
5. **Vérifications après redémarrage de Docker Desktop :**
   - `docker info`, `docker volume ls` (vérifier les 7 volumes `fraudlens_*` et 7 volumes `maintidoc_*`), redémarrage des stacks FraudLens et MaintiDoc (`api`, `postgres`, `telegram_bot`), et contrôle de `C:` (`>= 5 Go` libres).
