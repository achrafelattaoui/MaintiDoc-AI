# QLoRA Fine-Tuning & Ollama Integration (`MaintiDoc AI`)

## 1. Overview & Architectural Rule

MaintiDoc AI uses **Ollama exclusively** as its LLM inference engine (`OLLAMA_MODEL`). QLoRA fine-tuning was explored solely to improve strict grounding in `<retrieved_evidence>`, abstention behavior, and prompt-injection resistance without replacing the RAG pipeline.

- **Base model:** `Qwen/Qwen2.5-3B-Instruct` (production fallback: `qwen2.5:3b`)
- **Experimental fine-tuned tag:** `qwen2.5:3b-maintidoc-ft` (GGUF `Q4_K_M`)

## 2. Dataset & Split Isolation

- **Train (`maintidoc_train_v2.jsonl`):** 105 ChatML examples (`system`, `user` + `<retrieved_evidence>`, `assistant`), `0` duplicates (`>= 0.85`), `0` leakage into `test`.
- **Validation (`maintidoc_validation.jsonl`):** 23 ChatML examples used for `eval_loss` and early stopping.
- **Frozen Test (`eval/gold_v2.jsonl`, `split == "test"`):** 20 independent scenarios, never used during training.
- **Source limitation:** Grounded on a single 9-page manual (`SAN-MAN-001.pdf`); placeholder PDFs were excluded.

## 3. QLoRA Configuration

- **Quantization:** 4-bit NF4 with double quantization (`BitsAndBytesConfig`), `bf16` compute.
- **LoRA adapters:** `r=16`, `lora_alpha=32`, `lora_dropout=0.05`, targets: `q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj`.
- **Training:** `max_seq_length=2048`, `num_train_epochs=3`, `learning_rate=1e-4` (cosine), `batch_size=1`, `gradient_accumulation_steps=16`, `seed=42`.
- **Export:** Merged FP16 → GGUF `Q4_K_M` (`~1.93 GB`) → imported locally via `ollama create`.

## 4. Phase 15 Comparative Results (`Test20`, `n=20`)

| Metric | Base (`qwen2.5:3b`) | Fine-Tuned (`qwen2.5:3b-maintidoc-ft`) | Delta (FT - Base) |
|---|---:|---:|---:|
| **Accuracy (0–5)** | `3.30` | `3.15` | `-0.15` |
| **Relevance (0–5)** | `4.20` | `4.00` | `-0.20` |
| **Faithfulness (0–5)** | `3.95` | `3.75` | `-0.20` |
| **Citation Quality (0–5)** | `3.65` | `3.55` | `-0.10` |
| **Completeness (0–5)** | `3.25` | `2.95` | `-0.30` |
| **Token F1** | `0.2832` | **`0.3581`** | **`+0.0749`** |
| **Correct Answers** | **`12 / 20`** | `9 / 20` | `-3` |
| **Hallucinations** | **`2 / 20`** | `3 / 20` | `+1` |
| **Mean Latency** | `37.041 s` | **`28.189 s`** | **`-8.852 s` (-23.9%)** |

## 5. Limits & Recommendation

While the fine-tuned model is faster (`-23.9%` latency) and achieves higher lexical Token F1 (`+0.0749`), it exhibits regressions on 5 questions due to the small single-manual training set. **`qwen2.5:3b` remains the recommended default model**, with `qwen2.5:3b-maintidoc-ft` retained as an experimental option (`OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`).
