# Phase 13.0 — Benchmark Baseline de `Qwen2.5:3B` (`PHASE_13_0_BASELINE_BENCHMARK_REPORT.md`)

**Date :** 2026-12-22  
**Principe :** Séparation stricte entre modèle seul, pipeline RAG sur `val` et référence `test` indépendante (non réutilisée pour le tuning).

---

## 1. Modèle seul (`qwen2.5:3b` sans contexte RAG) sur échantillon `val` (`n=5`) *(Mesuré — `task-5108`)*

| Métrique | Valeur mesurée | Observation |
| :--- | :---: | :--- |
| **Token F1 moyen** | **`0,1809`** | Chute à `0,0417` (`Q017`) et `0,1176` (`Q011`) faute de connaissance du manuel `SAN-MAN-001`. |
| **Answer Relevance moyenne** | `0,7143` | Réponses génériques pertinentes en surface, mais non ancrées. |
| **Latence moyenne (CPU)** | `8 874,7 ms` (`8,9 s`) | Sans contexte RAG injecté. |
| **Citations / Faithfulness** | `0 %` / Non applicable | Aucune preuve documentaire citable sans retrieval. |

---

## 2. Pipeline RAG complet (`MaintiDoc RAG + qwen2.5:3b`) *(Mesuré)*

| Indicateur | `val` Phase 7 (`n=23`, post-stabilisation) | `test` Phase 6 (`n=19`, baseline gelée) |
| :--- | :---: | :---: |
| **Token F1 moyen (`answered`)** | **`0,3231`** | `0,2358` *(Exact Match : `0,0`)* |
| **Answer Relevance moyenne** | **`0,6574`** | `0,4477` |
| **Faithfulness moyenne** | **`0,6373`** | `0,3627` |
| **Hallucination rate** | **`4,35 %`** | `15,79 %` |
| **Behavior match rate** | **`86,96 %`** | `57,89 %` |
| **Abstention accuracy** | **`66,67 %`** (`2/3`) | `25,00 %` (`1/4`) |
| **False answer rate (unanswerable)** | **`33,33 %`** (`1/3`) | `75,00 %` (`3/4`) |
| **Citation coverage / validity** | **`100,00 % / 100,00 %`** | `33,33 % / 33,33 %` |
| **Latence moyenne / médiane** | `38,1 s` / `37,0 s` *(RSS `2 580 Mo`)* | `110,3 s` / `39,2 s` *(froid `59,4 s`, RSS `3 363,6 Mo`)* |

---

## 3. Enseignements pour le Fine-Tuning

1. **Le RAG est indispensable :** `Token F1` passe de `0,1809` (modèle seul) à `0,3231` (RAG + garde-fous). Le fine-tuning ne doit pas viser la mémorisation du manuel, mais **l'ancrage strict dans `<retrieved_evidence>`**, le format JSON et l'abstention.
2. **Le goulot de latence est l'inférence CPU (`~35 s` avec prompt complet)**, non le retrieval (`~1,2 s`).
