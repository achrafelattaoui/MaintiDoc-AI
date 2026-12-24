# Phase 12.1 — Rapport de Corrections Critiques (`PHASE_12_1_CORRECTION_REPORT.md`)

**Date :** 2026-12-21

---

## 1. Corrections P0 appliquées

1. **Sonde `/ready` ([main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py#L410-L418)) :**
   - Correction de `store._get_connection()` (inexistant) vers `store.get_connection(register_vec=False)` ([store.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/rag/store.py#L24)) avec fermeture garantie par gestionnaire de contexte `with`.
   - Préservation de `/health` (`200 OK`) et renvoi `503` uniquement si PostgreSQL est réellement indisponible.
2. **Assainissement des serveurs Uvicorn :**
   - Avant : 5 instances MaintiDoc concurrentes (`8010` PID `16136`, `8011` PID `10916`, `8012` PID `28932`, `8013` PID `28664`, `8014` PID `30944`), plus `com.docker.backend.exe` (PID `12956`) sur `8000` (laissé intact).
   - Après : arrêt des 4 instances obsolètes (`8010–8013`) et redémarrage d'une **unique instance MaintiDoc** propre sur `127.0.0.1:8014` (`POSTGRES_PORT=5433`).
3. **Packaging Docker du PDF `SAN-MAN-001` ([Dockerfile](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/Dockerfile), [main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py)) :**
   - Copie du manuel vers `data/raw/san/SAN-MAN-001.pdf` (sans supprimer `legacy/` ni copier `legacy/` dans l'image Docker).
   - Ajout de `COPY --chown=maintidoc:maintidoc data/raw/ ./data/raw/` dans `Dockerfile`.
   - Résolution prioritaire de `data/raw/san/SAN-MAN-001.pdf` dans `_DOCUMENT_REGISTRY` avec repli sur `legacy/`.
4. **Alignement `DEMO_MODE` ([index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html#L75-L78)) :**
   - Valeur par défaut de `#userGroups` corrigée de `techniciens_stockage,responsables` à `techniciens_stockage`, alignée sur `demo_operator` côté serveur sans affaiblir le RBAC (une tentative d'ajout de `responsables` reste rejetée en `403`).

---

## 2. Livrable P1 & Nettoyage P2

- **P1 Scalabilité :** [PHASE_12_1_SCALABILITY_RECOMMENDATIONS.md](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/PHASE_12_1_SCALABILITY_RECOMMENDATIONS.md) (plan de migration Redis + PostgreSQL pour `_REVOKED_JTIS`, `_FAILED_LOGINS`, `_quota_limiter`, `_pending_approvals` et `MemorySaver`).
- **P2 Dette technique :**
  - Remplacement de `HTTP_413_REQUEST_ENTITY_TOO_LARGE` par `HTTP_413_CONTENT_TOO_LARGE` dans [main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py).
  - Suppression des dossiers vides `app/api/` et `app/workflow/` (vérifiés sans aucun import).
  - Mise à jour dynamique de [check_all.ps1](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/scripts/check_all.ps1) (port `5433` et comptage dynamique Pytest).
- **Tests ajoutés :** [test_phase12_1_stabilization.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/tests/test_phase12_1_stabilization.py).
