# Phase 13.0 — Audit Technique de l'Architecture Modèle (`PHASE_13_0_MODEL_ARCHITECTURE_AUDIT.md`)

**Date :** 2026-12-22

---

## 1. Modèle Ollama utilisé, configuration et appels FastAPI *(Issues de la configuration & du code réel)*

- **Modèle texte actif (`CPU_DEMO`) :** `qwen2.5:3b` (GGUF `Q4_K_M`, 3.1B paramètres, taille disque `1,93 Go` sur Ollama `127.0.0.1:11434`).
- **Modèles vision configurés :** `qwen2.5vl:3b` (3.8B `Q4_K_M`, `3,20 Go`), `qwen2.5vl:7b` (8.3B `Q4_K_M`, `5,97 Go`, profil `GPU`).
- **Paramètres d'inférence (`app/agent/llm.py` L199-210) :**
  - `format: "json"`, `stream: False`, `keep_alive: "60m"`.
  - `temperature: 0.1`, `num_predict: 180`, `num_ctx: 2048` (texte) ou `4096` (images), `num_thread: _PHYSICAL_CORES`.
  - Appels bornés via `_GPU_SEMAPHORE`, budget max `AGENT_MAX_LLM_CALLS=6` et `AGENT_MAX_AUTO_SECONDS=60.0`.
- **Chaîne d'appel :** `POST /api/ask` -> `MaintiDocAgent.run()` (`app/agent/graph.py`) -> `AgentNodes.build_answer()` (`app/agent/nodes.py`) -> `OllamaClient.generate()`.

---

## 2. Prompt système, règles de génération, refus & citations

- **Prompt système (`prompts/answer_v1.yaml` v1.0.0) :**
  - Délimite `<user_question>`, `<visual_observations>`, `<retrieved_evidence>` et `<maintenance_history>` comme **données brutes non fiables** (anti prompt-injection).
  - Interdit toute invention de fait, identifiant ou conséquence non présente dans les extraits.
  - Exige une sortie JSON stricte : `{"answer": "...", "evidence_ids": ["E1", ...]}`.
- **Mécanismes déterministes de refus & d'abstention (`app/agent/safety.py`, `app/agent/nodes.py`) :**
  - `risk_gate` bloque les opérations actives interdites (failover, modification de zoning, arrêt contrôleur) avant tout appel LLM.
  - `detect_unanswerable_mismatch()` abstient avant LLM lorsque les codes/équipements de la question sont absents des extraits récupérés.
  - `verify_evidence()` rejette toute citation fantôme hors `evidence_pool` et vérifie le soutien lexical (`seuil 0,25`), en propageant `excerpt` et `element_type` dans `CitationItem`.

---

## 3. Compatibilité avec l'écosystème Fine-Tuning (Hugging Face / QLoRA)

- **Architecture cible :** `Qwen/Qwen2.5-3B-Instruct` (architecture `Qwen2ForCausalLM`, format ChatML `<|im_start|>...<|im_end|>`).
- **Compatibilité théorique :** totalement compatible avec `transformers`, `peft` (LoRA/QLoRA sur projections attention + MLP), `trl` (`SFTTrainer`) et `bitsandbytes` (4-bit NF4).
- **État réel dans `.venv` (`task-5088`) :** `transformers==5.22.2` et `torch==2.15.0` (CPU) sont installés ; **`peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets` ne sont pas installés** (`None`).
- **Conversion Ollama :** possible uniquement après entraînement via fusion LoRA -> FP16 -> conversion `llama.cpp` GGUF (`Q4_K_M`) -> `Modelfile` Ollama (`FROM ./qwen2.5-3b-maintidoc.gguf`), en modèle séparé sans écraser `qwen2.5:3b`.
