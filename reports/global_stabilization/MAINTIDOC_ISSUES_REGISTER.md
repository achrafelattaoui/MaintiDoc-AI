# MaintiDoc AI — Registre des Problèmes (Issues Register)

**Total détecté :** `5` problèmes (dont `0` Critical, `0` High, `3` Medium, `1` Low, `1` Informational).

| ID | Criticité | Fichier / Composant | Description | Cause racine | Risque | Correction / Statut |
|---|---|---|---|---|---|---|
| **ISS-01** | **MEDIUM** | `app/static/feedback.js`, `app/static/sources.js` | Appels `fetch()` sans `credentials: "same-origin"` explicite ni ouverture modale login sur `401` | Omission lors de l'intégration Phase 10/11 | Comportement incohérent en cas d'expiration de session | **Corrigé** (`credentials: "same-origin"` + `openLoginModal()` sur `401`) |
| **ISS-02** | **MEDIUM** | `orjson 3.13.0`, `pillow 13.0.0` | 9 CVE signalées par `pip-audit` (`PYSEC-2026-4403..4406`, `CVE-2026-137940`) | Dernières versions PyPI (`LATEST == INSTALLED`) sans correctif amont publié | Exposition théorique sur parsing JSON/images | **Ouvert (suivi amont)** — mitigations actives (bornes Pydantic + `MAX_IMAGE_DIM=256`) |
| **ISS-03** | **MEDIUM** | Disque Windows `C:` (`0,93 Go` libres) | Espace libre faible sur `C:` (`docker_data.vhdx` = `85,27 Go`) | Couches Docker non compactées | Risque de saturation disque lors de futurs builds | **Ouvert (bloqué)** — nécessite autorisation explicite pour compaction à froid |
| **ISS-04** | **LOW** | `app/`, `mcp_server/`, `telegram_bot/`, `tests/` | 22 erreurs Ruff auto-fixables (`I001`, `UP017`, `UP035`, `UP012`) | Dérive de style Python 3.11 | Bruit lint en CI | **Corrigé** (`ruff check --fix`) |
| **ISS-05** | **INFORMATIONAL** | `app/`, `mcp_server/`, `telegram_bot/`, `tests/` | 212 avertissements Ruff (`194` `E501`, `14` `B008` FastAPI `Depends`, `4` `B904`) | Lignes longues historiques et syntaxe idiomatique `Depends(...)` FastAPI | Aucun impact fonctionnel ou sécurité | **Documenté (laissé intact)** pour éviter des refactorings massifs inutiles |
