# Phase 13.3 — Rapport de Couverture des Sources (`PHASE_13_3_SOURCE_COVERAGE_REPORT.md`)

**Date :** 2026-12-22

---

## 1. État réel des sources industrielles disponibles

| Document | Statut | Volume | Couverture actuelle |
| :--- | :--- | :---: | :--- |
| `data/raw/san/SAN-MAN-001.pdf` | **Exploitable (manuel pédagogique fictif SAN-LAB 2000)** | 9 pages (`59` chunks) | 100 % couvert dans `maintidoc_train_v2.jsonl` (`105` ex.) + `val` (`23`) + `test` (`20`). |
| `data/raw/compresseurs/COMP-SCREW-002.pdf` | **Placeholder vide** (`"COMP-SCREW-002 Sample"`) | 1 page (`21` chars) | **0 %** — inutilisable. |
| `data/raw/pompes/PUMP-CENTRIF-001.pdf` | **Placeholder vide** (`"PUMP-CENTRIF-001 Sample"`) | 1 page (`23` chars) | **0 %** — inutilisable. |

---

## 2. Domaines industriels manquants & manuels supplémentaires requis

- **Compresseurs industriels à vis :** manuel complet `COMP-SCREW-002` (pression, température, soupapes, filtres, codes défauts, maintenance préventive).
- **Pompes centrifuges :** manuel complet `PUMP-CENTRIF-001` (cavitation, garnitures mécaniques, alignement, vibrations, courbes NPSH).
- **Autres équipements atelier (optionnel) :** variateurs de fréquence, moteurs asynchrones, capteurs/automates et procédures consignation LOTO.
