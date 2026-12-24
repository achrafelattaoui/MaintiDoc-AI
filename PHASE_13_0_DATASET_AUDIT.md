# Phase 13.0 — Audit du Dataset pour le Fine-Tuning (`PHASE_13_0_DATASET_AUDIT.md`)

**Date :** 2026-12-22

---

## 1. Inventaire réel des données disponibles *(Mesuré dans le dépôt)*

- **Dataset de référence actuel (`eval/gold_v2.jsonl`) :**
  - Total : **`115`** scénarios (`train=72`, `val=23`, `test=20`).
  - Statut d'annotation : **`112` `verified`**, **`3` `needs_human_review`**.
  - Doublons exacts : **`0`**.
- **Split `train` exploitable (`annotation_status == "verified"`) : `70` exemples :**
  - Par comportement attendu : `answered=59`, `abstained=8`, `needs_clarification=3`.
  - Par modalité : `text=63`, `image=4`, `text_image=3`.
  - Par catégorie : `table_lookup=12`, `factual=10`, `unanswerable=8`, `technical_code=7`, `component=7`, `visual_diagram=6`, `maintenance_procedure=6`, `alarm_diagnosis=6`, `multi_hop=5`, `ambiguous=3`.
- **Corpus documentaire indexé (`maintidoc-postgres`) :** `1` document (`SAN-MAN-001` v1.1, 9 pages), `59` chunks textuels, `6` images. *(Note : `data/raw/` contient aussi `COMP-SCREW-002.pdf` et `PUMP-CENTRIF-001.pdf`, non encore annotés dans `gold_v2.jsonl`.)*

---

## 2. Diagnostic de suffisance pour un Fine-Tuning

- **Exemples exploitables en `train` :** **`70`** (contre **>= 300 à 500** exemples variés et validés recommandés pour spécialiser un LLM 3B sans surapprentissage ni oubli catastrophique).
- **Exemples rejetés / exclus du `train` :** `2` scénarios `needs_human_review` dans `train` + séparation stricte de `val` (`23`) et `test` (`20`) pour éviter toute fuite de données.
- **Manques principaux :**
  - Trop peu d'exemples d'abstention (`8`) et de clarification (`3`).
  - Absence d'exemples ChatML intégrant explicitement les balises `<retrieved_evidence>` + format JSON `{"answer", "evidence_ids"}` avec cas négatifs d'injection de prompt.
  - Mono-document (`SAN-MAN-001` uniquement).

---

## 3. Format ChatML cible (pour la future Phase 13.1)

Chaque exemple du futur dataset d'entraînement devra inclure le contexte RAG réel dans `user` afin que le modèle apprenne à **ancrer ses réponses et citations dans `<retrieved_evidence>`** (et à s'abstenir quand la preuve manque), sans jamais inventer de connaissances externes :
```json
{
  "messages": [
    {"role": "system", "content": "<prompt système answer_v1>"},
    {"role": "user", "content": "<user_question>...</user_question>\n<retrieved_evidence>...</retrieved_evidence>"},
    {"role": "assistant", "content": "{\"answer\": \"...\", \"evidence_ids\": [\"E1\"]}"}
  ]
}
```
*(Important : ne jamais utiliser automatiquement les réponses brutes générées par Qwen comme vérité terrain sans validation humaine.)*
