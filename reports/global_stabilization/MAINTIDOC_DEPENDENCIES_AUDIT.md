# MaintiDoc AI — Audit des Dépendances (`pip-audit`)

**Commande exécutée :** `.venv\Scripts\python.exe -m pip_audit --progress-spinner=off`  
**Résultat :** `Found 9 known vulnerabilities in 2 packages` (après les mises à jour ciblées de `pip`, `filelock 4.3.0` et `transformers 5.25.0` effectuées en Phase 5).

| Paquet | Version installée | Dernière version PyPI | Vulnérabilités | Statut & Mitigation |
|---|---:|---:|---|---|
| **`orjson`** | `3.13.0` | `3.13.0` | `PYSEC-2026-4403`, `4404`, `4405`, `4406` | **Aucun correctif amont publié.** Atténué par validation stricte Pydantic en entrée et tailles bornées (`AskRequest`). |
| **`pillow`** | `13.0.0` | `13.0.0` | `CVE-2026-137940` | **Aucun correctif amont publié.** Atténué par `MAX_IMAGE_DIM=256`, absence d'upload image arbitraire non authentifié et validation RBAC. |
| **`maintidoc`** | `0.1.0` | *(paquet local)* | Ignoré (paquet interne non publié sur PyPI) | Normal. |

**Recommandation :** surveiller la publication de `orjson > 3.13.0` et `pillow > 13.0.0` sur PyPI et mettre à jour dès disponibilité via la CI (`.github/workflows/ci.yml`).
