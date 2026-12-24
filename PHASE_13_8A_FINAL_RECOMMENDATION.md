# PHASE 13.8A — Recommandation Finale d'Infrastructure GPU Privée

**Date :** 2026-12-23  
**Verdict :** **`PRIVATE GPU OPTION IDENTIFIED`**

## 1. Solution technique recommandée

1. **Choix prioritaire : Option A / D (Serveur GPU NVIDIA privé de l'organisation ou de l'établissement)** — ou **Option B (Workstation personnelle équipée d'un GPU NVIDIA >= 16 Go VRAM)** si disponible en interne.
   - **Spécification cible :** GPU NVIDIA `16–24 Go` VRAM, `32 Go` RAM, `40 Go+` SSD/NVMe libre, Linux + CUDA `12.1`/`12.4`, Python `3.11`, environnement isolé `.venv-qlora` (`training/requirements-qlora.txt`).
2. **Solution de repli (Option C) :** serveur GPU dédié privé via SSH sous contrôle exclusif de l'organisation, uniquement si aucune machine interne (A/B/D) n'est accessible.

## 2. Artefacts vérifiés intacts

- `training/requirements-qlora.txt` (`420` octets)
- `training/train_qlora_qwen25_v2.py` (`6 671` octets)
- `training/Modelfile.maintidoc-ft` (`528` octets)
- `maintidoc_train_v2.jsonl` (`205 944` octets, `105` exemples)
- `maintidoc_validation.jsonl` (`47 226` octets, `23` exemples)

## 3. Contraintes et autorisations nécessaires avant la Phase 13.8B / 13.8

1. Confirmer quelle machine privée (Option A, B, C ou D) est mise à disposition (hôte SSH ou poste local).
2. Autoriser l'installation de `.venv-qlora` et le téléchargement local de `Qwen/Qwen2.5-3B-Instruct` sur cette machine privée uniquement.
3. Autoriser explicitement le lancement du premier entraînement pilote QLoRA.
