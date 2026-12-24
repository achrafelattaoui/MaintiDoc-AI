# PHASE 13.9 — Schéma d'Architecture du Pipeline Fine-Tuning

**Date :** 2026-12-23  

```mermaid
flowchart TD
    A["1. Constitution dataset v2<br/>105 train / 23 val / 20 test gelés<br/>[RÉALISÉ & VALIDÉ]"] --> B["2. Tokenisation ChatML<br/>system + user + retrieved_evidence + assistant<br/>max_seq_length=2048<br/>[PRÉPARÉ — dry-run OK]"]
    B --> C["3. Chargement Qwen2.5-3B-Instruct<br/>AutoTokenizer + AutoModelForCausalLM<br/>[PRÉPARÉ — non téléchargé]"]
    C --> D["4. Quantification 4-bit NF4<br/>BitsAndBytesConfig double_quant<br/>[PRÉPARÉ — requiert GPU CUDA]"]
    D --> E["5. Entraînement QLoRA<br/>LoRA r=16, alpha=32, lr=1e-4, 3 epochs<br/>[NON EXÉCUTÉ — blocage GPU]"]
    E --> F["6. Évaluation sur validation<br/>23 exemples + EarlyStopping + MLflow<br/>[NON EXÉCUTÉ]"]
    F --> G["7. Fusion LoRA + Export GGUF Q4_K_M<br/>[NON EXÉCUTÉ]"]
    G --> H["8. Import Ollama<br/>ollama create qwen2.5:3b-maintidoc-ft<br/>[PRÉPARÉ via Modelfile.maintidoc-ft]"]
    H --> I["9. Préservation modèle de base<br/>qwen2.5:3b conservé en secours<br/>[GARANTI]"]
    H --> J["10. Intégration pipeline RAG<br/>FastAPI + pgvector + LangGraph + Ollama<br/>[PRÊT — RAG prod intact]"]
```

## Légende d'avancement

- **Réalisé & validé :** Étape 1 (`maintidoc_train_v2.jsonl`, `maintidoc_validation.jsonl`, `eval/gold_v2.jsonl` gelé), Étape 9 (`qwen2.5:3b` intact), Étape 10 (infrastructure RAG + Docker `2,56 Go` validée).
- **Préparé & vérifié (`--dry-run`) :** Étapes 2, 3, 4, 8 (`train_qlora_qwen25_v2.py`, `requirements-qlora.txt`, `Modelfile.maintidoc-ft`).
- **Non exécuté (attente GPU NVIDIA CUDA privé) :** Étapes 5, 6, 7.
