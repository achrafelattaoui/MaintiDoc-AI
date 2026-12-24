# PHASE 13.11 — Rapport de Préparation et Validation du Notebook Colab (Phase A)

**Date :** 2026-12-23  
**Verdict Phase A :** **`READY WITH CONDITIONS`** *(Notebook prêt et validé ; en attente de votre autorisation explicite avant téléversement de `maintidoc_train_v2.jsonl` + `maintidoc_validation.jsonl` et exécution sur Google Colab.)*

---

## 1. Fichiers créés et modifiés

- **Créé :** [MAINTIDOC_QLORA_COLAB.ipynb](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/MAINTIDOC_QLORA_COLAB.ipynb) (`12 673` octets, `8` cellules, `nbformat 4.5`)
- **Créé :** `scratch/build_colab_nb.py` (script utilitaire de génération/validation)
- **Créé :** `PHASE_13_11_COLAB_NOTEBOOK_REPORT.md`
- **Fichiers modifiés :** **Aucun** (`app/`, `mcp_server/`, `prompts/`, `Dockerfile`, `docker-compose.yml`, PostgreSQL, Ollama `qwen2.5:3b` et tous les datasets sont intacts).

---

## 2. Audit préalable & Confidentialité (Phase B)

| Contrôle | Résultat | Preuve |
|---|---|---|
| Client LLM dans [llm.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/llm.py#L79) | **PASS** | `self._model_name = model_name or settings.OLLAMA_MODEL` (bascule directe via `OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`) |
| `maintidoc_train_v2.jsonl` | **PASS** | `105` lignes, `0` secret détecté, `0` email |
| `maintidoc_validation.jsonl` | **PASS** | `23` lignes, `0` secret détecté, `0` email |
| `eval/gold_v2.jsonl` (`test`: `20`), `SAN-MAN-001.pdf`, PostgreSQL | **PRÉSERVÉS** | Exclus du transfert Colab |

---

## 3. Fonctionnalités implémentées dans `MAINTIDOC_QLORA_COLAB.ipynb`

1. Détection GPU NVIDIA (`nvidia-smi`, `torch.cuda.is_available()`, VRAM >= 12 Go, BF16, espace disque).
2. Installation des dépendances QLoRA verrouillées (`transformers<5.0`, `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`, `sentencepiece`).
3. Téléversement et validation stricte ChatML (`system`, `user`, `assistant`) de `maintidoc_train_v2.jsonl` (`105`) et `maintidoc_validation.jsonl` (`23`).
4. Adaptation dynamique du `batch_size` / `gradient_accumulation_steps` selon la VRAM détectée (`>= 22 Go` -> `2 x 8`, sinon `1 x 16`).
5. Chargement `Qwen/Qwen2.5-3B-Instruct` en 4-bit NF4 (`double_quant=True`), `gradient_checkpointing=True`, LoRA `r=16`, `alpha=32`, `dropout=0.05` sur les 7 projections Qwen2.5.
6. Entraînement `SFTTrainer` (`3` epochs max, `EarlyStoppingCallback(patience=3)` sur `val`, reprise automatique depuis `checkpoint-*`, tracking MLflow + `training_metrics.json`).
7. Fusion LoRA + conversion GGUF `Q4_K_M` via `llama.cpp` pour import local Ollama sous `qwen2.5:3b-maintidoc-ft`.

---

## 4. Commandes exécutées et tests réalisés

- Scan confidentialité & audit `app/agent/llm.py` -> `exit code 0`.
- `.venv\Scripts\python.exe scratch\build_colab_nb.py` -> `OK: training\MAINTIDOC_QLORA_COLAB.ipynb (12673 bytes, 8 cells, syntax valid)` (`json.loads` + `ast.parse` sur toutes les cellules Python).

## 5. Prochaine étape (en attente de votre autorisation)

1. Votre autorisation explicite pour téléverser `maintidoc_train_v2.jsonl` et `maintidoc_validation.jsonl` dans Google Colab et lancer le notebook `training/MAINTIDOC_QLORA_COLAB.ipynb` (Phase B/C).
