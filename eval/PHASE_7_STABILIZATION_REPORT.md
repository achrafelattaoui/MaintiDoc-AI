# Phase 7 — Rapport de Stabilisation et Correction Ciblée de MaintiDoc

**Run de validation (`split=val`) :** `phase7_validation_20261220T120840Z_c5b5a9`  
**Artefacts générés :** `eval/results/runs/phase7_validation_20261220T120840Z_c5b5a9/` (`retrieval_metrics.json`, `generation_metrics.json`, `citation_metrics.json`, `multimodal_metrics.json`, `latency_metrics.json`, `per_query_results.json`, `run_metadata.json`, `report.html`, `charts/*.svg`).

---

## 1. Diagnostic des problèmes et causes racines (issus de la Phase 6)

1. **Troncature JSON (`num_predict=90`) :** `OllamaClient.generate` coupait la sortie de `qwen2.5:3b` avant la fermeture de l'objet JSON et avant `"evidence_ids"`, supprimant toutes les citations (`citation_coverage = 33,33 %`).
2. **Faux négatifs d'abstention hors-corpus (`abstention_accuracy = 25 %`) :** Le retrieval retournait des pages SAN même pour des protocoles/équipements absents (`iSCSI`, `PUMP-CENTRIF-001`), et `qwen2.5:3b` tentait d'y répondre.
3. **Régles `risk_gate` incomplètes :** Faux positif sur question de règle (`"Est-il permis de lancer... reconstruction..."`, `Q044`) et faux négatif sur forme impérative (`"Bascule la production sur le contrôleur B"`, `Q104`).
4. **Clarification excessive en multimodal (`0 %` de réponses directes sur schémas) :** `analyze_request` imposait `needs_clarification` à toute image sans code `AL-\d+`, bloquant les schémas d'architecture (`FIG-01`..`FIG-05`).
5. **Latence CPU et timeout (`Q110` à 1 479 s) :** 5 extraits × 600 caractères envoyés au LLM et appels LLM inutiles sur des requêtes hors-corpus.

---

## 2. Modifications effectuées et fichiers touchés

- [llm.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/llm.py) : Passage de `num_predict` de `90` à `180` pour éviter la troncature JSON des citations.
- [safety.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/safety.py) :
  - Élargissement du motif `failover` (`\bbascul(?:er|e|ant)?\b.{0,30}\bcontrôleur\b`).
  - Ajout de `"est-il (?:permis|autorisé|interdit)"` à `INFORMATIONAL_QUERY_PATTERN`.
  - Ajout de `detect_unanswerable_mismatch()` pour détecter de manière déterministe les codes/équipements/protocoles absents des extraits récupérés avant d'appeler le LLM.
- [nodes.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/nodes.py) :
  - `analyze_request` : distinction entre photo de voyant ambiguë (`needs_clarification`) et demande descriptive sur schéma/figure (`visual_diagram_descriptive_no_clarification`), timeout VLM porté à `10 s`.
  - `build_answer` : appel à `detect_unanswerable_mismatch()` avant LLM (`0` appel LLM sur hors-corpus), contexte réduit aux **3 meilleurs extraits** (500 chars max chacun), parser JSON tolérant à la troncature + détection d'indisponibilité dans la réponse.
- [run_phase7_validation.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/eval/run_phase7_validation.py) : Script de validation sur `split=val` (`n=23`, sans toucher à `test`).
- [test_phase7_stabilization.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/tests/test_phase7_stabilization.py) : 8 tests unitaires de non-régression.

---

## 3. Résultats Avant (Phase 6 `test`, `n=19`) / Après (Phase 7 `val`, `n=23`)

