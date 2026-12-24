# PHASE 13.11B — Rapport d'Audit de Confidentialité, Validation Notebook et Préflight Colab

**Date :** 2026-12-23  
**Verdict :** **`NOT READY`** *(Audit confidentialité, SHA-256 et notebook validés localement ; session Google Colab authentifiée non encore exécutée pour la vérification GPU/VRAM et le chargement de `Qwen/Qwen2.5-3B-Instruct`.)*

---

## 1. Rapport d'audit de confidentialité (avant transfert)

| Fichier | Taille | Lignes | IPs / WWN | Téléphones / Emails | Secrets / Clés | Équipements / Codes | Risque |
|---|---:|---:|---|---|---|---|---|
| `maintidoc_train_v2.jsonl` | `205 944` o | `105` | `0` / `0` | `0` / `0` | `0` | Codes fictifs `SAN-MAN-001` (`SAN-LAB 2000`, `AL-00..99`, `INC-104..130`, `DIAG-FC-01`) + URL fictive `example.com` | **FAIBLE / AUTORISÉ** |
| `maintidoc_validation.jsonl` | `47 226` o | `23` | `0` / `0` | `0` / `0` | `0` | Codes fictifs `SAN-MAN-001` (`SAN-LAB`, `AL-01..04`, `INC-104..130`, `DIAG-FC-01`) | **FAIBLE / AUTORISÉ** |

- **Conclusion confidentialité :** Aucune donnée personnelle, adresse IP, mot de passe, secret, contrat ou donnée industrielle confidentielle réelle n'est présent. Les deux fichiers sont autorisables au transfert vers Google Colab.
- **Fichiers exclus (non transférés) :** `SAN-MAN-001.pdf`, `eval/gold_v2.jsonl` (`test`: `20`), PostgreSQL, `.env`, Docker, `app/`.

---

## 2. Empreintes SHA-256 de référence (avant transfert)

- **`maintidoc_train_v2.jsonl` (`105` exemples) :**  
  `c8c1b8aae056a57ec98f4bcb5c64eb944ad023e3f14c6a73caee0aa991481968`
- **`maintidoc_validation.jsonl` (`23` exemples) :**  
  `fb062e75f7fc2d824ac6409120f6f6f6a898412a9ecfb4e760708ca73125dd4f`

*(À vérifier dans Colab après upload via `sha256sum /content/maintidoc_train_v2.jsonl /content/maintidoc_validation.jsonl`.)*

---

## 3. Rapport de validation du notebook (`training/MAINTIDOC_QLORA_COLAB.ipynb`)

Contrôles vérifiés (`All_pass: True`) :
- `nbformat == 4`, `8` cellules, syntaxe Python valide (`ast.parse`).
- Référence exacte à `maintidoc_train_v2.jsonl` (`105`) et `maintidoc_validation.jsonl` (`23`), sans référence code à `gold_v2.jsonl`.
- Quantification `nf4` + `bnb_4bit_use_double_quant=True`.
- LoRA `r=16`, `lora_alpha=32`, `lora_dropout=0.05`.
- Gestion dynamique du `batch_size` / `gradient_accumulation_steps` selon la VRAM.
- `gradient_checkpointing=True`, `EarlyStoppingCallback(patience=3)`, reprise `resume_from_checkpoint` et sauvegarde `training_metrics.json`.

---

## 4. État Colab (Transfert, GPU/VRAM, Chargement modèle)

- **Transfert effectif dans Colab :** **Non exécuté depuis ce terminal** (Google Colab nécessite une session Google authentifiée dans votre navigateur).
- **Rapport GPU / VRAM Colab & Chargement `Qwen/Qwen2.5-3B-Instruct` :** **En attente d'exécution des cellules 1 à 4 dans votre session Colab.**

## 5. Procédure pour passer à `READY FOR TRAINING` (avant Phase C)

1. Ouvrir [MAINTIDOC_QLORA_COLAB.ipynb](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/MAINTIDOC_QLORA_COLAB.ipynb) dans Google Colab avec un runtime GPU (`T4` / `L4` / `A100`).
2. Exécuter **exclusivement les cellules 1 à 4** (audit GPU/VRAM, installation dépendances, upload de `maintidoc_train_v2.jsonl` et `maintidoc_validation.jsonl` avec contrôle `sha256sum`, chargement 4-bit NF4 de `Qwen/Qwen2.5-3B-Instruct`).
3. **Ne pas exécuter la cellule 5 (entraînement)** avant votre autorisation explicite pour la **Phase C**.
