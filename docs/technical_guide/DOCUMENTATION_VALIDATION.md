# Validation de la Documentation Technique (`docs/technical_guide/`)

## 1. Résumé de couverture
- **Nombre de guides générés :** 20 (`00_PROJECT_OVERVIEW.md` à `19_END_TO_END_WORKFLOWS.md`) + ce rapport de validation.
- **Structure pédagogique :** Les parties `00` à `16` suivent les sections `A` à `I` avec au moins 10 questions probables de soutenance chacune. Les parties `17` à `19` fournissent l'index des fichiers, l'index des classes/fonctions vérifiées et les flux bout-en-bout.

## 2. Vérifications automatisées exécutées
1. **Présence des 20 fichiers (`00_` à `19_`)** : `MD_COUNT=20`, `MISSING_PREFIXES=[]`.
2. **Intégrité des liens Markdown `file:///`** : `56` liens vérifiés, `0` lien cassé (`BROKEN_LINKS=[]`).
3. **Suite de tests unitaires de référence** : `pytest -m "not integration"` -> `203 passed, 0 failed, 0 skipped` (observé le `2026-12-24`).
4. **Intégrité du dépôt** : aucune modification de code source, configuration, Docker, base PostgreSQL, `.env` ou dataset ; seuls des fichiers Markdown ont été créés dans `docs/technical_guide/`.

## 3. Points explicitement signalés comme `NON VÉRIFIÉ`
- `training/MAINTIDOC_QLORA_COLAB.ipynb` est absent du disque de travail (`D training/MAINTIDOC_QLORA_COLAB.ipynb` dans `git status`), son contenu n'a donc pas été vérifié directement.
- Les signatures internes des fichiers `eval/*.py` et `tests/*.py` (hormis leur inventaire et l'exécution globale de `pytest -m "not integration"`) n'ont pas été lues ligne par ligne dans cette passe.
- Le détail complet de `app/rag/store.py` au-delà de la ligne 60 n'a pas été rouvert dans cette passe.

## 4. Verdict final
**`PASS WITH CONDITIONS`** — La cartographie technique de MaintiDoc AI est complète, cohérente, sans lien cassé et strictement alignée sur les fichiers et symboles observés, avec mention transparente des éléments `NON VÉRIFIÉ` (notamment l'absence sur disque de `MAINTIDOC_QLORA_COLAB.ipynb`).
