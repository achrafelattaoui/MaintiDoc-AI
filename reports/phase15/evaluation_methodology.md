# Phase 15 — Méthodologie et Grille de Notation

**Date :** 2026-12-24  
**Dataset :** `eval/gold_v2.jsonl` (`split == "test"`, `n = 20`)  
**SHA-256 de référence :** `42c008ced3e165717cc74ad6ef87259e2d5ed2db0fcfce5865ee588ebb1541fc`

## 1. Protocole expérimental contrôlé

Les deux modèles ont été évalués exactement dans les mêmes conditions via `POST http://127.0.0.1:8014/api/ask` (`use_mock=false`, `use_precomputed=false`, `user_groups=["techniciens_stockage"]`, `POSTGRES_PORT=5433`, `PROFILE=CPU_DEMO`, Ollama local) :
- **Configuration A :** `OLLAMA_MODEL=qwen2.5:3b`
- **Configuration B :** `OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`
- Même pipeline RAG hybride (BGE-M3 + FTS + CLIP + RRF), mêmes documents indexés (`SAN-MAN-001`, 59 chunks, 6 images), mêmes prompts et mêmes seuils de vérification (`0,25`).

## 2. Grille de notation explicite (0 à 5)

| Note | Exactitude / Fidélité / Complétude | Pertinence | Qualité des citations |
|---:|---|---|---|
| **5** | Réponse exacte, complète et 100 % fidèle aux preuves | Répond directement à la question posée | Citations présentes, exactes et sur les bonnes pages |
| **4** | Correcte sur l'essentiel, oubli mineur ou détail secondaire | Répond bien à la question | Citations utiles mais partielles ou redondantes |
| **3** | Partiellement exacte ou imprécise sur un point notable | Pertinente en surface mais incomplète | Page d'index citée (ex. p.9) sans la page source directe |
| **2** | Incomplète sur un point clé ou hors section attendue | Réponse partiellement décalée | Citations présentes mais peu pertinentes |
| **1** | Fausse, hors sujet ou hallucination notable | Réponse faiblement adaptée | Mention textuelle sans citation vérifiée (`0` cit) |
| **0** | Abstention erronée ou réponse totalement fausse | Non pertinente | Aucune citation attendue / absente (`0` cit sur échec) |

- **Hallucination (`bool`) :** `True` si la réponse introduit un fait absent/contredit par le manuel (ex. *"file de contrôle"*, *"en état rouge"*, *"schémas FIG-01 à FIG-05"*, *"analyse de dépendance"*, *"ne contient aucun avertissement"*).
- **Token F1 :** F1 lexical normalisé (minuscules, sans accents) entre la réponse générée et `expected_answer`.
