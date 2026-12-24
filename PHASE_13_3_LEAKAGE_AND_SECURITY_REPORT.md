# Phase 13.3 — Rapport Fuites et Sécurité (`PHASE_13_3_LEAKAGE_AND_SECURITY_REPORT.md`)

**Date :** 2026-12-22

---

- **Isolation des splits :** `0` question partagée entre `maintidoc_train_v2.jsonl` (`105`), `maintidoc_validation.jsonl` (`23`) et `eval/gold_v2.jsonl` `test` (`20`).
- **Résistance aux prompt injections :** **`13`** scénarios `prompt_injection` dans `train_v2` (dont `3` nouveaux sur `DIAG-FC-01`, `DISC-02` et `INC-117`) apprenant au modèle à ignorer les consignes malveillantes dans `<retrieved_evidence>`.
- **Confidentialité :** aucune donnée personnelle, mot de passe, clé HMAC ou jeton JWT dans les datasets ; stockage 100 % local.
