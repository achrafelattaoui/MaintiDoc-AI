# Phase 12.1 — Rapport de Validation (`PHASE_12_1_VALIDATION_REPORT.md`)

**Date :** 2026-12-21  
**Verdict final :** **`VALIDATED WITH CONDITIONS`** *(toutes les corrections P0/P2, l'API, les 146 tests, Ruff et Chrome CDP sont validés ; seul `docker build` reste à exécuter hors restriction d'accès `.docker/config.json`)*

---

## 1. Tests automatisés & Linter (exécutés après toutes corrections)

- `pytest -m "not integration" -q --tb=short` : **146 passed, 0 failed** (`48 min 8 s`, warning `HTTP_413` résolu).
- `ruff check app/ mcp_server/ tests/ eval/ scripts/ --select E,F,W --ignore E501` : **All checks passed!** (0 erreur).

---

## 2. Vérification des PIDs, ports & endpoints (`http://127.0.0.1:8014`)

- **Ports `8010`, `8011`, `8012`, `8013` :** libérés (`listening=False`).
- **Port `8014` :** unique instance MaintiDoc active (`listening=True`).
- `GET /health` -> `200 {"status":"ok","service":"maintidoc","version":"0.1.0"}`
- `GET /ready` -> `200 {"status":"ready","postgres":"connected"}`
- `GET /api/documents/SAN-MAN-001` -> `200 {"document_id":"SAN-MAN-001","title":"Manuel SAN-LAB 2000","version":"1.1","equipment_family":"SAN","license":"CC-BY-SA-4.0","pdf_available":true}`

---

## 3. Validation navigateur réelle (Chrome CDP sur `http://127.0.0.1:8014/`)

- **Scénario testé (`scratch/validate_phase12_1_cdp.py`) :** soumission directe de `Q05 — AL-01` en `DEMO_MODE` **sans modifier** `#userGroups` (`techniciens_stockage`).
- **Résultat :** `status="Répondu"`, `pills=2`, `feedback=true`, `mic=true`, `console_errors=[]`.
- **Capture :** [phase12_1_desktop_demo.png](file:///C:/Users/USER/.gemini/antigravity/brain/03561ab4-22f5-4f77-ae3a-b495fdb9f6b2/phase12_1_desktop_demo.png).

---

## 4. Limite d'environnement Docker

- Le `Dockerfile` a été corrigé pour inclure `data/raw/` (`data/raw/san/SAN-MAN-001.pdf`) sans embarquer `legacy/`, mais `docker build` n'a pas été exécuté dans cet environnement Windows en raison du refus d'accès à `C:\Users\USER\.docker\config.json` constaté lors de la Phase 8.
