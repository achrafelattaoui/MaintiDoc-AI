# PHASE 13.6 — Rapport Doublons et Fuites (Leakage)

**Date :** 2026-12-23  

## 1. Méthodologie

Comparaison par similarité de séquence (`difflib.SequenceMatcher`) sur les questions normalisées (en minuscules, hors bloc `<retrieved_evidence>`) entre :
- `maintidoc_train_v2.jsonl` (105 questions) interne.
- `maintidoc_train_v2.jsonl` vs `maintidoc_validation.jsonl` (23 questions).
- `maintidoc_train_v2.jsonl` vs `eval/gold_v2.jsonl` split `test` (20 questions).

## 2. Résultats mesurés

| Paire comparée | Seuil | Résultat | Interprétation |
|---|---:|---:|---|
| Doublons exacts dans `train_v2` | `1.00` | **0** | Aucun doublon exact |
| Quasi-doublons dans `train_v2` | `>= 0.85` | **0** | Bonne diversité des formulations |
| Fuite `train_v2` vs `test` (`eval/gold_v2.jsonl`) | `>= 0.80` | **0** | **Split test strictement indépendant** |
| Proximité `train_v2` vs `validation` | `>= 0.80` | **1** (`0.857`) | Faux positif structurel sur 2 équipements hors périmètre distincts |

Détail de la seule paire `>= 0.80` entre `train_v2` et `validation` :
- `train_v2[80]` : *"Quelle est la pression nominale de refoulement du ..."* (abstention hors périmètre)
- `val[19]` : *"Quelle est la pression nominale du compresseur à v..."* (abstention hors périmètre)

## 3. Conclusion

Aucune fuite de données (`data leakage`) n'a été détectée vers le jeu `test` gelé ni vers le jeu `validation`.
