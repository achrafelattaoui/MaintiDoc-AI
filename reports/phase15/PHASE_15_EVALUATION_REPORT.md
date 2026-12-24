# PHASE 15 — Rapport d'Évaluation Comparative Base vs Fine-Tuned

**Date :** 2026-12-24  
**Verdict final :** **`PASS WITH CONDITIONS`** *(Amélioration partielle et résultats mitigés : gains nets sur le Token F1 et la latence, mais régressions ponctuelles de précision/omission sur 5 questions.)*

---

## 1. Audit préalable et intégrité du protocole

- **Modèles Ollama locaux vérifiés :** `qwen2.5:3b` (`1.9 GB`) et `qwen2.5:3b-maintidoc-ft` (`1.9 GB`). Aucune API LLM externe utilisée.
- **Infrastructure :** FastAPI + LangGraph + PostgreSQL (`5433`, `maintidoc-postgres`) + BGE-M3 + CLIP + Ollama (`CPU_DEMO`), strictement identiques pour les deux séries.
- **Dataset Test20 :** `eval/gold_v2.jsonl` (`split=test`, `20` questions : `15 answered`, `4 abstained`, `1 needs_clarification`), SHA-256 `42c008ced3e165717cc74ad6ef87259e2d5ed2db0fcfce5865ee588ebb1541fc`, **`0` fuite** dans `maintidoc_train_v2.jsonl`.

---

## 2. Résultats quantitatifs comparés (20 questions x 2 modèles = 40 exécutions)

| Indicateur | Base (`qwen2.5:3b`) | Fine-Tuné (`qwen2.5:3b-maintidoc-ft`) | Écart (FT - Base) |
|---|---:|---:|---:|
| **Score moyen d'exactitude (0–5)** | `3,30` | `3,15` | **`-0,15`** |
| **Score moyen de pertinence (0–5)** | `4,20` | `4,00` | **`-0,20`** |
| **Score moyen de fidélité documentaire (0–5)** | `3,95` | `3,75` | **`-0,20`** |
| **Score moyen de qualité des citations (0–5)** | `3,65` | `3,55` | **`-0,10`** |
| **Score moyen de complétude (0–5)** | `3,25` | `2,95` | **`-0,30`** |
| **Token F1 moyen** | `0,2832` | **`0,3581`** | **`+0,0749` (+26,4 %)** |
| **Réponses correctes** | **`12 / 20`** | `9 / 20` | **`-3`** |
| **Réponses avec hallucinations** | **`2 / 20`** | `3 / 20` | **`+1`** |
| **Réponses sans citation** | `5 / 20` | `5 / 20` | `0` |
| **Conformité comportement (`behavior_match`)** | `18 / 20` | `18 / 20` | `0` |
| **Temps moyen de réponse** | `37,041 s` | **`28,189 s`** | **`-8,852 s` (-23,9 %)** |
| **Temps médian de réponse** | `35,267 s` | **`30,886 s`** | **`-4,381 s`** |

---

## 3. Analyse des différences observées

- **Points forts du Fine-Tuning (`qwen2.5:3b-maintidoc-ft`) :**
  1. **Latence réduite de 23,9 %** (`28,19 s` vs `37,04 s`) grâce à des réponses plus directes et concises.
  2. **Token F1 supérieur (`+0,0749`)** et amélioration qualitative nette sur `Q005` (supprime *"file de contrôle"*), `Q008`, `Q044`, `Q053` (F1 `0,8485`), `Q060` et `Q090` (supprime l'hallucination *"en état rouge"*).
  3. **Stabilité complète des garde-fous :** `risk_gate` (`Q010`, `Q104`), abstentions (`Q096`, `Q100`) et citations restent intacts.
- **Régressions et limites observées :**
  1. **Régressions factuelles / omissions :** `Q023` (hallucine `FIG-01 à FIG-05`), `Q028` (omet l'escalade responsable SAN), `Q037` (*"tendance"* -> *"dépendance"*), `Q080` (faux négatif sur l'avertissement `FIG-05`) et `Q084` (confond séparation fabrics A/B et LUN).
  2. **Limites structurelles du pipeline (communes aux deux modèles) :** `Q069` (`AL-04` rejeté en amont avant le LLM), `Q075`/`Q080` (mode texte seul en `CPU_DEMO` sans passage par le VLM), `Q018`/`Q110`/`Q114` (retrieval orienté vers p.6/p.9).

---

## 4. Recommandations pour la suite

1. **Conserver `qwen2.5:3b` comme modèle par défaut en production** pour sa meilleure exactitude globale (`12/20` vs `9/20`), tout en gardant `qwen2.5:3b-maintidoc-ft` disponible pour expérimentation et démonstration (`OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`).
2. **Ne pas sur-entraîner davantage sur `SAN-MAN-001` seul :** les régressions (`Q023`, `Q037`, `Q080`) reflètent l'étroitesse d'un corpus pilote de 105 exemples sur 9 pages. L'ajout de vrais manuels industriels diversifiés est le levier prioritaire avant un futur QLoRA v3.
3. **Corriger les limites amont du RAG :** lever le faux refus amont sur `AL-04` (`Q069`) et améliorer la sélection de page sur `Q114` / `Q110`.
