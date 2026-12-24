# 15 — Fine-Tuning QLoRA (`Qwen2.5-3B-Instruct` -> `qwen2.5:3b-maintidoc-ft`)

## A. Objectif de cette partie
Adapter le modèle de langage local **Qwen2.5-3B-Instruct** au domaine de la maintenance industrielle (style technique, citations strictes, refus d'hallucination) par **QLoRA 4-bit NF4**, puis l'exporter au format **GGUF** pour l'intégrer dans **Ollama** sous le tag distinct `qwen2.5:3b-maintidoc-ft`, tout en conservant `qwen2.5:3b` comme modèle de production / secours.

> **Distinction importante Production vs Expérimental :**
> Le modèle de base `qwen2.5:3b` reste le modèle de production par défaut et de secours. Le modèle `qwen2.5:3b-maintidoc-ft` issu du GGUF local est une variante spécialisée/expérimentale enregistrée séparément dans Ollama.

## B. Fonctionnement détaillé
1. **Configuration QLoRA v2** (`QLoRATrainingConfig` dans `training/train_qlora_qwen25_v2.py@L17-L36`) :
   - Modèle de base : `Qwen/Qwen2.5-3B-Instruct`.
   - Datasets : `maintidoc_train_v2.jsonl` (105 exemples) et `maintidoc_validation.jsonl` (23 exemples) — le jeu de test `Test20` reste exclu et gelé.
   - Hyperparamètres : `max_seq_length=2048`, `lora_r=16`, `lora_alpha=32`, `lora_dropout=0.05`, `learning_rate=1e-4`, `num_train_epochs=3`, `per_device_train_batch_size=2`, `gradient_accumulation_steps=8`, `warmup_ratio=0.05`, `early_stopping_patience=3`, `seed=42`.
   - Suivi : expérience MLflow `maintidoc-qlora-qwen25-3b`.
2. **Garde-fou matériel** (`validate_environment_and_datasets@L52`) :
   - Bloque l'exécution si aucun GPU CUDA (`>= 12 Go VRAM` recommandé) n'est disponible, empêchant tout crash sur machine CPU-only.
3. **Export GGUF & Intégration Ollama** (`training/Modelfile.maintidoc-ft`) :
   - Artefact GGUF présent localement : `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` (**1 929 911 040 octets**).
   - `Modelfile.maintidoc-ft` configure `FROM ./training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf`, `PARAMETER temperature 0.1`, `PARAMETER num_ctx 2048`, et le prompt `SYSTEM` MaintiDoc.
   - Commande d'enregistrement Ollama : `ollama create qwen2.5:3b-maintidoc-ft -f training/Modelfile.maintidoc-ft`.
4. **État du notebook Colab** :
   - `training/MAINTIDOC_QLORA_COLAB.ipynb` est actuellement **absent du disque de travail** (marqué `D` / supprimé dans `git status`), donc son contenu courant est `NON VÉRIFIÉ`.

## C. Étapes d'exécution (Cycle Fine-Tuning -> Ollama)
1. Préparer et valider les splits JSONL ChatML (`train_v2`, `validation`, sans toucher à `Test20`).
2. Exécuter `train_qlora_qwen25_v2.py` sur un environnement GPU CUDA isolé (avec `training/requirements-qlora.txt`).
3. Fusionner les adaptateurs LoRA et quantifier en GGUF `Q4_K_M`.
4. Déposer le fichier `.gguf` dans `training/outputs/` sur le poste local.
5. Créer le tag Ollama distinct `qwen2.5:3b-maintidoc-ft` via `training/Modelfile.maintidoc-ft`.
6. Comparer `qwen2.5:3b` et `qwen2.5:3b-maintidoc-ft` sur le jeu gelé avant toute bascule.

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `training/train_qlora_qwen25_v2.py` | Script principal d'entraînement QLoRA 4-bit NF4 reproductible |
| `training/train_qlora_qwen25.py` | Version précédente du script d'entraînement QLoRA |
| `training/requirements-qlora.txt` | Dépendances GPU isolées (`torch`, `transformers`, `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`) — à ne PAS installer en prod |
| `training/Modelfile.maintidoc-ft` | Définition Ollama pointant vers le GGUF quantifié `Q4_K_M` |
| `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` | Poids GGUF fine-tunés locaux (`1 929 911 040` octets) |
| `training/MAINTIDOC_QLORA_COLAB.ipynb` | Notebook Colab historique — actuellement **absent du disque** (`NON VÉRIFIÉ`) |

## E. Classes et fonctions importantes
- `training/train_qlora_qwen25_v2.py` :
  - `QLoRATrainingConfig@L17` (dataclass des hyperparamètres).
  - `validate_datasets@L39` (vérification sans CUDA du nombre d'exemples).
  - `validate_environment_and_datasets@L52` (vérification CUDA obligatoire).
  - `run_training@L71` (entraînement `SFTTrainer` + `BitsAndBytesConfig` + `LoraConfig` + `EarlyStoppingCallback` + MLflow).

## F. Relations entre fichiers et communications
- `training/` est totalement découplé du runtime `app/` et de `Dockerfile` (qui n'installe pas `requirements-qlora.txt`).
- Le seul pont avec l'application est le fichier GGUF importé dans **Ollama** via `Modelfile.maintidoc-ft`.

## G. Technologies utilisées
- **QLoRA** (quantification 4-bit NF4 via `bitsandbytes` + adaptateurs `PEFT`/`LoRA`).
- **TRL (`SFTTrainer`)** & **Hugging Face Transformers**.
- **GGUF (`Q4_K_M`)** pour inférence CPU/GPU locale dans **Ollama**.
- **MLflow** pour le suivi des pertes d'entraînement et de validation.

## H. Tests qui valident cette partie
- `validate_datasets` permet un contrôle *dry-run* sans GPU.
- Présence vérifiée sur disque du GGUF `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` (`1 929 911 040` octets).

## I. Questions probables du professeur (Soutenance)
1. **Quelle est la différence entre RAG et Fine-Tuning dans MaintiDoc AI ?**
   Le RAG apporte la connaissance factuelle dynamique et les citations exactes des manuels ; le Fine-Tuning QLoRA adapte le comportement du modèle (format de réponse, terminologie industrielle, respect strict des preuves et abstention).
2. **Pourquoi utiliser QLoRA plutôt qu'un Full Fine-Tuning ?**
   Le Full Fine-Tuning d'un modèle 3B nécessite beaucoup plus de VRAM, alors que QLoRA quantifie les poids de base en 4-bit NF4 et n'entraîne que des adaptateurs LoRA (`r=16`, `alpha=32`), tenant dans ~12–22 Go de VRAM.
3. **Que signifient `lora_r=16` et `lora_alpha=32` ?**
   `r` est le rang des matrices d'adaptation bas-rang (compromis capacité/mémoire) et `alpha=32` (facteur d'échelle `alpha/r = 2`) contrôle l'amplitude de la mise à jour LoRA.
4. **Comment évitez-vous le surapprentissage (overfitting) sur un petit dataset de 105 exemples ?**
   Par un split de validation séparé (23 exemples), du `lora_dropout=0.05`, un faible `learning_rate=1e-4` sur 3 époques et `EarlyStoppingCallback` (`patience=3`).
5. **Pourquoi ne pas installer `training/requirements-qlora.txt` dans le Dockerfile de production ?**
   Pour éviter d'alourdir l'image API (optimisée à 2,56 Go) avec PyTorch CUDA et `bitsandbytes`, inutiles puisque l'inférence passe par Ollama.
6. **Pourquoi convertir le modèle fine-tuné en GGUF `Q4_K_M` ?**
   Pour qu'Ollama puisse l'exécuter efficacement en local (CPU ou GPU modeste) avec une empreinte d'environ 1,93 Go.
7. **Pourquoi conserver `qwen2.5:3b` alors que `qwen2.5:3b-maintidoc-ft` existe ?**
   Par sécurité architecturale : `qwen2.5:3b` reste le modèle de secours éprouvé en cas de régression ou de besoin de comparaison A/B.
8. **Comment garantissez-vous la confidentialité des manuels PDF pendant l'entraînement ?**
   Les PDF originaux, le jeu de test gelé (`Test20`), la base PostgreSQL et les secrets `.env` ne sont jamais transférés vers l'environnement d'entraînement.
9. **Que fait `validate_environment_and_datasets` si on lance le script sur un PC sans GPU NVIDIA ?**
   Il lève immédiatement une `RuntimeError` explicite pour bloquer l'entraînement sur CPU.
10. **À quoi sert `PARAMETER temperature 0.1` dans `Modelfile.maintidoc-ft` ?**
    À rendre les réponses techniques quasi déterministes et fidèles au contexte documentaire fourni par le RAG.
