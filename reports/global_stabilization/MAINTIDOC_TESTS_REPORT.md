# MaintiDoc AI — Rapport des Tests Exécutés

| Catégorie | Commande / Cible | Résultat | Statut |
|---|---|---|---|
| **Suite unitaire complète** | `.venv\Scripts\python.exe -m pytest -m "not integration" -q --tb=short` | **203 passés, 0 échec, 0 ignoré** (`100 %`, durée `32m 13s`) | **PASS** |
| **API Santé & DB** | `GET /health` & `GET /ready` (`127.0.0.1:8015`) | `HTTP 200`, `postgres: connected` | **PASS** |
| **Login / RBAC / Dashboard** | `tech_demo`, `resp_demo`, `lecteur_demo` sur `127.0.0.1:8015` | `tech_demo` -> `403` dashboard ; `resp_demo` -> `200` dashboard ; `lecteur_demo` -> `403` `SAN-MAN-001` (`LIVE_RBAC_ALL=ok`) | **PASS** |
| **RAG + Ollama local** | `POST /api/ask` (`Quel est le sens de AL-01 ?`, `use_mock=false`, `qwen2.5:3b`) | `status=answered`, **`3` citations** (`SAN-MAN-001` p.5) | **PASS** |
| **Telegram Bot authentifié** | `maintidoc-telegram-bot` -> `POST http://api:8000/api/ask` | `answered`, **`3` citations** (`LIVE_TG_RAG=answered 3`) | **PASS** |
| **Audit dépendances** | `.venv\Scripts\python.exe -m pip_audit --progress-spinner=off` | 9 CVE sur `orjson 3.13.0` & `pillow 13.0.0` (`LATEST == INSTALLED`) | **PASS WITH CONDITIONS** |
| **Lint Ruff** | `.venv\Scripts\ruff.exe check app mcp_server telegram_bot tests` | `22` corrigées (`I001`/`UP017`/`UP035`/`UP012`) ; `212` restantes (`194` `E501`, `14` `B008`, `4` `B904`) | **PASS WITH CONDITIONS** |
| **WhatsApp Meta réel** | *(Mis en pause selon consigne)* | Non exécuté (credentials Meta absents + tunnel non autorisé) | **BLOCKED / NOT TESTED** |
