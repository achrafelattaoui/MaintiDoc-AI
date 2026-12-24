# PHASE 13.5 — Benchmark Avant / Après

**Date :** 2026-12-22  

## Tableau Comparatif

| Indicateur | Avant (`maintidoc-ai:phase12.2`) | Après (`maintidoc-ai:phase13.5`) | Écart |
|---|---:|---:|---|
| **Taille image Docker** | **10,9 Go** | **2,56 Go** | **-8,34 Go (-76,5 %)** |
| **Couche `/install` (dépendances)** | **7,09 Go** | **1,81 Go** | **-5,28 Go (-74,5 %)** |
| **Temps de build complet** | Non mesuré en 12.2 | `726,2 s` (`169,1 s` rebuild runtime) | Reproductible |
| **Temps de démarrage** | `3,2 s` | `8,69 s` *(inclut boucle attente `/health`)* | Opérationnel |
| **RAM au repos** | `111,6 MiB / 15,47 GiB` | **`90,69 MiB / 15,47 GiB`** | **-20,91 MiB (-18,7 %)** |
| **RAM après chargement modèles** | Non mesuré isolément | **`805,4 MiB / 15,47 GiB`** | Sous limite `6G` |
| **CPU au repos** | `0,16 %` | `12,75 %` *(juste au démarrage)* / `0,29 %` *(post-RAG)* | Stable |
| **Latence API (`/health`, `/ready`)** | Non chronométrée en ms | `147,1 ms` (`/health`), `75,86 ms` (`/ready`) | Rapide |
| **Latence RAG à froid (`AL-01`)** | `96,33 s` *(Phase 12.2D)* | **`83,21 s`** | **-13,12 s (-13,6 %)** |
| **Latence RAG à chaud (`AL-01`)** | Non mesurée en 12.2D | **`16,06 s`** | Rapide |
| **Healthcheck (`/health`)** | HTTP `200` | HTTP `200` | Préservé |
| **Readiness (`/ready`)** | HTTP `200` | HTTP `200` (DB up) / **`503`** (DB down) | Validé |
