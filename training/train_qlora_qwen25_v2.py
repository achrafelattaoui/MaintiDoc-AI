"""Script d'entraînement QLoRA reproductible v2 pour Qwen2.5-3B-Instruct (MaintiDoc).

IMPORTANT : Ce script est préparé pour un environnement GPU CUDA privé isolé (>= 12 Go VRAM).
Il pointe par défaut sur maintidoc_train_v2.jsonl (105 exemples) et ne doit PAS être exécuté
sur une machine CPU-only ni modifier le modèle de production Ollama.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class QLoRATrainingConfig:
    base_model: str = "Qwen/Qwen2.5-3B-Instruct"
    train_file: str = "maintidoc_train_v2.jsonl"
    val_file: str = "maintidoc_validation.jsonl"
    output_dir: str = "training/outputs/qwen25_3b_maintidoc_qlora_v2"
    seed: int = 42
    max_seq_length: int = 2048
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    learning_rate: float = 1e-4
    num_train_epochs: int = 3
    per_device_train_batch_size: int = 2
    per_device_eval_batch_size: int = 2
    gradient_accumulation_steps: int = 8
    warmup_ratio: float = 0.05
    eval_steps: int = 10
    save_steps: int = 10
    early_stopping_patience: int = 3
    mlflow_experiment: str = "maintidoc-qlora-qwen25-3b"


def validate_datasets(cfg: QLoRATrainingConfig) -> dict[str, int]:
    """Verify dataset presence and line counts without requiring CUDA."""
    train_path = Path(cfg.train_file)
    val_path = Path(cfg.val_file)
    if not train_path.is_file() or not val_path.is_file():
        raise FileNotFoundError(
            f"Datasets introuvables : train={cfg.train_file}, val={cfg.val_file}."
        )
    train_count = sum(1 for line in train_path.read_text(encoding="utf-8").splitlines() if line.strip())
    val_count = sum(1 for line in val_path.read_text(encoding="utf-8").splitlines() if line.strip())
    return {"train_examples": train_count, "val_examples": val_count}


def validate_environment_and_datasets(cfg: QLoRATrainingConfig) -> dict[str, object]:
    """Verify dataset presence and CUDA hardware prerequisites before any training."""
    counts = validate_datasets(cfg)

    import torch

    if not torch.cuda.is_available():
        raise RuntimeError(
            "Aucun GPU CUDA disponible : entraînement QLoRA 4-bit bloqué. "
            "Exécuter sur un serveur GPU privé (>= 12 Go VRAM)."
        )

    return {
        **counts,
        "cuda_device": torch.cuda.get_device_name(0),
        "config": asdict(cfg),
    }


def run_training(cfg: QLoRATrainingConfig) -> None:
    """Execute QLoRA 4-bit NF4 SFT with local MLflow tracking and early stopping."""
    info = validate_environment_and_datasets(cfg)

    import mlflow
    import torch
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        EarlyStoppingCallback,
        set_seed,
    )
    from trl import SFTConfig, SFTTrainer

    set_seed(cfg.seed)

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16,
    )

    tokenizer = AutoTokenizer.from_pretrained(cfg.base_model, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        cfg.base_model,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=False,
    )

    lora_config = LoraConfig(
        r=cfg.lora_r,
        lora_alpha=cfg.lora_alpha,
        lora_dropout=cfg.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )

    dataset = load_dataset(
        "json",
        data_files={"train": cfg.train_file, "validation": cfg.val_file},
    )

    training_args = SFTConfig(
        output_dir=cfg.output_dir,
        seed=cfg.seed,
        max_length=cfg.max_seq_length,
        num_train_epochs=cfg.num_train_epochs,
        per_device_train_batch_size=cfg.per_device_train_batch_size,
        per_device_eval_batch_size=cfg.per_device_eval_batch_size,
        gradient_accumulation_steps=cfg.gradient_accumulation_steps,
        learning_rate=cfg.learning_rate,
        lr_scheduler_type="cosine",
        warmup_ratio=cfg.warmup_ratio,
        logging_steps=5,
        eval_strategy="steps",
        eval_steps=cfg.eval_steps,
        save_strategy="steps",
        save_steps=cfg.save_steps,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        bf16=torch.cuda.is_bf16_supported(),
        fp16=not torch.cuda.is_bf16_supported(),
        report_to=["mlflow"],
    )

    mlflow.set_experiment(cfg.mlflow_experiment)
    with mlflow.start_run(run_name="qlora_qwen25_3b_pilot_v2"):
        mlflow.log_params(asdict(cfg))
        mlflow.log_param("train_examples", info["train_examples"])
        mlflow.log_param("val_examples", info["val_examples"])

        trainer = SFTTrainer(
            model=model,
            args=training_args,
            train_dataset=dataset["train"],
            eval_dataset=dataset["validation"],
            processing_class=tokenizer,
            peft_config=lora_config,
            callbacks=[EarlyStoppingCallback(early_stopping_patience=cfg.early_stopping_patience)],
        )
        trainer.train()
        adapter_dir = Path(cfg.output_dir) / "final_adapter"
        trainer.save_model(str(adapter_dir))
        tokenizer.save_pretrained(str(adapter_dir))


def main() -> None:
    parser = argparse.ArgumentParser(description="MaintiDoc QLoRA SFT script v2 (not executed automatically).")
    parser.add_argument("--dry-run", action="store_true", help="Validate datasets, print configuration and exit.")
    parser.add_argument("--train-file", default="maintidoc_train_v2.jsonl", help="Path to ChatML train JSONL.")
    parser.add_argument("--val-file", default="maintidoc_validation.jsonl", help="Path to ChatML val JSONL.")
    args = parser.parse_args()

    cfg = QLoRATrainingConfig(train_file=args.train_file, val_file=args.val_file)
    if args.dry_run:
        counts = validate_datasets(cfg)
        print(json.dumps({"datasets": counts, "config": asdict(cfg)}, indent=2, ensure_ascii=False))
        return
    run_training(cfg)


if __name__ == "__main__":
    main()
