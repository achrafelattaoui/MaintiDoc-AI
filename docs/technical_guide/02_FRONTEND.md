# 02 — Frontend et Interface Utilisateur

### A. Présentation
- **Objectif :** Fournir une interface Web réactive (HTML/CSS/JS vanilla sans framework externe) pour l'authentification, les requêtes multimodales, la consultation des citations, le feedback utilisateur, la dictée vocale et le dashboard responsables.
- **Rôle dans MaintiDoc AI :** Consommer les endpoints FastAPI avec gestion CSRF, affichage des états de l'avatar et respect strict de la CSP (`script-src 'self'`).
- **Technologies utilisées :** HTML5, CSS3 (`style.css`), JavaScript ES5/ES6 vanilla, SVG (`maintidoc-avatar.svg`), Web Audio `MediaRecorder`.

### B. Arborescence
- `app/templates/index.html`
- `app/static/style.css`
- `app/static/app.js`
- `app/static/auth.js`
- `app/static/sources.js`
- `app/static/feedback.js`
- `app/static/audio.js`
- `app/static/avatar.js`
- `app/static/maintidoc-avatar.svg`

### C. Tableau des fichiers
| Fichier | Fonction principale | Classes/fonctions importantes | Importance |
|---|---|---|---|
| `app/templates/index.html` | Structure DOM (chat, modales Login/Sources/Dashboard) | `#loginModal`, `#sourceViewerModal`, `#qualityDashboardModal` | Critique |
| `app/static/app.js` | Contrôleur principal UI & `addEventListener` | `submitQuery`, `displayResults`, `bindEvents` | Critique |
| `app/static/auth.js` | Login/Logout, session `/api/me`, masquage RBAC | `refreshSession`, `submitLogin`, `logout`, `csrfHeaders` | Critique |
| `app/static/sources.js` | Citations interactives et visionneuse PDF/image | `render`, `openEvidence`, `close` | Élevée |
| `app/static/feedback.js` | 👍/👎, motifs négatifs et Dashboard Qualité | `sendPositive`, `sendNegative`, `openDashboard` | Élevée |
| `app/static/audio.js` | Enregistrement micro WebM & import fichier audio | `toggleRecording`, `uploadAndTranscribe`, `sendToRag` | Élevée |
| `app/static/avatar.js` | Avatar SVG MaintiDoc et 4 états visuels | `setState` (`idle`, `thinking`, `responding`, `error`) | Normale |

### D. Explication du fonctionnement
1. Au `DOMContentLoaded`, `auth.js` appelle `refreshSession()` (`GET /api/me`). Si `401`, `#loginModal` s'ouvre.
2. `renderAuthState(user)` affiche le badge utilisateur, masque `#userGroups` après connexion, et n'affiche `#dashboardBtn` que si `responsables` figure dans `user.user_groups`.
3. `app.js` écoute tous les clics/soumissions via `addEventListener` (aucun `onclick=` inline pour respecter le CSP `script-src 'self'`).
4. Lors de `submitQuery()`, `app.js` passe l'avatar en `thinking`, envoie `POST /api/ask` avec `MaintiDocAuth.csrfHeaders()`, puis `displayResults()` affiche réponse, citations (`sources.js`), barre de feedback (`feedback.js`), observations et brouillon de ticket.

### E. Relations entre fichiers
`index.html` charge `style.css` puis `avatar.js`, `sources.js`, `feedback.js`, `audio.js`, `auth.js`, `app.js`. Tous les modules utilisent `window.MaintiDocAuth.csrfHeaders()` pour les requêtes mutantes.

### F. Flux de données
Saisie utilisateur → `app.js` (`submitQuery`) → `POST /api/ask` (+ cookie + `X-CSRF-Token`) → JSON `AgentOutput` → DOM sécurisé via `textContent` / `esc()`.

### G. Comment retrouver une fonction
- Envoi question Web : `submitQuery` dans [app/static/app.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/app.js).
- Connexion / CSRF : `submitLogin`, `csrfHeaders` dans [app/static/auth.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/auth.js).

### H. Comment tester cette partie
```powershell
.venv\Scripts\python.exe -m pytest tests\test_phase17_auth_ui.py tests\test_avatar_ui.py tests\test_phase10_sources.py tests\test_phase11_feedback.py -q
```

### I. Questions possibles du professeur
1. **Comment empêchez-vous les failles XSS dans l'interface ?** Échappement via `textContent` et `esc()` dans `app.js`, plus en-tête `Content-Security-Policy: script-src 'self'` sans JS inline dans `index.html`.
2. **Comment le frontend envoie-t-il le jeton CSRF ?** `auth.js` lit le cookie `maintidoc_csrf` et l'ajoute dans le header `X-CSRF-Token` via `csrfHeaders()`.
3. **Pourquoi le bouton Dashboard est-il caché pour un technicien ?** `renderAuthState()` dans `auth.js` vérifie `responsables` côté UI, et le backend réapplique le contrôle (`403`) sur `GET /api/feedback/dashboard`.
4. **Que se passe-t-il si la session expire pendant l'utilisation ?** Les appels `401` dans `auth.js`, `feedback.js` et `sources.js` ouvrent automatiquement `#loginModal`.
5. **Comment fonctionne l'avatar ?** `avatar.js` gère 4 états (`idle`, `thinking`, `responding`, `error`) avec fallback SVG intégré.
6. **Comment l'utilisateur vérifie-t-il une source ?** Clic sur un badge de citation -> `sources.js` appelle `GET /api/documents/{id}/evidence` et affiche l'extrait surligné + l'image ou le PDF ciblé à la page.
7. **Pourquoi avoir supprimé les `onclick=` de `index.html` ?** Pour activer une politique CSP stricte (`script-src 'self'`) bloquant tout script inline injecté.
8. **Comment est gérée la dictée vocale ?** `audio.js` capture via `MediaRecorder` (`audio/webm`), envoie à `POST /api/audio/transcribe`, puis permet à l'utilisateur de relire/corriger le texte avant l'envoi au RAG.
9. **Le frontend peut-il contourner les groupes RBAC via le champ `userGroups` ?** Non, `#userGroups` est masqué après connexion et le backend rejette par `403` toute escalade de groupe.
10. **Où sont définies les questions d'exemple ?** Dans `setPreset()` de `app/static/app.js` (`Q05`, `Q06`, `Q10`).
