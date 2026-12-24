# PHASE 13.6 — Rapport Final de Préparation au Fine-Tuning (Readiness)

**Date :** 2026-12-23  
**Verdict final :** **`READY WITH CONDITIONS`**

## 1. Justification du verdict

- **Dataset `maintidoc_train_v2.jsonl` (105) et `maintidoc_validation.jsonl` (23) :** **SAINS** (`0` doublon exact/quasi-doublon, `0` fuite vers `test`, `100 %` ChatML avec `<retrieved_evidence>`, `0` donnée inventée, `test` de 20 scénarios gelé et intact).
- **Conditions restantes avant lancement du Fine-Tuning :**
  1. **Infrastructure GPU privée :** aucun GPU CUDA disponible sur la machine locale actuelle (préflight Phase 13.4). Un serveur GPU privé (>= 12-16 Go VRAM, >= 16 Go RAM libre, >= 25 Go disque libre) est requis.
  2. **Couverture documentaire :** un seul manuel réel (`SAN-MAN-001.pdf`, 9 pages) est disponible ; les fichiers `COMP-SCREW-002.pdf` et `PUMP-CENTRIF-001.pdf` sont des placeholders. L'ajout de vrais manuels industriels est recommandé pour dépasser le stade pilote de 105 exemples.
  3. **Alignement mineur avant run :** passer `--train-file maintidoc_train_v2.jsonl` lors du lancement (le défaut dans `training/train_qlora_qwen25.py` pointe encore vers `maintidoc_train.jsonl`) et compléter `maintidoc_dataset_metadata.jsonl` pour les 20 exemples de `v2`.

## 2. Livrables Phase 13.6

1. `PHASE_13_6_DATASET_AUDIT_REPORT.md`
2. `PHASE_13_6_DATASET_COVERAGE_REPORT.md`
3. `PHASE_13_6_DATA_QUALITY_REPORT.md`
4. `PHASE_13_6_DUPLICATE_AND_LEAKAGE_REPORT.md`
5. `PHASE_13_6_SOURCE_DOCUMENT_GAP_REPORT.md`
6. `PHASE_13_6_PRIVATE_GPU_REQUIREMENTS_REPORT.md`
7. `PHASE_13_6_FINE_TUNING_READINESS_REPORT.md`
