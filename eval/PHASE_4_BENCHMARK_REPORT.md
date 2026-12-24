# Phase 4 — Rapport Comparatif des 5 Stratégies de Retrieval (`eval/gold_v2.jsonl`, split `val`)

**Identifiant de run :** `retrieval_20261219T161933Z_f23355`  
**Artefacts immuables :**
- `eval/results/runs/retrieval_20261219T161933Z_f23355/metrics.json`
- `eval/results/runs/retrieval_20261219T161933Z_f23355/metrics.csv`
- `eval/results/runs/retrieval_20261219T161933Z_f23355/run_metadata.json`

---

## 1. Configuration expérimentale

- **Dataset :** `eval/gold_v2.jsonl` — split **`val`** uniquement (`test` réservé à la Phase 6).
- **Groupes RBAC utilisés :** `techniciens_stockage,responsables`.
- **Granularité :** Niveau **`page`** *(le niveau `chunk` reste indisponible — 0 scénario évaluable — tant que `relevant_chunk_ids` ne sont pas annotés depuis la base indexée).*
- **Paramètres de recherche :** `top_dense=8`, `top_lexical=8`, `top_images=6`, `top_pages=10`, `rrf_k=60`, poids RRF de production (`dense=1.0`, `lexical=0.8`, `visual=0.6`), `rerank_top_n=10`.
- **Modèles utilisés :**
  - Embeddings texte : `BAAI/bge-m3` (1024 dim)
  - Embeddings visuels : `openai/clip-vit-base-patch32` (512 dim)
  - Reranker : `BAAI/bge-reranker-v2-m3` (rev `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`) sur CPU.

---

## 2. État de PostgreSQL et environnement utilisé

- **Conteneur PostgreSQL MaintiDoc :** `maintidoc-postgres` (`pgvector/pgvector:0.8.0-pg16`) démarré sur **`127.0.0.1:5433`** avec le volume persistant `maintidoc_pgvector_data` *(le port 5432 étant occupé par `fraudlens-postgres`, laissé intact)*.
- **Extension :** `pgvector 0.7.4`.
- **Données indexées vérifiées :** `documents=1` (`SAN-MAN-001`), `text_chunks=59`, `image_items=6`, `tickets=4`.

---

## 3. Nombre de scénarios réellement évalués

Sur les **115** scénarios de `eval/gold_v2.jsonl` :
- **21 scénarios** évalués sur le split `val` au niveau `page` (3 scénarios `needs_human_review` exclus globalement, 2 scénarios `val` sans page de référence exclus du niveau `page` car hors-corpus `Q095`, `Q099`).
- Répartition des 21 scénarios `val` : `text` (18), `image` (2), `text_image` (1).

---

## 4. Tableau comparatif global des 5 stratégies

