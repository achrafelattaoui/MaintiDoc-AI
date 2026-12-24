# 14 — Tests Automatisés, Évaluation RAG & Qualité Continue

## A. Objectif de cette partie
Garantir la non-régression fonctionnelle et sécuritaire de MaintiDoc AI via une suite de tests Pytest (`tests/`), et mesurer scientifiquement la qualité du retrieval, du reranking et de la génération LLM à l'aide de jeux de référence gelés (`eval/`).

## B. Fonctionnement détaillé
1. **Tests automatisés (`tests/`)** :
   - Couvrent le backend FastAPI, l'authentification/RBAC/CSRF, la validation d'uploads, le serveur MCP et ses jetons HMAC, le module ASR Faster-Whisper, le bot Telegram, le service WhatsApp (file SQLite WAL, signature HMAC, reprise après crash) et les tests UI Phase 17 (`tests/test_phase17_auth_ui.py`).
   - Les tests unitaires s'exécutent sans dépendance externe lourde via `pytest -m "not integration"` (**203 passed, 0 failed, 0 skipped** observés le 2026-12-24).
2. **Évaluation Retrieval & Reranking (`eval/`)** :
   - `eval/gold.jsonl` et `eval/gold_v2.jsonl` constituent les références d'évaluation (dont le jeu de test gelé de 20 questions pour les comparaisons).
   - `eval/validate_gold.py` contrôle l'intégrité structurelle des datasets gold.
   - `eval/metrics.py` et `eval/generation_metrics.py` calculent les métriques de recherche et de génération.
   - `eval/run_retrieval_eval.py`, `eval/audit_reranker.py` et `eval/experiment_reranker.py` évaluent l'apport du retrieval hybride et de BGE-Reranker-v2-m3.
   - `eval/run_evaluation.py`, `eval/run_phase6_final_eval.py`, `eval/run_phase7_validation.py` et `eval/visualize_phase6.py` orchestrent et visualisent les campagnes d'évaluation.
   - `eval/mlflow_tracking.py` enregistre les runs et métriques localement.

## C. Étapes d'exécution (Tests & Évaluation)
1. Activer `.venv` et lancer `pytest -m "not integration"` pour la non-régression rapide.
2. Lancer `ruff check .` (ou via `scripts/check_all.ps1`) pour la qualité statique du code Python.
3. Pour une campagne d'évaluation RAG complète (avec PostgreSQL et Ollama actifs), exécuter les scripts dédiés de `eval/` (`validate_gold.py`, `run_retrieval_eval.py`, `run_evaluation.py`).

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `pyproject.toml` | Configuration Pytest, Ruff et dépendances projet |
| `tests/` | Suite complète de tests unitaires et d'intégration (ex. `tests/test_phase17_auth_ui.py`) |
| `eval/gold.jsonl`, `eval/gold_v2.jsonl` | Datasets de référence pour l'évaluation (dont Test20 gelé) |
| `eval/validate_gold.py` | Validation de schéma des fichiers gold |
| `eval/metrics.py`, `eval/generation_metrics.py` | Métriques retrieval (Recall, MRR, NDCG) et génération |
| `eval/run_retrieval_eval.py`, `eval/run_evaluation.py` | Scripts d'exécution des évaluations RAG |
| `eval/audit_reranker.py`, `eval/experiment_reranker.py` | Audit et expérimentation autour du reranker |
| `eval/run_phase6_final_eval.py`, `eval/run_phase7_validation.py`, `eval/visualize_phase6.py` | Campagnes et visualisations historiques Phases 6–7 |
| `eval/mlflow_tracking.py` | Suivi local des expériences via MLflow |

## E. Classes et fonctions importantes
- Les fichiers `eval/*.py` et `tests/*.py` n'ont pas été inspectés ligne par ligne dans cette passe au-delà de leur inventaire (`NON VÉRIFIÉ` pour les signatures internes exactes non listées dans la Code Map).
- Résultat exécuté vérifié : `pytest -m "not integration"` -> `203 passed, 0 failed, 0 skipped` (`2026-12-24`).

## F. Relations entre fichiers et communications
- `tests/` importe les modules de `app/`, `mcp_server/`, `telegram_bot/` et `whatsapp_bot/` en simulant (mockant) les dépendances réseau/LLM lors des tests unitaires.
- `eval/` interroge le pipeline RAG (`app/rag/`) et trace les résultats avec `mlflow_tracking.py`.
- `scripts/check_all.ps1` automatise l'exécution des contrôles locaux.

## G. Technologies utilisées
- **Pytest** (marqueurs `integration` vs unitaires).
- **Ruff** (linter / formateur Python).
- **MLflow** (suivi local des métriques d'évaluation).
- **JSONL** (datasets `gold.jsonl`, `gold_v2.jsonl`).

## H. Tests qui valident cette partie
- `pytest -m "not integration"` : **203 tests réussis, 0 échec, 0 ignoré** (2026-12-24).

## I. Questions probables du professeur (Soutenance)
1. **Pourquoi séparer les tests unitaires (`not integration`) des tests d'intégration ?**
   Les tests unitaires tournent en quelques secondes sans nécessiter Ollama ni PostgreSQL actif, permettant une validation systématique à chaque modification.
2. **Comment mesurez-vous objectivement la qualité du RAG ?**
   En deux étages : les métriques de retrieval (`eval/metrics.py`) sur `eval/gold.jsonl` / `eval/gold_v2.jsonl`, puis les métriques de génération (`eval/generation_metrics.py`).
3. **Pourquoi le jeu de test de 20 questions (`Test20`) est-il strictement gelé ?**
   Pour garantir l'absence de fuite de données (*data leakage*) lors du fine-tuning QLoRA et permettre une comparaison équitable entre `qwen2.5:3b` et `qwen2.5:3b-maintidoc-ft`.
4. **À quoi sert `eval/validate_gold.py` ?**
   À vérifier l'intégrité structurelle et la cohérence des exemples de référence avant de lancer une évaluation.
5. **Pourquoi utiliser MLflow localement (`eval/mlflow_tracking.py`) ?**
   Pour tracer de façon reproductible les hyperparamètres, scores et versions de pipeline sans envoyer de métriques vers un cloud externe.
6. **Comment testez-vous les cas où le document ne contient pas la réponse ?**
   Les datasets d'évaluation incluent des cas d'abstention et de manque de preuves pour vérifier que le système refuse d'halluciner.
7. **Que vérifie `tests/test_phase17_auth_ui.py` ?**
   La cohérence de l'interface d'authentification web (Login/Logout, gestion des cookies/CSRF dans `index.html` et `auth.js`).
8. **Comment les bots Telegram et WhatsApp sont-ils testés sans appeler les serveurs Meta ou Telegram en CI ?**
   Par des tests unitaires mockant les clients HTTP externes tout en testant réellement la logique HMAC, le rate limiting et la file SQLite WAL.
9. **Quel outil assure la qualité syntaxique et stylistique du code Python ?**
   Ruff, configuré dans `pyproject.toml`.
10. **À quelle fréquence devez-vous exécuter `pytest -m "not integration"` ?**
    Après chaque modification de code, avant tout commit ou démonstration.
