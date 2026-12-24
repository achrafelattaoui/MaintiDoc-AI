# PHASE 13.4 — Validation Confidentialité, Souveraineté et Sécurité

**Date :** 2026-12-22  

## 1. Souveraineté de l'inférence (100 % interne via Ollama)

- **Pipeline de production (`app/`, `mcp_server/`, `prompts/`) :** intact, aucune modification effectuée durant la Phase 13.4.
- **Modèle Ollama de secours :** `qwen2.5:3b` conservé intact.
- **Aucune dépendance LLM externe :** aucun appel à OpenAI, Gemini ou Claude API ajouté ou utilisé.
- **Futur modèle fine-tuné :** prévu pour être exporté en GGUF et importé localement sous Ollama (`qwen2.5:3b-maintidoc-ft` via `training/Modelfile.maintidoc-ft`).

## 2. Souveraineté des données d'entraînement

- **Aucun envoi externe :** aucun dataset (`maintidoc_train_v2.jsonl`, `maintidoc_validation.jsonl`, `eval/gold_v2.jsonl`, `maintidoc_quarantine.jsonl`) n'a été transféré vers un GPU Cloud public ou un service tiers.
- **Aucun téléchargement de poids :** `Qwen/Qwen2.5-3B-Instruct` n'a pas été téléchargé depuis Hugging Face public lors de ce preflight (le cache local contient uniquement `Qwen2.5-0.5B-Instruct` et `Qwen2.5-1.5B-Instruct`).
- **Indépendance des splits :**
  - `Leak_v2_val = 0`
  - `Leak_v2_test = 0`
  - `Duplicates_v2 = 0`
  - Le split `test` (`eval/gold_v2.jsonl`, 20 exemples) et le split `validation` (`maintidoc_validation.jsonl`, 23 exemples) restent strictement isolés.

## 3. Sécurité opérationnelle et intégrité du dépôt

- **Environnement de production `.venv` :** non modifié (aucune installation de `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`).
- **Base PostgreSQL MaintiDoc (port 5433) et FraudLens (port 5432) :** intactes, aucune opération effectuée sur les bases de données.
- **Exécution non destructive :** seul `training\train_qlora_qwen25.py --dry-run` a été exécuté (`exit code 0`), sans lancement d'entraînement.

## 4. Points d'attention pour le futur entraînement sur GPU privé

1. Effectuer l'entraînement exclusivement sur un GPU privé sous contrôle de l'organisation.
2. Passer explicitement `--train-file maintidoc_train_v2.jsonl` (ou mettre à jour le défaut dans `training/train_qlora_qwen25.py`, qui pointe encore vers `maintidoc_train.jsonl`).
3. Conserver MLflow en tracking local uniquement, sans télémétrie ni envoi vers un serveur externe.
