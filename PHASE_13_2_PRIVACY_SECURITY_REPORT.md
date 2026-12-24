# Phase 13.2 — Rapport Confidentialité et Sécurité (`PHASE_13_2_PRIVACY_SECURITY_REPORT.md`)

**Date :** 2026-12-22

---

## Contrôles vérifiés

- **Stockage 100 % local :** `maintidoc_train.jsonl`, `maintidoc_validation.jsonl`, `maintidoc_quarantine.jsonl` et `maintidoc_dataset_metadata.jsonl` résident uniquement dans le dépôt local ; aucun script d'upload vers un cloud externe.
- **Zéro secret dans la config d'entraînement :** [train_qlora_qwen25.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25.py) et [requirements-qlora.txt](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/requirements-qlora.txt) ne contiennent aucun token API, mot de passe ou clé HMAC.
- **Souveraineté d'inférence :** aucune dépendance OpenAI, Gemini, Claude ou autre API LLM externe.
- **Isolation :** environnement `training/` séparé du `.venv` de production et du conteneur Docker `maintidoc-ai:phase12.2`.
- **Traçabilité :** MLflow local (`maintidoc-qlora-qwen25-3b`) + seed fixe (`42`) + checkpoints horodatés.
