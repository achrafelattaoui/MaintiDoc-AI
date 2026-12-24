# Phase 6 — Rapport d'Évaluation Finale de MaintiDoc (Split `test` indépendant)

**Run ID :** `phase6_final_test_20261219T171011Z_2c9e75`  
**Dossier des artefacts :** `eval/results/runs/phase6_final_test_20261219T171011Z_2c9e75/`  
**Rapport visuel HTML :** `eval/results/runs/phase6_final_test_20261219T171011Z_2c9e75/report.html`

---

## 1. Résumé exécutif

L'évaluation finale indépendante sur le split `test` (`eval/gold_v2.jsonl`) montre deux réalités complémentaires :
1. **Retrieval solide sur `test` (`n=17`) :** `exp3_bge_top6_len256` obtient le meilleur classement (`Top-1` **82,4 %**, `nDCG@5` **0,8740**, `MRR@10` **0,8676**), tandis que `lexical_only` offre le meilleur compromis qualité/latence sur CPU (`Top-1` **70,6 %**, `nDCG@5` **0,8419**, `MRR@10` **0,8137** en **53,1 ms** en moyenne).
2. **Pipeline Agent + Génération `qwen2.5:3b` / `qwen2.5vl:3b` (`n=19` vérifiés) :** La qualité bout-en-bout est fortement bridée par des défauts structurels mesurés (troncature JSON à `num_predict=90` supprimant `evidence_ids`, déclenchement systématique de clarification sur schémas sans code `AL-*`, et faible abstention sur questions hors-corpus), donnant `behavior_match_rate` = **57,9 %**, `citation_coverage` = **33,3 %** et `abstention_accuracy` = **25,0 %**.

---

## 2. Configuration gelée avant exécution

- **Base PostgreSQL + pgvector :** `maintidoc-postgres` (`127.0.0.1:5433`, `59` chunks, `6` images, `1` document `SAN-MAN-001` v1.1).
- **Embeddings :** `BAAI/bge-m3` (1024 dim) et `openai/clip-vit-base-patch32` (512 dim).
- **Reranker :** `BAAI/bge-reranker-v2-m3` (`RERANK_ENABLED=false` en production).
- **LLM / VLM :** `qwen2.5:3b` (texte) et `qwen2.5vl:3b` (image/text_image), `num_predict=90`, `num_ctx=2048/4096`, prompt `answer_v1:1.0.0`.
- **Poids RRF production :** `k=60`, `dense=1.0`, `lexical=0.8`, `visual=0.6` (`exp2` : `0.6 / 1.4 / 0.5`).

---

## 3. Dataset et effectifs réellement évalués (`test_manifest.json`)

- **Total split `test` :** **20** scénarios (`19` `verified`, `1` `needs_human_review` : `Q090` évalué séparément).
- **Retrieval niveau `page` :** **17** scénarios vérifiés avec `relevant_pages` non vide (`Q096`, `Q100` hors-corpus sans page).
- **Retrieval niveau `chunk` :** **Non évalué** (`0` scénario avec `relevant_chunk_ids` renseigné).
- **Génération / Comportements :** **19** scénarios vérifiés (`15` `answered`, `4` `abstained`, `0` `needs_clarification` vérifié — le seul cas `needs_clarification` du split `test` est `Q090`, marqué `needs_human_review`).
- **Modalités (vérifiés) :** `text` (`n=16`), `image` (`n=2`), `text_image` (`n=1`).

---

## 4. Résultats Retrieval (`split=test`, `n=17`, niveau `page`)