| Stratégie | Top-1 | Recall@5 | Recall@10 | Precision@5 | Hit Rate@5 | nDCG@5 | MRR@10 | Empty Rate | Latence moy. (ms) | Médiane (ms) | P95 (ms) | P99 (ms) | Durée totale (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`dense_only`** | 15/21 (71,4%) | 0,9048 | 0,9048 | 0,2381 | 0,9048 | 0,8230 | 0,7976 | 0,0% | 1 233,8 | 909,2 | 1 046,9 | 6 432,9 | 25,91 |
| **`lexical_only`** | 18/21 (85,7%) | **1,0000** | **1,0000** | **0,2571** | **1,0000** | 0,9324 | 0,9206 | 0,0% | **97,3** | **92,6** | **122,7** | **124,4** | **2,05** |
| **`visual_only`** | 9/21 (42,9%) | 0,8175 | 0,8175 | 0,2000 | 0,9048 | 0,6214 | 0,5929 | 0,0% | 319,4 | 260,2 | 517,3 | 748,1 | 6,71 |
| **`hybrid`** | 16/21 (76,2%) | **1,0000** | **1,0000** | **0,2571** | **1,0000** | 0,8773 | 0,8444 | 0,0% | 1 279,3 | 1 253,9 | 1 547,5 | 1 623,4 | 26,87 |
| **`hybrid_reranked`** | **19/21 (90,5%)** | **1,0000** | **1,0000** | **0,2571** | **1,0000** | **0,9453** | **0,9365** | 0,0% | 98 224,1 | 73 224,0 | 113 822,6 | 453 112,7 | 2 062,71 |

---

## 5. Analyse de la qualité du retrieval

1. **`hybrid_reranked`** obtient les meilleurs scores de classement absolus (`Top-1` 90,5 %, `nDCG@5` 0,9453, `MRR@10` 0,9365), en corrigeant notamment `Q042` (`[3, 6]`), `Q065` (`[9]`) et `Q108` (`[3]`) par rapport à `hybrid` sans reranker.
2. **`lexical_only`** arrive très proche en deuxième position (`Top-1` 85,7 %, `nDCG@5` 0,9324, `MRR@10` 0,9206, `Recall@5` 1,0000). L'extraction normalisée sans accents et le boost sur codes techniques expliquent cette forte performance sur un manuel technique dense en identifiants (`AL-04`, `DIAG-FC-01`, `DISC-02`, `PROC-SAN-01`).
3. **`hybrid` (sans reranker)** garantit `Recall@5 = 1,0000` (contrairement à `dense_only` à 0,9048 qui rate notamment `Q034` / `Q042` ou `visual_only` à 0,8175), mais ses poids actuels (`dense=1.0, lexical=0.8, visual=0.6`) font passer `Top-1` de 85,7 % (`lexical_only`) à 76,2 % (`hybrid`).
4. **`visual_only` (CLIP)** est logiquement limité sur les requêtes textuelles pures (`MRR@10` = 0,5250), mais atteint **1,0000 en `nDCG@5` et `MRR@10`** sur les requêtes `image` et `text_image`.

---

## 6. Analyse des latences

- **`lexical_only`** est le plus rapide de loin : **97,3 ms** en moyenne (P95 : 122,7 ms).
- **`visual_only`** reste rapide : **319,4 ms** en moyenne (661,5 ms avec encodage d'image).
- **`dense_only` et `hybrid`** se situent autour de **1,23 s – 1,28 s** par requête (P95 : 1,05 s – 1,55 s), tout à fait compatible avec le budget interactif.
- **`hybrid_reranked` (`BGE-Reranker-v2-m3`) sur CPU** explose les temps de calcul : **98,2 s en moyenne** par requête (médiane 73,2 s, P95 113,8 s, soit **~34 minutes** pour 21 requêtes), ce qui dépasse largement le budget de traitement automatique de 60 s.

---

## 7. Résultats par modalité (`val`, `n=21`)

| Stratégie | `text` (`n=18`) nDCG@5 / MRR@10 | `image` (`n=2`) nDCG@5 / MRR@10 | `text_image` (`n=1`) nDCG@5 / MRR@10 |
| :--- | :---: | :---: | :---: |
| `dense_only` | 0,7934 / 0,7639 | 1,0000 / 1,0000 | 1,0000 / 1,0000 |
| `lexical_only` | **0,9416 / 0,9352** | 0,8155 / 0,7500 | 1,0000 / 1,0000 |
| `visual_only` | 0,5583 / 0,5250 | **1,0000 / 1,0000** | **1,0000 / 1,0000** |
| `hybrid` | 0,8569 / 0,8185 | **1,0000 / 1,0000** | **1,0000 / 1,0000** |
| `hybrid_reranked` | 0,9361 / 0,9259 | **1,0000 / 1,0000** | **1,0000 / 1,0000** |

*Note : Sur les catégories `question_type`, les effectifs par classe sur `val` sont de `n=1` à `n=3` (voir `metrics.json` pour le détail complet) : aucune conclusion statistique forte ne doit être tirée sur une catégorie isolée à `n=1`.*

---

## 8. Limites statistiques et techniques

- **Taille du corpus :** 1 seul document (`SAN-MAN-001`, 9 pages, 59 chunks) — à cette échelle, la majorité des stratégies atteignent facilement `Recall@5 = 1,0`.
- **Effectif du split `val` :** 21 scénarios évaluables au niveau `page` (dont seulement 3 scénarios visuels/multimodaux).
- **Granularité `chunk` non mesurée :** `relevant_chunk_ids` reste vide.
- **Inférence CPU :** Les latences de `BGE-Reranker-v2-m3` mesurées ici reflètent une exécution CPU pure (pas de GPU actif).

---

## 9. Stratégie présentant le meilleur compromis qualité/latence

- **En environnement CPU (`CPU_DEMO`) :** **`lexical_only`** (`nDCG@5 = 0,9324`, 97 ms) et **`hybrid` sans reranker** (`Recall@5 = 1,0000`, 1,28 s, couverture multimodale 100 % sur `image`/`text_image`) offrent le meilleur compromis. `hybrid_reranked` est inutilisable en interactif CPU (~98 s/requête) malgré un gain de +0,0129 en `nDCG@5` par rapport à `lexical_only`.
- **Pour la Phase 5 (Optimisation du reranker) :** Réduire le nombre de candidats passés au cross-encoder (ex. `top_k` candidats = 4–6 au lieu de tous les chunks de `top_pages=10`), tronquer la longueur des extraits (`max_length`), ou tester un reranker léger / hybride rapide sur `val` pour diviser la latence par 10+ sans perdre le gain de `Top-1` (90,5 %).
