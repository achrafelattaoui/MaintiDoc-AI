# Phase 13.2 — Plan d'Export GGUF et Intégration Ollama (`PHASE_13_2_OLLAMA_EXPORT_PLAN.md`)

**Date :** 2026-12-22

---

## Workflow futur (100 % interne via Ollama)

1. **Entraînement privé :** exécuter `training/train_qlora_qwen25.py` sur le serveur GPU privé isolé.
2. **Sauvegarde de l'adaptateur :** conserver `final_adapter/` (`adapter_model.safetensors`, `adapter_config.json`).
3. **Fusion des poids :** `AutoPeftModelForCausalLM.from_pretrained(...).merge_and_unload()` vers un dossier FP16 séparé (sans modifier le modèle de base).
4. **Conversion GGUF :** convertir le modèle fusionné en GGUF (`convert_hf_to_gguf.py`) puis quantifier en **`Q4_K_M`** (`llama-quantize`) -> `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf`.
5. **Création du modèle Ollama distinct :**
   ```bash
   ollama create qwen2.5:3b-maintidoc-ft -f training/Modelfile.maintidoc-ft
   ```
6. **Préservation du secours :** `qwen2.5:3b` reste intact et inchangé.
7. **Comparaison contrôlée :** évaluer `qwen2.5:3b` vs `qwen2.5:3b-maintidoc-ft` via le même pipeline RAG sur `val` puis `test` (`eval/run_phase6_final_eval.py`) avant toute activation via `OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`.
