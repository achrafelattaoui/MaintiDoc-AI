# PHASE 13.7 — Rapport Confidentialité et Sécurité

**Date :** 2026-12-23  

## 1. Contrôles de souveraineté et non-modification

- **Aucun envoi externe :** aucun document industriel (`SAN-MAN-001.pdf`), dataset (`maintidoc_train_v2.jsonl`, `maintidoc_validation.jsonl`, `eval/gold_v2.jsonl`), checkpoint ou poids n'a été transféré vers un GPU Cloud public.
- **Aucune API LLM externe :** aucun appel à OpenAI, Gemini ou Claude n'est configuré ou utilisé ; l'architecture reste 100 % interne via Ollama (`qwen2.5:3b` intact).
- **Production préservée :** `app/`, `mcp_server/`, `prompts/`, `Dockerfile`, `docker-compose.yml`, `maintidoc-postgres` (`5433`), `fraudlens-*` (`5432`, `8000`) et `.venv` sont strictement intacts.
- **Aucun entraînement lancé :** seuls des audits en lecture seule et `--dry-run` ont été exécutés.

## 2. Exigences de sécurité pour la future Phase 13.8 (GPU privé)

1. Transférer les datasets uniquement via canal chiffré (ex. `scp`/`sftp` ou volume privé interne) vers le serveur GPU privé de l'organisation.
2. Restreindre les permissions des répertoires de checkpoints (`chmod 700 training/outputs`).
3. Conserver le tracking MLflow en local sur le serveur privé (`mlruns/`), sans serveur tiers public.