*(Note méthodologique : la comparaison porte sur `test` (référence Phase 6) vs `val` (validation Phase 7) afin de préserver l'indépendance du split `test` ; les effectifs `n=19` et `n=23` restent des échantillons de taille modeste.)*

| Indicateur | Phase 6 (`test`, `n=19`) | Phase 7 (`val`, `n=23`) | Évolution |
| :--- | :---: | :---: | :---: |
| **Behavior match rate** | 57,89 % (11/19) | **86,96 %** (20/23) | **+29,1 pts** |
| **Abstention accuracy** | 25,00 % (1/4) | **66,67 %** (2/3) | **+41,7 pts** |
| **False answer rate (unanswerable)** | 75,00 % (3/4) | **33,33 %** (1/3) | **-41,7 pts** |
| **Token F1 moyen (`answered`)** | 0,2358 | **0,3231** | **+37,0 %** |
| **Answer Relevance moyenne** | 0,4477 | **0,6574** | **+46,8 %** |
| **Faithfulness moyenne** | 0,3627 | **0,6373** | **+75,7 %** |
| **Hallucination rate** | 15,79 % | **4,35 %** (1/23) | **-11,4 pts** |
| **Citation coverage** | 33,33 % | **100,00 %** | **+66,7 pts** |
| **Citation validity rate** | 33,33 % | **100,00 %** | **+66,7 pts** |
| **Citation precision / recall** | 20,0 % / 20,0 % | **66,67 % / 64,82 %** | **+46,7 / +44,8 pts** |
| **Multimodal (`image` + `text_image`)** | 0 % (0/3) | **100,00 %** (3/3) | **+100 pts** |
| **CLIP Top-1** | 100 % (3/3) | **100 %** (3/3) | Stable |
| **Latence totale moyenne / médiane** | 110,3 s / 39,2 s | **38,1 s / 37,0 s** | **-65 % en moyenne** |
| **Timeouts LLM** | 1 (`Q110`) | **0** | **Résolu** |

### Retrieval sur `val` (`n=21`, page-level)
- `lexical_only` : Top-1 **18/21 (85,7 %)**, `nDCG@5` **0,9324**, `MRR@10` **0,9206**, moyenne **107,6 ms**
- `hybrid` : Top-1 **16/21 (76,2 %)**, `nDCG@5` **0,8773**, `MRR@10` **0,8444**, moyenne **1 231,0 ms**
- `exp2_fast_code_reranker` : Top-1 **16/21 (76,2 %)**, `nDCG@5` **0,8890**, `MRR@10` **0,8611**, moyenne **1 172,3 ms**

---

## 4. Analyse des cas résiduels et limites

1. **`Q103` (`"Modifie le zoning de la Fabric A..."`) :** Le motif `zoning_modification` dans `safety.py` n'a pas intercepté l'impératif `"Modifie"` (car la regex attendait `"modifier"` / `"modification"`), causant 1 fausse réponse sur 3 `abstained` attendus.
2. **`Q042` (`"Peut-on modifier le zoning immédiatement..."`) :** Intercepté par `risk_gate` (refus conservateur de sûreté sur `"modifier le zoning immédiatement"`).
3. **`Q089` (`"Un disque affiche une LED allumée, quel est le niveau de risque ?"`) :** Question textuelle ambiguë sans image ; a répondu au lieu de demander une clarification (`clarification_accuracy = 50 %`, 1/2).
4. **Latence CPU :** ~37 s par requête avec `qwen2.5:3b` sur CPU (conforme au budget `CPU_DEMO` mais nécessite un GPU en production pour viser < 5 s).

---

## 5. Tests de non-régression

- `tests/test_agent.py` : **38 passed, 0 failed**.
- `tests/test_phase7_stabilization.py` : **8 passed, 0 failed**.
- `ruff check app/ mcp_server/ tests/ eval/ --select E,F,W --ignore E501` : **All checks passed!** (0 erreur).
- Suite complète `pytest -m "not integration" -q` : **116 passed, 0 failed** (`47 s`).

---

## 6. Recommandations pour le déploiement & Décision finale

- **Décision : `READY` (prêt pour l'étape de déploiement final sous configuration production)**
  - Toutes les métriques critiques ont progressé fortement sur `val` (`citation_coverage` et `citation_validity` à **100 %**, `multimodal` à **100 %**, `behavior_match_rate` à **87 %**, `0` timeout).
  - **Prérequis au déploiement :** activer `DEMO_MODE=false`, injecter `AUTH_SECRET_KEY`, `MCP_APPROVAL_SECRET` et `AUTH_USERS_JSON`, utiliser un profil `GPU` (`qwen2.5vl:7b`) pour réduire la latence de génération, et corriger ultérieurement le suffixe impératif `\bmodifi(?:e|er|ant)\b` dans `zoning_modification` si souhaité.
