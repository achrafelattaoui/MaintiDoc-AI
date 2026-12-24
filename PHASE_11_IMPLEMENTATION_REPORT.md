# Phase 11 — Rapport d'Implémentation (`PHASE_11_IMPLEMENTATION_REPORT.md`)

**Date :** 2026-12-20

---

## 1. Architecture & Identifiant de réponse

- **[state.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/state.py) :** Ajout du champ optionnel `response_id: str | None = None` sur `AgentOutput`.
- **[main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py) :** `/api/ask` renseigne systématiquement `response_id` avec `req_id` (y compris pour les réponses pré-calculées).

---

## 2. Stockage PostgreSQL & Migration versionnée

- **[007_user_feedback.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/007_user_feedback.sql) :** Table `user_feedback` avec contrainte `UNIQUE (response_id, user_id)`, contraintes `CHECK` sur `rating` (`positive`, `negative`) et `category` (`reponse_incorrecte`, `reponse_incomplete`, `sources_non_pertinentes`, `reponse_hors_sujet`, `autre`), `comment VARCHAR(500)`, `created_at`, `updated_at`, et index sur `response_id`, `created_at`, `rating`. Appliquée sur `maintidoc-postgres` (`5433`).
- **[007_user_feedback_down.sql](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/db/migrations/rollbacks/007_user_feedback_down.sql) :** Script de rollback réversible.
- **[feedback.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/feedback.py) :** Validation Pydantic stricte (`FeedbackSubmitRequest`), persistance `FeedbackStore` (PostgreSQL + repli mémoire hors-ligne pour tests unitaires), agrégations statistiques et lien vers les métriques RAG d'évaluation (`eval/results/runs/`, sans aucun réentraînement automatique).

---

## 3. Endpoints API sécurisés (`app/main.py`)

- `POST /api/feedback` : création/mise à jour de l'unique feedback actif par `(response_id, user_id)` (JWT + CSRF requis, audit pseudonymisé).
- `GET /api/feedback/me/{response_id}` : retourne uniquement le feedback de l'utilisateur courant.
- `DELETE /api/feedback/{response_id}` : retrait uniquement par son auteur (`403` si feedback tiers, `404` si absent).
- `GET /api/feedback/dashboard` : accès strictement réservé au rôle **`responsables`** (`403` pour `techniciens_stockage` et `lecteurs`).

---

## 4. Interface Utilisateur (`feedback.js`, `style.css`, `index.html`)

- **[feedback.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/feedback.js) :** Barre `👍 Utile` / `👎 Non utile` / `Retirer` sous chaque réponse **MaintiDoc AI**, formulaire négatif avec 5 catégories + commentaire (`<= 500` chars), et modale `Dashboard Qualité & Feedbacks` accessible depuis le header (`Qualité & Feedback`).
- **[style.css](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/style.css) & [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) :** Styles responsive desktop/mobile, sans régression sur l'avatar **MaintiDoc AI** ni les sources interactives.
