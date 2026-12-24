# Audit Organisationnel Sécurisé du Projet MaintiDoc AI

**Date :** 2026-12-24  
**Mode :** Audit strictement en lecture seule (aucun fichier supprimé, déplacé ou renommé)  
**État Git :** Modifications locales non commitées préservées (`app/`, `telegram_bot/`, `whatsapp_bot/`, `db/migrations/008_*`, `tests/`, `reports/`).

---

## 1. Arborescence Initiale

```text
projet_MAINTiDOC/
├── .github/workflows/ci.yml      # Pipeline CI (Ruff, Pytest, pip-audit)
├── app/                          # Cœur applicatif FastAPI, RAG, LangGraph, Auth, Frontend (88 fichiers)
├── backups/                      # Sauvegardes .env et dumps pg_dump (5 fichiers)
├── data/                         # Documents sources SAN-MAN-001 et images extraites (16 fichiers)
├── db/                           # Migrations SQL 001..008 + rollbacks (10 fichiers)
├── docs/                         # Documentation d'architecture et flux (31 fichiers)
├── eval/                         # Datasets gold.jsonl, gold_v2.jsonl, métriques (63 fichiers)
├── legacy/                       # Ancien prototype + PDF fallback SAN (52 fichiers)
├── logs/                         # Journaux d'audit sécurité
├── mcp_server/                   # Serveur MCP JSON-RPC stdio + sécurité HMAC (6 fichiers)
├── prompts/                      # Prompts système versionnés (4 fichiers)
├── reports/                      # Rapports structurés par phase (28 fichiers)
├── scratch/                      # Scripts temporaires de diagnostic et validation CDP (35 fichiers)
├── scripts/                      # Scripts opérationnels d'ingestion, démo, backup (14 fichiers)
├── telegram_bot/                 # Service Docker Telegram Long Polling (17 fichiers)
├── tests/                        # Suite de tests automatisés Pytest (28 fichiers Python)
├── training/                     # Scripts QLoRA, Modelfile Ollama, outputs GGUF (5 fichiers)
├── whatsapp_bot/                 # Service Docker WhatsApp Cloud API (17 fichiers)
└── [Racine]                      # Dockerfile, docker-compose.yml, pyproject.toml, README.md, 4 rapports .md, 6 datasets .jsonl
```

---

## 2. Fichiers Fonctionnels Importants (`KEEP`)

- **Backend & Sécurité :** [app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py), [app/core/config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py), [app/core/auth.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth.py), [app/core/auth_store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/auth_store.py), [app/core/audit.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/audit.py), [app/core/feedback.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/feedback.py).
- **RAG & Agent LangGraph :** `app/rag/` (`store.py`, `search.py`, `embeddings.py`, `reranker.py`), `app/agent/` (`graph.py`, `nodes.py`, `llm.py`, `prompts.py`, `state.py`, `tools.py`).
- **Frontend :** [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html), `app/static/` (`app.js`, `auth.js`, `feedback.js`, `sources.js`, `audio.js`, `avatar.js`, `style.css`).
- **Canaux & Outils :** `telegram_bot/`, `whatsapp_bot/`, `mcp_server/`, `db/migrations/`, `scripts/` (`ingest_corpus.py`, `ask.py`, `check_corpus.py`, `backup_postgres.ps1`, `restore_postgres.ps1`), `eval/`, `training/`, `prompts/`, `data/`.
- **Racine critique :** `Dockerfile`, `docker-compose.yml`, `pyproject.toml`, `uv.lock`, `.env`, `.env.example`, `.gitignore`, `.dockerignore`, `README.md`.
- **Datasets ChatML à la racine (`KEEP`) :** `maintidoc_train.jsonl`, `maintidoc_train_v2.jsonl`, `maintidoc_validation.jsonl`, `maintidoc_quarantine.jsonl`, `maintidoc_dataset_metadata.jsonl`, `maintidoc_dataset_metadata_v2.jsonl` (utilisés par les tests Phase 13 et les scripts de fine-tuning).
- **Dossier `legacy/` (`KEEP` / `REVIEW`) :** [app/main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L122) référence `legacy/Manuel_Maintenance_SAN_Projet_Integrateur.pdf` en fallback. **Ne pas supprimer.**

---

## 3. Fichiers de Test Encore Utiles (`KEEP_TEST`)

Les **28 fichiers** dans `tests/` (`test_agent.py`, `test_alarm_routing.py`, `test_avatar_ui.py`, `test_check_corpus.py`, `test_evaluation_metrics.py`, `test_gold_v2.py`, `test_hybrid_and_reranker.py`, `test_mcp_security.py`, `test_mcp_tools.py`, `test_phase6_evaluation.py`, `test_phase7_stabilization.py`, `test_phase8_readiness.py`, `test_phase10_sources.py`, `test_phase11_feedback.py`, `test_phase12_1_stabilization.py`, `test_phase12_audio.py`, `test_phase13_1_dataset.py`, `test_phase13_3_dataset.py`, `test_phase17_auth_ui.py`, `test_real_embeddings.py`, `test_security_governance.py`, `test_vector_store.py`, `test_web_auth_phase2.py`, `test_web_auth_phase3_e2e.py`, `tests/telegram/test_telegram_bot.py`, `tests/whatsapp/test_whatsapp_bot.py`) constituent la suite active (`203` tests passés). **Tous à conserver (`KEEP_TEST`).**

