# PHASE 13.9 — Résultats Baseline Réels et Comparaison Honnête

**Date :** 2026-12-23  
**Source des mesures :** [PHASE_13_0_BASELINE_BENCHMARK_REPORT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_0_BASELINE_BENCHMARK_REPORT.md) et [PHASE_13_5_PERFORMANCE_BENCHMARK.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_5_PERFORMANCE_BENCHMARK.md)

## Tableau comparatif (mesures réelles uniquement)

| Configuration | Token F1 | Answer Relevance | Faithfulness | Hallucination Rate | Abstention Accuracy | Citation Validity | Statut |
|---|---:|---:|---:|---:|---:|---:|---|
| **`qwen2.5:3b` seul (sans RAG)** *(val, n=5)* | `0,1809` | `0,7143` | N/A | N/A | N/A | `0 %` | **Mesuré (Phase 13.0)** |
| **MaintiDoc RAG + `qwen2.5:3b`** *(test, n=19)* | `0,2358` | `0,4477` | `0,3627` | `15,79 %` | `25,00 %` (`1/4`) | `33,33 %` | **Mesuré (Phase 6)** |
| **MaintiDoc RAG + `qwen2.5:3b` stabilisé** *(val, n=23)* | **`0,3231`** | **`0,6574`** | **`0,6373`** | **`4,35 %`** | **`66,67 %`** (`2/3`) | **`100,00 %`** | **Mesuré (Phase 7)** |
| **MaintiDoc RAG + `qwen2.5:3b-maintidoc-ft`** | *Non mesuré* | *Non mesuré* | *Non mesuré* | *Non mesuré* | *Non mesuré* | *Non mesuré* | **NON EXÉCUTÉ (pas de GPU CUDA)** |

## Règle de présentation en soutenance

- **Ne jamais présenter** les gains de la Phase 7 (`Token F1 0,3231`, `Citation Validity 100 %`) comme des résultats du Fine-Tuning : ces gains proviennent du pipeline RAG hybride, des garde-fous LangGraph et de la vérification des preuves.
- Le Fine-Tuning QLoRA vise spécifiquement à renforcer **l'ancrage strict dans `<retrieved_evidence>`**, la précision du refus/abstention et la résistance aux prompt injections, sans remplacer le RAG.
