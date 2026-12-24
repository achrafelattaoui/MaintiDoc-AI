# PHASE 13.8A — Confidentialité, Souveraineté et Sécurité

**Date :** 2026-12-23  

## 1. Contraintes de souveraineté vérifiées

- **Inférence 100 % interne via Ollama :** maintenue (`qwen2.5:3b` intact ; futur modèle `qwen2.5:3b-maintidoc-ft` importé localement via `training/Modelfile.maintidoc-ft`).
- **Aucune API LLM externe :** aucun appel à OpenAI, Gemini, Claude ou autre service tiers.
- **Aucun transfert vers un GPU Cloud public :** aucun fichier (`maintidoc_train_v2.jsonl`, `maintidoc_validation.jsonl`, `SAN-MAN-001.pdf`) n'a été envoyé à l'extérieur.
- **Aucun provisionnement / téléchargement :** aucune machine provisionnée, aucun compte créé, aucun poids téléchargé.

## 2. Exigences sécurité applicables lors de l'exécution future

1. **Transfert :** copier uniquement le dossier `training/` + `maintidoc_train_v2.jsonl` + `maintidoc_validation.jsonl` via canal chiffré (`scp`/`sftp`), **sans jamais transférer le split `test`** (`eval/gold_v2.jsonl`) si l'environnement est partagé.
2. **Isolation :** accès restreint (`chmod 700` sur les répertoires de travail et checkpoints), tracking MLflow exclusivement local (`mlruns/`).
3. **Rétention :** rapatrier uniquement l'adaptateur LoRA / GGUF `qwen2.5:3b-maintidoc-ft` vers le poste MaintiDoc, puis purger les copies temporaires si le serveur est partagé.
