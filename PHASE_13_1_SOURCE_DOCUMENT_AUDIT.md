# Phase 13.1 — Audit des Documents Sources (`PHASE_13_1_SOURCE_DOCUMENT_AUDIT.md`)

**Date :** 2026-12-22

---

## 1. Inventaire et intégrité des trois documents sources

| Document | Chemin | Taille | Pages | Contenu réel constaté (PyMuPDF) | Exploitabilité SFT |
| :--- | :--- | :---: | :---: | :--- | :---: |
| **`SAN-MAN-001.pdf`** | `data/raw/san/SAN-MAN-001.pdf` | 4,94 Mo | 9 | ~8 336 caractères de texte sélectionnable + 6 figures (`FIG-01`..`FIG-05`, codes `AL-00`..`AL-04`, procédures `DIAG-FC-01`, `DISC-02`, historique `INC-104`..`INC-130`, règles de sûreté). Page 8 quasi vide (62 chars). | **Exploitable** *(seul document réel)* |
| **`COMP-SCREW-002.pdf`** | `data/raw/compresseurs/COMP-SCREW-002.pdf` | 468 octets | 1 | Texte exact : `"COMP-SCREW-002 Sample"` (21 caractères). | **Non exploitable** *(placeholder vide)* |
| **`PUMP-CENTRIF-001.pdf`** | `data/raw/pompes/PUMP-CENTRIF-001.pdf` | 470 octets | 1 | Texte exact : `"PUMP-CENTRIF-001 Sample"` (23 caractères). | **Non exploitable** *(placeholder vide)* |

---

## 2. Audit des 2 scénarios `train` marqués `needs_human_review` dans `eval/gold_v2.jsonl`

- **`Q082`** (`alarm_diagnosis`, `text_image`, `data/test/photo_facade_led.png`) : référence une image externe de test et reste marqué `needs_human_review`. **Décision : placé en quarantaine (`maintidoc_quarantine.jsonl`)**.
- **`Q088`** (`ambiguous`, `text`, pages `[4, 5, 6]`) : marqué `needs_human_review`. **Décision : placé en quarantaine (`maintidoc_quarantine.jsonl`)**.

---

## 3. Conclusion sur l'objectif quantitatif (300 exemples)

Avec **1 seul manuel réel de 9 pages (`59` chunks)** et **2 fichiers placeholders**, il est **impossible** de produire 300 exemples `train` techniques distincts et non redondants sans recourir à des paraphrases artificielles ou à des données inventées (strictement interdits). Le dataset `maintidoc_train.jsonl` sera donc construit exclusivement à partir des **70 exemples `train` vérifiés** enrichis de leurs preuves réelles PostgreSQL, complétés par **15 nouveaux scénarios distincts de sécurité / prompt injection / abstention** (total : **85 exemples `train` vérifiés**).
