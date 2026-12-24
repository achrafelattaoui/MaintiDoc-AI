# Phase 13.2 — Rapport de Préparation au Fine-Tuning (`PHASE_13_2_READINESS_REPORT.md`)

**Date :** 2026-12-22  
**Verdict final :** **`READY WITH CONDITIONS`**

---

## 1. Critères de validation vérifiés

| Critère | Statut | Preuve |
| :--- | :---: | :--- |
| Infrastructure GPU cible identifiée | **OK** | Serveur GPU privé >= 12 Go VRAM / >= 30 Go disque ([PHASE_13_2_GPU_INFRASTRUCTURE_AUDIT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_2_GPU_INFRASTRUCTURE_AUDIT.md)) |
| Compatibilité logicielle verrouillée | **OK** | [requirements-qlora.txt](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/requirements-qlora.txt) & [PHASE_13_2_SOFTWARE_COMPATIBILITY_REPORT.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_13_2_SOFTWARE_COMPATIBILITY_REPORT.md) |
| Environnement isolé & script reproductible prêts | **OK** | [train_qlora_qwen25.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/train_qlora_qwen25.py) (`--dry-run` vérifié, aucun entraînement lancé) |
| Workflow GGUF & Ollama documenté | **OK** | [Modelfile.maintidoc-ft](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/Modelfile.maintidoc-ft) (`qwen2.5:3b-maintidoc-ft`), `qwen2.5:3b` conservé |
| RAG & production intacts | **OK** | Aucune modification du code applicatif, de PostgreSQL ni des modèles |

---

## 2. Conditions explicites avant exécution du Fine-Tuning (`READY WITH CONDITIONS`)

1. **Matériel GPU privé :** exécuter `training/train_qlora_qwen25.py` sur un serveur GPU CUDA privé (>= 12 Go VRAM, >= 30 Go disque libre) ; la machine CPU locale n'est pas apte à l'entraînement.
2. **Dataset pilote (`85` exemples) :** l'entraînement sur `85` exemples peut servir de test technique pilote, mais l'amélioration métier durable nécessitera d'étendre le corpus avec de vrais manuels industriels.
