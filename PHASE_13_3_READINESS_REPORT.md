# Phase 13.3 — Rapport Final de Préparation (`PHASE_13_3_READINESS_REPORT.md`)

**Date :** 2026-12-22  
**Verdict final :** **`READY WITH CONDITIONS`**

---

## 1. Bilan mesuré

- Dataset enrichi **`maintidoc_train_v2.jsonl`** : **`105`** exemples vérifiés (`+23,5 %` vs pilote `85`), `0` doublon, `0` fuite, `max_jaccard = 0,6154`.
- Quarantaine : `2` exemples (`Q082`, `Q088`). Validation : `23`. Test indépendant : `20`.
- Pipeline RAG, `app/`, `prompts/`, `eval/gold_v2.jsonl` et `qwen2.5:3b` totalement préservés.

## 2. Conditions restantes avant lancement QLoRA (`READY WITH CONDITIONS`)

1. **Corpus mono-document :** `SAN-MAN-001.pdf` (9 pages) est aujourd'hui le seul manuel exploitable (`COMP-SCREW-002.pdf` et `PUMP-CENTRIF-001.pdf` sont des placeholders vides). Pour généraliser à d'autres familles d'équipements, ajouter de vrais manuels industriels avant un entraînement de production.
2. **Infrastructure GPU :** exécuter `training/train_qlora_qwen25.py` uniquement sur serveur GPU CUDA privé (>= 12 Go VRAM, >= 30 Go disque) puis exporter en GGUF vers Ollama (`qwen2.5:3b-maintidoc-ft`).
