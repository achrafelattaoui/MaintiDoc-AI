# Phase 13.4 — Audit Final du Dataset v2 (`PHASE_13_4_DATASET_V2_FINAL_AUDIT.md`)

**Date :** 2026-12-22

---

## 1. Localisation & Effectifs vérifiés

| Fichier | Présence | Effectif | Statut |
| :--- | :---: | :---: | :--- |
| [maintidoc_train_v2.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_train_v2.jsonl) *(racine)* | `True` *(note : absent sous `training/`)* | **105** | Valide JSONL, ChatML `[system, user, assistant]` |
| [maintidoc_validation.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_validation.jsonl) | `True` | **23** | Indépendant |
| [maintidoc_quarantine.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/maintidoc_quarantine.jsonl) | `True` | **2** | Isolé (`Q082`, `Q088`) |
| `eval/gold_v2.jsonl` (`split=test`) | `True` | **20** | Gelé et indépendant |

---

## 2. Contrôles mesurés

- **Doublons dans `maintidoc_train_v2.jsonl` :** `0` (`len == len(set) == 105`).
- **Fuites `v2` <-> `validation` :** `0`.
- **Fuites `v2` <-> `test` :** `0`.
- **Longueurs en caractères (`messages`) :** min `955`, moyenne `1 783,4`, max `3 912` caractères *(soit une estimation de ~`250` à `~1 100` tokens, compatible avec `max_seq_length=2048` sans troncature)*.
- **Traçabilité :** 105 fiches correspondantes dans `maintidoc_dataset_metadata_v2.jsonl`.