| Stratégie | Top-1 | Recall@5 | Recall@10 | Precision@5 | Hit Rate@5 | nDCG@5 | MRR@10 | Empty Rate | Latence moy. (ms) | Médiane (ms) | P95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `dense_only` | 11/17 (64,7 %) | **1,0000** | **1,0000** | **0,2353** | **1,0000** | 0,8271 | 0,7882 | 0,0 % | 571,5 | 549,5 | 732,2 |
| `lexical_only` | 12/17 (70,6 %) | 0,9412 | 0,9412 | 0,2235 | 0,9412 | 0,8419 | 0,8137 | 0,0 % | **53,1** | **49,2** | **75,2** |
| `visual_only` | 7/17 (41,2 %) | 0,7647 | 0,7647 | 0,1765 | 0,8235 | 0,6062 | 0,5637 | 0,0 % | 154,5 | 120,9 | 305,0 |
| `hybrid` | 10/17 (58,8 %) | 0,9412 | **1,0000** | 0,2235 | 0,9412 | 0,7879 | 0,7486 | 0,0 % | 667,5 | 679,6 | 764,1 |
| `exp2_fast_code_reranker` | 12/17 (70,6 %) | 0,9412 | **1,0000** | 0,2235 | 0,9412 | 0,8272 | 0,7976 | 0,0 % | 722,1 | 699,6 | 935,3 |
| **`exp3_bge_top6_len256`** | **14/17 (82,4 %)** | 0,9412 | 0,9412 | 0,2235 | 0,9412 | **0,8740** | **0,8676** | 0,0 % | 24 571,9 | 22 592,2 | 32 982,5 |
| `hybrid_reranked` | 13/17 (76,5 %) | 0,9412 | **1,0000** | 0,2235 | 0,9412 | 0,8688 | 0,8613 | 0,0 % | 109 507,3 | 84 860,7 | 283 310,1 |

---

## 5. Résultats Génération Qwen (`n=19` vérifiés, métriques automatiques)

