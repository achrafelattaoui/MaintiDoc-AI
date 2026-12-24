# Phase 13.1 — Conception du Dataset ChatML (`PHASE_13_1_DATASET_DESIGN.md`)

**Date :** 2026-12-22

---

## 1. Format conversationnel ChatML (`Qwen2.5-3B-Instruct`)

Chaque ligne de `maintidoc_train.jsonl` et `maintidoc_validation.jsonl` suit strictement la structure :
```json
{
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "<question>\n\n<retrieved_evidence>\nDocument: SAN-MAN-001\nPage: ...\nElement: ...\nEvidence: ...\n</retrieved_evidence>"},
    {"role": "assistant", "content": "<réponse vérifiée et sourcée>"}
  ]
}
```
- **Contextes `<retrieved_evidence>` :** extraits réels issus des `59` chunks indexés de `SAN-MAN-001` dans PostgreSQL (`maintidoc-postgres`).
- **Métadonnées séparées (`maintidoc_dataset_metadata.jsonl`) :** `example_id`, `split`, `source_document`, `source_pages`, `category`, `expected_behavior`, `modality`, `difficulty`, `validation_status`, `reviewer`, `evidence_reference`.

---

## 2. Séparation stricte des données

- **`maintidoc_train.jsonl` (`85` exemples) :** `70` scénarios `train` vérifiés de `eval/gold_v2.jsonl` + `10` cas de prompt injection + `5` cas d'abstention/sécurité/multi-preuves.
- **`maintidoc_validation.jsonl` (`23` exemples) :** scénarios `val` de `eval/gold_v2.jsonl` (données de validation séparées).
- **`maintidoc_quarantine.jsonl` (`2` exemples) :** `Q082` et `Q088` (`needs_human_review` dans `train`), exclus de l'entraînement.
- **`eval/gold_v2.jsonl` `split=test` (`20` exemples) :** conservé intact et gelé comme jeu de test indépendant.
