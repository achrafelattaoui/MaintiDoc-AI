# MaintiDoc AI — Audit de Sécurité Consolidé

- **Authentification & Sessions :** `ENVIRONMENT=production`, `DEMO_MODE=false`, JWT HS256 signé par `AUTH_SECRET_KEY` (64 hex), hachage `PBKDF2-HMAC-SHA256`, persistance et révocation en PostgreSQL (`users`, `sessions`), limite à 10 sessions actives par utilisateur.
- **CSRF & En-têtes :** Double-submit cookie (`maintidoc_csrf` + `X-CSRF-Token`), `Content-Security-Policy: script-src 'self'` (0 JS inline dans `index.html`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Cache-Control: no-store` sur `/api/*`.
- **RBAC :** Rôles `techniciens_stockage`, `responsables`, `lecteurs` strictement vérifiés côté serveur ; `/api/feedback/dashboard` limité à `responsables` (`403` vérifié pour `tech_demo` et `lecteur_demo`).
- **SQLi / XSS / Path Traversal :** 0 requête SQL par f-string ; 0 `eval()` ; échappement DOM via `textContent`/`esc()` ; validation regex + `sanitize_filename()` sur PDF/images.
- **Docker & LLM local :** Conteneurs non-root (`UID/GID 10001`), ports liés à `127.0.0.1` uniquement, Ollama local exclusif (`0` API LLM cloud), Telegram limité par allowlist numérique stricte.
- **Risques résiduels :** 9 CVE amont non patchées dans `orjson 3.13.0` et `pillow 13.0.0` (`LATEST == INSTALLED`).