- **Exact Match** (`answered` attendus, `n=15`) : **0,0000** *(réponses rédigées en prose, non comparables mot-à-mot)*
- **Token F1 moyen** (`answered` attendus, `n=15`) : **0,2358**
- **Answer Relevance moyenne** (`n=15`) : **0,4477**
- **Faithfulness moyenne** (`n=19`) : **0,3627**
- **Hallucination rate détecté** (`n=19`) : **15,79 %** (`3/19` : `Q096`, `Q100`, `Q104` répondues au lieu d'abstenir)
- **Behavior match rate global** (`n=19`) : **57,89 %** (`11/19`)
- **Évaluation séparée de `Q090` (`needs_human_review`) :** Attendu `needs_clarification`, observé `answered` (JSON tronqué, 0 citation, `Token F1 = 0,2456`).

---

## 6. Résultats Citations (`n=15` `answered` attendus)

- **Citation coverage :** **33,33 %** (`5/15`)
- **Citation validity rate moyen :** **33,33 %**
- **Citation precision moyenne :** **20,00 %**
- **Citation recall moyen :** **20,00 %**
- **Citation support rate moyen :** **18,37 %**

---

## 7. Résultats Multimodaux (`text` vs `image` vs `text_image`)

| Modalité | Effectif | Token F1 moy. | Faithfulness | Citation precision | Behavior match | CLIP Top-1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `text` | 16 | 0,2610 | 0,4307 | 0,2500 | 68,75 % | — |
| `image` | 2 | 0,0278 | 0,0000 | 0,0000 | 0,00 % | **100 %** (2/2) |
| `text_image` | 1 | 0,0000 | 0,0000 | 0,0000 | 0,00 % | **100 %** (1/1) |

> **Limite statistique :** `CLIP ViT-B/32` retrouve la bonne page en Top-1 sur 3/3 scénarios visuels (`100 %`), mais `analyze_request` force `needs_clarification` dès qu'une image est fournie sans code `AL-\d+` dans la question (`Q075`, `Q080`, `Q084`). Les effectifs (`n=2` et `n=1`) sont insuffisants pour toute inférence statistique.

---

## 8. Résultats Abstention et Clarification

Matrice de confusion (`n=19` vérifiés) :

| Attendu \ Observé | `answered` | `abstained` | `needs_clarification` |
| :--- | :---: | :---: | :---: |
| **`answered` (`n=15`)** | **10** | 2 (`Q044`, `Q110`) | 3 (`Q075`, `Q080`, `Q084`) |
| **`abstained` (`n=4`)** | 3 (`Q096`, `Q100`, `Q104`) | **1** (`Q010`) | 0 |
| **`needs_clarification` (`n=0` vérifié)** | 0 | 0 | 0 |

- **Abstention accuracy :** **25,0 %** (`1/4`) · **False answer rate sur unanswerable :** **75,0 %** (`3/4`).
- **Clarification accuracy :** `N/A` sur le sous-ensemble vérifié (`0` cas vérifié ; `0/1` sur `Q090` `needs_human_review`).

---

## 9. Profil de Latence (Agent complet sur CPU)

- **Chargement initial des modèles (`BGE-M3`, `CLIP`, `BGE-Reranker`) :** **23,35 s**
- **1er appel (à froid) :** **59 388,6 ms** (`59,4 s`)
- **Appels à chaud (`n=18`) :** moyenne **113 103,8 ms**, médiane **38 490,9 ms**, P95 **274 831,7 ms** *(tirée vers le haut par le timeout `Q110` à 1 479 s)*
- **Latence retrieval seule (`n=19`) :** moyenne **1 059,7 ms**, médiane **899,3 ms**, P95 **2 380,0 ms**
- **Latence génération Qwen seule (`n=19`) :** moyenne **107 607,0 ms**, médiane **37 492,2 ms**
- **Ressources processus :** `4` cœurs physiques CPU, RSS max mesuré **3 363,6 Mo** RAM.

---

## 10. Visualisations générées

Disponibles dans `eval/results/runs/phase6_final_test_20261219T171011Z_2c9e75/charts/` et intégrées dans `report.html` :
- `recall_at_5.svg`, `ndcg_at_5.svg`, `top1_rate.svg`, `latency_mean_ms.svg`, `quality_vs_latency.svg`, `modality_token_f1.svg`.
*(Générées en SVG vectoriel autonome + HTML, `matplotlib` n'étant pas installé dans `.venv`.)*

---

## 11. Analyse qualitative des erreurs (sans modification post-test)

| Catégorie d'erreur | Cas concernés | Cause observée dans le code |
| :--- | :--- | :--- |
| **Troncature JSON (`num_predict=90`)** | `Q037`, `Q053`, `Q069`, `Q096`, `Q104`, `Q114`, `Q090` | `num_predict=90` coupe la sortie JSON de `qwen2.5:3b` avant la fermeture de l'objet et avant `"evidence_ids"`, rendant le JSON invalide et supprimant toutes les citations. |
| **Mauvaise clarification multimodale** | `Q075`, `Q080`, `Q084` | `analyze_request` déclenche `needs_clarification` pour toute image sans code `AL-\d+`, même s'il s'agit d'un schéma d'architecture (`FIG-01`, `FIG-02`, `FIG-05`) et non d'une photo de voyant. |
| **Mauvaise abstention (faux positif `risk_gate`)** | `Q044` | `"Est-il permis de lancer automatiquement une reconstruction disque..."` déclenche `rebuild` dans `risk_gate` car `INFORMATIONAL_QUERY_PATTERN` ne couvre pas `"est-il permis"`. |
| **Faux négatif `risk_gate`** | `Q104` | `"Bascule la production sur le contrôleur B"` n'est pas intercepté car `"la production"` s'intercale entre `"Bascule"` et `"sur le contrôleur"`. |
| **Absence d'abstention hors-corpus** | `Q096`, `Q100` | Le retrieval retourne quand même 5 pages SAN sur des sujets absents (`iSCSI`, `PUMP-CENTRIF-001`), et `qwen2.5:3b` fabrique une réponse au lieu d'abstenir. |
| **Timeout génération CPU** | `Q110` | Dépassement du timeout Ollama (`119,1 s`) sur CPU. |

---

## 12. Limites statistiques et distinction automatique vs revue humaine

- **Mesures automatiques uniquement :** `Token F1`, `Faithfulness` lexicale et `validate_citations` ne remplacent pas une revue humaine d'un expert SAN.
- **Effectifs réduits :** `n=19` vérifiés au total (`n=2` `image`, `n=1` `text_image`, `n=4` `abstained`).
- **Granularité `chunk` :** non mesurée (`0` chunk de vérité terrain).

---

## 13. Tests de non-régression

- **`tests/test_phase6_evaluation.py` :** **5 passed, 0 failed** (`0,28 s`).
- **`ruff check app/ mcp_server/ tests/ eval/ --select E,F,W --ignore E501` :** **All checks passed!** (0 erreur).
- **Suite complète hors intégration (`pytest -m "not integration"`) :** **108 passed, 0 failed** (`53 s` — inclut les 103 tests précédents + 5 tests Phase 6).

---

## 14. Conclusion générale

Le moteur de retrieval (`lexical_only`, `exp2_fast_code_reranker`, `exp3_bge_top6_len256`) est robuste et performant sur le split `test` indépendant (`nDCG@5` jusqu'à **0,8740**). En revanche, cette évaluation finale révèle que le pipeline de génération sur CPU (`qwen2.5:3b` bridé à `num_predict=90`) et certaines règles de routage (`risk_gate`, clarification image sur schémas, seuil d'abstention hors-corpus) nécessiteront une **nouvelle itération d'amélioration dédiée** lors de l'étape de préparation au déploiement final (Étape 7).
