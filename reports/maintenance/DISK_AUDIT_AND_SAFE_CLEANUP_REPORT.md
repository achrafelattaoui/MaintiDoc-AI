# Rapport Final — Nettoyage Sécurisé du Disque C:

**Date :** 2026-12-24  
**Verdict :** `PASS WITH CONDITIONS` *(Nettoyage ciblé de `2,04 Go` réussi sans aucun impact sur FraudLens ou MaintiDoc AI ; espace libre porté à `2,25 Go`, encore inférieur au seuil cible de `5 Go`)*

---

## 1. Espace Disque `C:` (Avant / Après)

| Métrique | Avant | Après | Gain |
|---|---:|---:|---:|
| **Espace libre `C:`** | `0,20 Go` (`219 631 616` octets) | **`2,25 Go`** (`2 411 290 624` octets) | **`+2,04 Go`** (`2 090,12 Mo`) |

---

## 2. Fichiers Supprimés (Corbeille Windows — 9 installateurs autorisés uniquement)

| Fichier | Taille | SHA256 (12 car.) | Justification |
|---|---:|---|---|
| `SSMS-Setup-ENU.exe` | `473,20 Mo` | `12DD3B24330A` | Installateur public SSMS, sans lien FraudLens/MaintiDoc |
| `VMware-workstation-full-17.6.1-24319023.exe` | `447,93 Mo` | `F95429E395A5` | Ancien installateur VMware (doublon de 17.6.4) |
| `mysql-installer-community-8.0.42.0.msi` | `353,66 Mo` | `04AC71A3F67C` | Installateur public MySQL (projets sur PostgreSQL Docker) |
| `vmware-workstation-windows-17.6.4-4873.exe` | `245,44 Mo` | `5B8CFB436065` | Installateur public VMware, sans lien FraudLens/MaintiDoc |
| `Antigravity (2).exe` | `208,48 Mo` | `3874FC761E5C` | Installateur déjà appliqué (`Antigravity.exe` installé) |
| `Antigravity (1).exe` | `165,06 Mo` | `7F97F3353B9B` | Ancien installateur déjà appliqué |
| `OnVUE-26.21.273.exe` | `96,57 Mo` | `94C6A68150CC` | Client d'examen Pearson VUE |
| `mongosh-2.5.8-x64.msi` | `50,89 Mo` | `919E9821D99A` | Installateur public MongoDB Shell |
| `mongosh-2.5.8-win32-x64.zip` | `48,88 Mo` | `80242DF99BF6` | Archive installateur public MongoDB Shell |
| **Total supprimé (`9` fichiers)** | **`2 090,12 Mo` (`2,04 Go`)** | — | — |

---

## 3. Fichiers Conservés

- **Corbeille Windows :** **`496` éléments conservés intacts**, incluant `Projet_nosql.zip`, `MedAgent-Achraf_Elattaoui.zip`, `TaskReward.zip`, `labs_Bousmah.zip`, `bagisto-2.3.zip`, archives Java/Hadoop, PDF/documents de stage, vidéos `G:\My Drive` et fichiers `.tmp` PowerPoint.
- **Caches & Modèles :** `C:\Users\USER\.cache\huggingface` (`11` répertoires Hub intacts), `C:\Users\USER\.ollama\models` (`4` modèles intacts), `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` (`1 929 911 040` octets), `eval/gold_v2.jsonl` (`62 323` octets), `.env` (`2 309` octets).

---

## 4. Vérifications Post-Nettoyage

### FraudLens
- **Conteneurs (`Up 7 hours`) :** `fraudlens-api` (`healthy`), `fraudlens-auth` (`healthy`), `fraudlens-ui` (`healthy`), `fraudlens-postgres` (`healthy`), `fraudlens-airflow-postgres` (`healthy`), `fraudlens-airflow-scheduler` (`healthy`), `fraudlens-airflow-webserver` (`healthy`), `fraudlens-kafka` (`healthy`), `fraudlens-connect` (`healthy`), `fraudlens-grafana` (`healthy`), `fraudlens-caddy`, `fraudlens-cdc-job`, `fraudlens-scoring`.
- **Volumes (`7`) :** `fraudlens_airflow_ivy_cache`, `fraudlens_airflow_logs`, `fraudlens_airflow_pg_data`, `fraudlens_grafana_data`, `fraudlens_kafka_data`, `fraudlens_postgres_data`, `fraudlens_runtime_ivy_cache`.

### MaintiDoc AI
- **Conteneurs :** `maintidoc-api` (`healthy`), `maintidoc-telegram-bot` (`healthy`), `maintidoc-postgres` (`Up`).
- **Volumes (`7`) :** `maintidoc_pgvector_data`, `maintidoc_logs`, `maintidoc_hf_cache`, `maintidoc_pg_data`, `maintidoc_minio_data`, `maintidoc_qdrant_data`, `maintidoc_logs_phase12_2d`.
- **Ollama (`ollama list`) :** `qwen2.5:3b-maintidoc-ft`, `qwen2.5:3b`, `qwen2.5vl:3b`, `qwen2.5vl:7b`.
- **Docker / WSL2 :** `docker info` code `0` ; `wsl --status` (`docker-desktop`, version `2`).
- **Incidents :** aucun incident détecté.

---

## 5. Diagnostic Ciblé (Espace Libre `2,25 Go < 5 Go`)

L'espace libre sur `C:` étant de **`2,25 Go`** (inférieur au seuil de **`5 Go`** requis pour reprendre la Phase 6C), l'exécution s'arrête ici comme demandé. Pistes ciblées sans risque pour atteindre `>= 5 Go` (soumises à votre autorisation) :

1. **Images Docker obsolètes + compaction à froid de `docker_data.vhdx` :**
   - Anciennes images MaintiDoc arrêtées : `maintidoc-ai:phase12.2` (`10,9 Go`) + `maintidoc-ai:phase13.5` (`2,56 Go`) + `maintidoc-telegram-bot:phase18` (`195 Mo`) = **`~13,65 Go`**.
   - Anciennes images hors FraudLens/MaintiDoc : `pyspark-notebook:spark-4.0.0` (`6,75 Go`), `chatbot_stage-*` (`4,98 Go`), `bde2020/hadoop-*` (`4,10 Go`), `mssql/server:2022-latest` (`2,31 Go`).
   - *Note :* après suppression des images autorisées, un arrêt bref de Docker Desktop suivi d'une compaction (`diskpart` / `Optimize-VHD`) de `docker_data.vhdx` est nécessaire pour restituer cet espace à Windows `C:`.
2. **Autres installateurs/archives non critiques sur `C:` ou dans `Downloads` :** à auditer séparément si vous ne souhaitez pas toucher à Docker.
