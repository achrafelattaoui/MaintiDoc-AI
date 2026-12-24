# Phase 10 — Rapport d'Implémentation (`PHASE_10_IMPLEMENTATION_REPORT.md`)

**Date :** 2026-12-20

---

## 1. Modifications backend (justifiées par l'audit Phase A)

1. **Propagation de l'extrait exact (`app/agent/state.py`, `app/agent/nodes.py`) :**
   - Ajout des champs optionnels `excerpt: str = ""` et `element_type: str = "text"` sur `CitationItem` (préservant la rétrocompatibilité avec `data/precomputed_demo.json`).
   - Dans `verify_evidence()`, `CitationItem` reçoit `excerpt=entry.content[:800]` et `element_type=entry.element_type` directement depuis `state.evidence_pool`, sans aucune génération artificielle.
2. **Requêtes RBAC documentaires (`app/rag/store.py`) :**
   - Ajout de `get_document_metadata(document_id, user_groups)` et `get_evidence_detail(document_id, element_id, user_groups, page)` filtrant strictement via `access_groups && %s::text[]` et retournant des statuts explicites (`allowed`, `forbidden`, `not_found`).
3. **Endpoints sécurisés de consultation (`app/main.py`) :**
   - `GET /api/documents/{document_id}` : métadonnées sûres + `pdf_available` (sans exposer les chemins système).
   - `GET /api/documents/{document_id}/pdf?page=N` : validation `document_id` + `1 <= page <= 500`, RBAC serveur, réponse `FileResponse` `inline` avec `X-Frame-Options: SAMEORIGIN`.
   - `GET /api/documents/{document_id}/evidence?element_id=...&page=...` : extrait exact et contexte documentaire depuis PostgreSQL (ou repli propre si hors-ligne).
   - `GET /api/images/{image_name}` : validation `sanitize_filename` (anti-path-traversal) + contrôle RBAC avant `FileResponse`.

---

## 2. Modifications frontend (Phases B, C, D)

- **[sources.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/sources.js) :**
  - Bouton `Sources utilisées (N)` et puces cliquables `[E1] SAN-MAN-001 · p.5` sous chaque réponse.
  - Tableau interactif des sources avec colonne `Action` (`Consulter`).
  - Panneau modal `#sourceViewerModal` avec états `loading`, `error` et affichage complet : métadonnées, extrait exact surligné (`<mark>` via nœuds DOM sans `innerHTML` non sécurisé), prévisualisation d'image technique et visionneuse PDF intégrée (`<iframe>` sur `#page=N`) avec fallback si PDF absent.
- **[style.css](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/style.css) & [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) :**
  - Styles responsive desktop/mobile de la modale et des puces de citation, tout en conservant l'avatar **MaintiDoc AI** sans régression.

---

## 3. Tests ajoutés (`tests/test_phase10_sources.py`)

6 fonctions de test couvrant les 12 cas demandés :
- Accès non authentifié (`401`), accès JWT valide (`200`), isolation RBAC inter-groupes (`403` sur `COMP-SCREW-002` et `SAN-MAN-001` pour `lecteurs`).
- IDs invalides (`400`), documents absents (`404`), pages PDF invalides (`422`), anti-path-traversal (`400`/`404`).
- PDF manquant (`pdf_available=false`, `404` sur `/pdf`).
- Propagation de l'extrait exact depuis `evidence_pool` et rejet des citations fantômes.
- Rétrocompatibilité `data/precomputed_demo.json` et service des assets UI (`sources.js`, `sourceViewerModal`).
