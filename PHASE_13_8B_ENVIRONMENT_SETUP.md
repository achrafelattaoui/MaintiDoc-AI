# PHASE 13.8B — Préparation de l'Environnement Isolé `.venv-qlora`

**Date :** 2026-12-23  
**Statut :** **NON EXÉCUTÉ (en attente d'accès GPU privé)**

- Conformément aux règles, `.venv` de production n'a pas été modifié et `.venv-qlora` n'a pas été créé sur la machine locale CPU-only.
- Dès réception de l'accès à la machine GPU privée et de votre autorisation, l'environnement sera créé via :
  `python3.11 -m venv .venv-qlora && pip install -r training/requirements-qlora.txt`
- Les tests d'import (`torch`, `transformers`, `peft`, `trl`, `bitsandbytes`, `accelerate`, `datasets`, `mlflow`) seront exécutés dans `.venv-qlora` sur cette machine.
