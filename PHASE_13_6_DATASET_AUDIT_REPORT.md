# PHASE 13.6 — Rapport d'Audit du Dataset Existant

**Date :** 2026-12-23  
**Statut :** Audit lecture seule (aucun fichier dataset modifié)

## 1. Inventaire des fichiers JSONL

| Fichier | Lignes | Clés / Format | Rôle |
|---|---:|---|---|
| `maintidoc_train_v2.jsonl` | **105** | `messages` (`system`, `user`, `assistant`) | Entraînement ChatML v2 |
| `maintidoc_validation.jsonl` | **23** | `messages` (`system`, `user`, `assistant`) | Validation ChatML |
| `maintidoc_quarantine.jsonl` | **2** | Schéma `gold_v2` (`annotation_status`) | Exemples en quarantaine |
| `maintidoc_dataset_metadata.jsonl` | **108** | Métadonnées (`train: 85`, `validation: 23`) | Traçabilité v1 |
| `eval/gold_v2.jsonl` | **115** | `train: 72`, `val: 23`, `test: 20` | Évaluation gelée (`test` intact) |

## 2. Structure ChatML et cohérence

- **Rôles :** `('system', 'user', 'assistant')` présents sur **105/105** exemples de `maintidoc_train_v2.jsonl` et **23/23** exemples de `maintidoc_validation.jsonl`.
- **Prompt système :** **1** seul prompt système unique et cohérent dans `train_v2` et `validation`.
- **Bloc `<retrieved_evidence>` :** présent sur **105/105** exemples de `train_v2`.
- **Réponses vides :** **0** (`min=13`, `moyenne=135,8`, `max=345` caractères).

## 3. Constats principaux

1. `maintidoc_train_v2.jsonl` est techniquement sain et fondé sur `SAN-MAN-001.pdf`.
2. `maintidoc_dataset_metadata.jsonl` ne couvre que les **108** exemples de `v1` (`85` train + `23` val) ; les **20** exemples ajoutés dans `v2` n'y sont pas encore référencés.
3. Aucun fichier `v3` synthétique n'a été généré afin de respecter l'interdiction d'inflation artificielle sans nouvelles sources techniques réelles.