---

## 4. Fichiers Potentiellement Inutilisés (`scratch/`)

Aucune référence depuis `app/`, `scripts/`, `tests/` ou `docker-compose.yml` :

| Fichier | Classification | Justification |
|---|---|---|
| `scratch/apply_migration_006.py`, `clean_db_tickets.py`, `test_tsquery.py`, `test_tsv.py`, `test_sc2_5c_6.py`, `test_smart_query.py`, `test_langgraph_interrupt.py`, `test_mcp_standalone.py`, `check_q05_retrieval.py`, `run_e2e_bloc2.py`, `measure_q06_full.py`, `inspect_phase15.py` | **`DELETE_CANDIDATE`** *(ou `ARCHIVE_CANDIDATE`)* | Scripts ponctuels de diagnostic/debug ; migrations et tests désormais intégrés dans `store.py` et `tests/`. |
| `scratch/validate_avatar_cdp.py`, `validate_phase10_cdp.py`, `validate_phase11_cdp.py`, `validate_phase12_cdp.py`, `validate_phase12_1_cdp.py`, `validate_docker_phase12_2.py` | **`ARCHIVE_CANDIDATE`** | Scripts de validation Chrome CDP utilisés lors des phases 9–12 ; utiles comme référence. |
| `scratch/build_chatml_dataset.py`, `build_chatml_dataset_v2.py`, `build_colab_nb.py`, `build_colab_nb_13_11c.py`, `run_phase15_eval.py`, `score_and_export_phase15.py`, `phase15_base_raw.json`, `phase15_ft_raw.json`, `san_chunks_by_page.json`, `san_chunks_export.txt`, `benchmark_asr_phase12.py`, `benchmark_qwen_standalone_val.py`, `run_6_scenarios.py`, `audit_13_11b.py`, `test_fr_speech.wav` | **`ARCHIVE_CANDIDATE`** | Artefacts et générateurs historiques des phases 12–15 (à conserver ou archiver). |

---

## 5. Fichiers Dupliqués ou Mal Placés à la Racine (`ARCHIVE_CANDIDATE`)

Les 4 rapports Markdown suivants se trouvent à la racine alors que tous les autres rapports sont dans `reports/` (et ne sont référencés par aucun code/test/Docker) :
- `AVATAR_INTEGRATION_REPORT.md`
- `AVATAR_VISUAL_VALIDATION_REPORT.md`
- `GLOBAL_AUDIT_PHASES_1_TO_12.md`
- `PROJECT_PHASES_SUMMARY.md`

---

## 6. Risques Associés aux Déplacements ou Suppressions

- **Déplacer `maintidoc_*.jsonl` hors de la racine :** risque de casser les chemins relatifs dans `tests/test_phase13_1_dataset.py` et `tests/test_phase13_3_dataset.py`. **À éviter sans adapter les tests.**
- **Supprimer `legacy/` :** risque de casser le fallback PDF de `app/main.py:122`. **À conserver intact.**
- **Supprimer les rapports historiques :** perte de traçabilité pour la soutenance PFE. **À archiver dans `reports/`, pas supprimer.**

---

## 7. Recommandations d'Organisation (Soumises à Votre Autorisation)

1. **Déplacer les 4 rapports Markdown de la racine** (`AVATAR_*.md`, `GLOBAL_AUDIT_PHASES_1_TO_12.md`, `PROJECT_PHASES_SUMMARY.md`) vers `reports/historical/` (impact nul sur le code, les tests et Docker).
2. **Conserver intact :** `app/`, `mcp_server/`, `telegram_bot/`, `whatsapp_bot/`, `db/`, `prompts/`, `data/`, `eval/`, `scripts/`, `tests/`, `training/`, `legacy/` et les 6 `.jsonl` de la racine.
3. **Optionnel (`scratch/`) :** supprimer uniquement les 12 scripts de diagnostic ponctuels (`test_tsquery.py`, `test_tsv.py`, etc.) si vous l'autorisez explicitement, et laisser les artefacts Phase 13–15 dans `scratch/` (ou `reports/archive/`).

---

## 8. Modifications Réellement Effectuées et Validations

- **Modifications effectuées :** **aucune** (audit 100 % en lecture seule).
- **Validations :** `git status --short` et recherche croisée de références sur `app/`, `scripts/`, `tests/`, `docker-compose.yml` exécutées ; suite complète `pytest -m "not integration"` validée à `203/203` dans l'étape précédente.

**En attente de votre autorisation explicite** pour déplacer les 4 rapports `.md` de la racine vers `reports/historical/` (et, si vous le souhaitez, supprimer les 12 scripts ponctuels de `scratch/`).
