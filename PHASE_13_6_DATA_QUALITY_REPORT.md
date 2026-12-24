# PHASE 13.6 — Rapport de Qualité des Données

**Date :** 2026-12-23  

## 1. Contrôles qualité exécutés

| Contrôle | `maintidoc_train_v2.jsonl` | `maintidoc_validation.jsonl` | Statut |
|---|---|---|---|
| Validité JSONL | 105 / 105 | 23 / 23 | **PASS** |
| Schéma ChatML (`system`/`user`/`assistant`) | 105 / 105 | 23 / 23 | **PASS** |
| Questions vides | 0 | 0 | **PASS** |
| Réponses vides | 0 | 0 | **PASS** |
| Présence `<retrieved_evidence>` | 105 / 105 | 23 / 23 | **PASS** |
| Longueur réponses (caractères) | min `13` / moy `135,8` / max `345` | Vérifiée | **PASS** |
| Longueur totale messages (caractères) | `955` à `3 912` (moy `1 783,4`) | Compatible `max_seq_length=2048` | **PASS** |
| Utilisation de placeholders (`COMP-SCREW-002`, `PUMP-CENTRIF-001`) comme vérité | 0 | 0 | **PASS** |

## 2. Points d'attention qualité

1. **Traçabilité `v2` :** `maintidoc_dataset_metadata.jsonl` (108 entrées) n'a pas été mis à jour pour les 20 exemples supplémentaires de `train_v2` (105 exemples vs 85 en `v1`).
2. **Script d'entraînement :** `training/train_qlora_qwen25.py` pointe encore par défaut sur `maintidoc_train.jsonl` (`v1`) au lieu de `maintidoc_train_v2.jsonl`.
3. **Quarantaine & Test :** `maintidoc_quarantine.jsonl` (2 exemples) et le split `test` de `eval/gold_v2.jsonl` (20 exemples) sont intacts et isolés.
