# 16 — Scripts CLI & Outils de Développement / Maintenance

## A. Objectif de cette partie
Fournir des outils en ligne de commande (Python et PowerShell) pour ingérer et auditer le corpus documentaire, interroger l'agent en CLI (avec support HITL), comparer les performances entre modèles ou contre l'ancien système, et sauvegarder/restaurer PostgreSQL en toute sécurité.

## B. Fonctionnement détaillé
1. **Interaction & Ingestion CLI** :
   - `scripts/ask.py` : lance l'agent LangGraph depuis le terminal (`build_agent@L23`), gère l'approbation humaine interactive (`handle_human_approval@L71`) et affiche les résultats (`display_agent_output@L138`).
   - `scripts/check_corpus.py` : audite les PDF avant ingestion (`validate_corpus@L38`).
   - `scripts/ingest_corpus.py` : ingère les documents et embeddings dans PostgreSQL (`ingest_document@L68`, `load_legacy_precomputed_embeddings@L24`).
2. **Benchmark & Comparaison** :
   - `scripts/benchmark_models.py` : exécute des tests de latence/réponse entre modèles (`run_test@L12`).
   - `scripts/compare_with_legacy.py` : compare le nouveau pipeline RAG hybride avec l'ancien retriever (`LegacyRetriever@L73`, `run_comparison@L183`).
3. **Démonstration & Exploitation Windows** :
   - `scripts/record_demo.py` (`record_demo_data@L24`) et `scripts/reset_demo.py` (`main@L15`).
   - `scripts/backup_postgres.ps1` et `scripts/restore_postgres.ps1` : sauvegarde et restauration PostgreSQL.
   - `scripts/check_all.ps1` : script PowerShell de vérification globale (lint/tests).

## C. Étapes d'exécution typiques
- **Vérification corpus + ingestion** : `python scripts/check_corpus.py` puis `python scripts/ingest_corpus.py`.
- **Question rapide en CLI** : `python scripts/ask.py`.
- **Sauvegarde DB avant maintenance** : `.\scripts\backup_postgres.ps1`.
- **Contrôle qualité code** : `.\scripts\check_all.ps1`.

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `scripts/ask.py` | Client CLI interactif de l'agent LangGraph + approbation HITL |
| `scripts/check_corpus.py` | Validation des fichiers PDF du corpus |
| `scripts/ingest_corpus.py` | Ingestion complète PDF + BGE-M3 + CLIP dans PostgreSQL |
| `scripts/benchmark_models.py` | Benchmark comparatif des modèles Ollama |
| `scripts/compare_with_legacy.py` | Comparaison nouveau RAG vs retriever legacy |
| `scripts/record_demo.py` | Enregistrement de données de démonstration |
| `scripts/reset_demo.py` | Réinitialisation contrôlée des données de démo |
| `scripts/backup_postgres.ps1` | Sauvegarde PostgreSQL (`pg_dump`) |
| `scripts/restore_postgres.ps1` | Restauration PostgreSQL |
| `scripts/check_all.ps1` | Exécution groupée des vérifications (Ruff, Pytest) |

## E. Classes et fonctions importantes
- `scripts/ask.py` : `build_agent@L23`, `handle_human_approval@L71`, `display_agent_output@L138`, `main@L191`.
- `scripts/benchmark_models.py` : `run_test@L12`.
- `scripts/check_corpus.py` : `validate_corpus@L38`, `main@L146`.
- `scripts/compare_with_legacy.py` : `LegacyRetriever@L73`, `run_comparison@L183`, `main@L321`.
- `scripts/ingest_corpus.py` : `load_legacy_precomputed_embeddings@L24`, `ingest_document@L68`, `main@L208`.
- `scripts/record_demo.py` : `record_demo_data@L24`.
- `scripts/reset_demo.py` : `main@L15`.

## F. Relations entre fichiers et communications
- Les scripts Python réutilisent directement les modules internes `app/rag/`, `app/agent/` et `mcp_server/` sans dupliquer la logique métier.
- Les scripts PowerShell interagissent avec le conteneur PostgreSQL (`docker compose exec postgres ...`) et les outils `.venv`.

## G. Technologies utilisées
- **Python 3.11+** (`argparse`, modules `app.*`).
- **PowerShell 5.1** (automatisation Windows).

## H. Tests qui valident cette partie
- Les composants sous-jacents utilisés par ces scripts sont couverts par la suite `pytest -m "not integration"` (`203 passed, 0 failed, 0 skipped`).

## I. Questions probables du professeur (Soutenance)
1. **Comment ingérez-vous un nouveau manuel PDF dans MaintiDoc AI ?**
   On vérifie d'abord le fichier avec `scripts/check_corpus.py`, puis on lance `scripts/ingest_corpus.py`.
2. **Peut-on tester l'agent LangGraph et le workflow HITL sans lancer le serveur web ?**
   Oui, via `scripts/ask.py` qui construit l'agent et gère l'approbation humaine directement dans le terminal.
3. **À quoi sert `scripts/compare_with_legacy.py` ?**
   À démontrer objectivement les gains de pertinence du nouveau RAG hybride (pgvector + FTS + RRF + reranking) par rapport à l'ancienne approche.
4. **Comment mesurez-vous le temps d'inférence des différents modèles Ollama ?**
   À l'aide de `scripts/benchmark_models.py` (`run_test`).
5. **Comment sécurisez-vous les données PostgreSQL avant une mise à jour risquée ?**
   Par un dump horodaté via `scripts/backup_postgres.ps1`.
6. **Pourquoi avoir écrit des scripts `.ps1` en plus des scripts Python ?**
   L'environnement hôte du projet étant Windows, PowerShell 5.1 permet d'orchestrer nativement Docker, PostgreSQL et les vérifications locales (`check_all.ps1`).
7. **Que permet `load_legacy_precomputed_embeddings` dans `ingest_corpus.py` ?**
   De réutiliser des embeddings déjà calculés lors de migrations afin d'éviter un recalcul complet sur CPU.
8. **Les scripts CLI contournent-ils la sécurité en production ?**
   Ce sont des outils d'administration exécutés localement par l'opérateur ; ils ne sont pas exposés sur le réseau HTTP.
9. **Que fait `scripts/check_all.ps1` ?**
   Il centralise les contrôles de qualité (Ruff, tests) pour valider l'état du dépôt avant commit.
10. **Quelle précaution prendre avant d'exécuter `reset_demo.py` ?**
    S'assurer de ne l'exécuter que sur un environnement de démonstration et après sauvegarde si des données doivent être conservées.
