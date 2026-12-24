# Phase 13.0 — Rapport de Préparation au Fine-Tuning (`PHASE_13_0_READINESS_REPORT.md`)

**Date :** 2026-12-22  
**Verdict final :** **`NOT READY`** *(prêt sur le plan architectural, mais bloqué sur les prérequis matériels locaux et le volume du dataset d'entraînement)*

---

## 1. Synthèse des vérifications

| Critère Phase 13.0 | Statut | Détail |
| :--- | :---: | :--- |
| Modèle de base & appels FastAPI identifiés | **OK** | `qwen2.5:3b` (`Q4_K_M`, `OllamaClient`, `prompts/answer_v1.yaml`) — [PHASE_13_0_MODEL_ARCHITECTURE_AUDIT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_0_MODEL_ARCHITECTURE_AUDIT.md) |
| Benchmark baseline reproductible | **OK** | Modèle seul (`F1 0,1809`, `8,9 s`) vs RAG (`val` `F1 0,3231`, `Faithfulness 0,6373`) — [PHASE_13_0_BASELINE_BENCHMARK_REPORT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_0_BASELINE_BENCHMARK_REPORT.md) |
| Audit dataset (`eval/gold_v2.jsonl`) | **INSUFFISANT** | Seulement **`70`** exemples `train` vérifiés (objectif >= 300–500) — [PHASE_13_0_DATASET_AUDIT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_0_DATASET_AUDIT.md) |
| Capacité matérielle locale | **BLOQUANT** | `cuda_available: False`, `5,67 Go` disque libre, `4,23 Go` RAM libre, `peft`/`trl`/`bitsandbytes` absents — [PHASE_13_0_HARDWARE_CAPACITY_REPORT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_0_HARDWARE_CAPACITY_REPORT.md) |
| Stratégie QLoRA & préservation RAG | **OK** | Hyperparamètres QLoRA 4-bit définis, export GGUF sous tag séparé, RAG intact — [PHASE_13_0_FINE_TUNING_STRATEGY.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_0_FINE_TUNING_STRATEGY.md) |

---

## 2. Risques identifiés & Préservation de MaintiDoc

- **Risques :** surapprentissage et oubli catastrophique sur 70 exemples ; saturation disque/RAM en cas d'essai local.
- **Préservation confirmée :** aucune modification apportée au RAG, `BGE-M3`, `CLIP`, PostgreSQL, `BGE-Reranker-v2-m3`, `LangGraph`, API, JWT/RBAC, frontend ou `qwen2.5:3b`.
- **Tests existants :** `146 passed, 0 failed` (`pytest -m "not integration"`, Phase 12.2) et `ruff` sans erreur.

---

## 3. Proposition pour la Phase 13.1

Lancer **Phase 13.1 — Constitution et validation du dataset ChatML final** :
1. Indexer et annoter les manuels complémentaires déjà présents dans `data/raw/` (`COMP-SCREW-002.pdf`, `PUMP-CENTRIF-001.pdf`) pour dépasser **300 exemples ChatML vérifiés** en `train` (avec preuves `<retrieved_evidence>`, cas négatifs d'abstention, clarifications et anti-prompt-injection).
2. Conserver `split=test` (`20` scénarios) strictement isolé.
3. Préparer un environnement GPU CUDA externe (>= 12 Go VRAM, >= 30 Go disque libre) avant d'exécuter l'entraînement QLoRA.
