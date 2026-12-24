# Rapport de Nettoyage Sécurisé du Disque C: et Réparation Docker Desktop

**Date :** 2026-12-24  
**Projet :** MaintiDoc AI (`c:\Users\USER\Downloads\projet_MAINTiDOC`)  
**Verdict :** `PASS`

---

## 1. Résumé Exécutif

Le disque `C:` était saturé (`1,32 Go` / `1,23 GiB` libres sur `510,90 Go`), provoquant l'échec du démarrage de Docker Desktop (`write \\?\C:\Users\USER\AppData\Local\Docker\log\vm\init.log: There is not enough space on the disk.`).

Un audit complet suivi d'un nettoyage ciblé **exclusivement sur des caches reconstructibles et fichiers temporaires anciens (> 1 h)** a permis de récupérer **`+23,98 Go` (`+22,34 GiB`)** d'espace libre sur `C:`, portant l'espace disponible à **`25,30 Go` (`23,57 GiB`)**.

Docker Desktop a redémarré sans erreur (`docker info` code 0), et l'ensemble des composants critiques de MaintiDoc AI (volumes PostgreSQL/Docker, modèles Ollama, GGUF fine-tuné, cache Hugging Face, dataset `eval/gold_v2.jsonl`) ont été vérifiés intacts.

---

## 2. Mesures Avant / Après sur le Disque C:

| Métrique | Avant nettoyage | Après nettoyage | Gain |
|---|---:|---:|---:|
| **Espace libre sur `C:\`** | `1,32 Go` (`1,23 GiB`) | `25,30 Go` (`23,57 GiB`) | **`+23,98 Go` (`+22,34 GiB`)** |
| **Capacité totale `C:\`** | `510,90 Go` | `510,90 Go` | — |
| **Docker Desktop** | Arrêté (`Disk full`) | Opérationnel (`RC=0`) | Restauré |

*(Note : Le lecteur `G:\` disposait de `1,25 Go` (`1,17 GiB`) libres sur `510,90 Go` lors de l'audit et n'a pas été modifié.)*

---

## 3. Détail des Éléments Nettoyés vs Protégés

### A. Caches et fichiers temporaires nettoyés (reconstructibles)

| Cible | Chemin | Taille avant nettoyage | Action |
|---|---|---:|---|
| Cache `uv` | `C:\Users\USER\AppData\Local\uv\cache` | `5,45 GiB` | Supprimé |
| Cache `npm` | `C:\Users\USER\AppData\Local\npm-cache` | `3,16 GiB` | Supprimé |
| Cache `pip` | `C:\Users\USER\AppData\Local\pip\cache` | `3,10 GiB` | Supprimé |
| Temp utilisateur (`> 1 h`) | `C:\Users\USER\AppData\Local\Temp` | `15,19 GiB` | Fichiers non verrouillés de plus d'1 h supprimés |

### B. Éléments protégés et non modifiés

| Cible | Chemin / Identifiant | Taille / État | Statut |
|---|---|---|---|
| Disque virtuel WSL2 Docker | `C:\Users\USER\AppData\Local\Docker\wsl\disk\docker_data.vhdx` | `73,99 Go` | Intact (protégé) |
| Système WSL2 Docker | `C:\Users\USER\AppData\Local\Docker\wsl\main\ext4.vhdx` | `0,09 Go` | Intact (protégé) |
| Cache Hugging Face | `C:\Users\USER\.cache\huggingface` | `13,00 GiB` | Intact (protégé) |
| Modèles Ollama | `C:\Users\USER\.ollama\models` | `12,13 GiB` | Intact (protégé) |
| Corbeille Windows | `RecycleBin` | `4,89 Go` (`505` éléments) | Non vidée (autorisation non requise après gain de `+23,98 Go`) |

---

## 4. Vérifications Post-Nettoyage (Docker, WSL2, Ollama et MaintiDoc AI)

Toutes les vérifications ont été exécutées après le redémarrage de Docker Desktop :

- **Docker Engine (`docker info`) :** `RC=0`, Engine `29.10.1`, contexte `desktop-linux`.
- **Docker Compose (`docker compose config --quiet`) :** `RC=0`.
- **WSL2 (`wsl --status`) :** Distribution par défaut `docker-desktop`, version `2`.
- **Volumes Docker MaintiDoc (`docker volume ls --filter "name=maintidoc"`) :**
  - `maintidoc_logs_phase12_2d`
  - `maintidoc_minio_data`
  - `maintidoc_pg_data`
  - `maintidoc_pgvector_data`
  - `maintidoc_qdrant_data`
- **Modèles Ollama (`ollama list`) :**
  - `qwen2.5:3b-maintidoc-ft` (`1.9 GB`)
  - `qwen2.5vl:3b` (`3.2 GB`)
  - `qwen2.5:3b` (`1.9 GB`)
  - `qwen2.5vl:7b` (`6.0 GB`)
- **Artefacts critiques du dépôt :**
  - `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` : `1 929 911 040` octets (présent)
  - `eval/gold_v2.jsonl` : `62 323` octets (présent)

---

## 5. Recommandations

1. **Corbeille Windows :** `4,89 Go` (`505` éléments) restent récupérables si vous souhaitez vider la Corbeille manuellement ultérieurement.
2. **Suivi du disque `docker_data.vhdx` (`73,99 Go`) :** Si le disque `C:` se remplit à nouveau à long terme, envisager de compacter le VHDX à froid ou de déplacer le stockage des données Docker Desktop depuis les paramètres Docker vers un disque disposant de plus d'espace.
3. **Aucun service applicatif superflu démarré** lors de cette opération de maintenance.
