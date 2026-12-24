# Phase 12.1 — Recommandations d'Architecture et de Scalabilité (`PHASE_12_1_SCALABILITY_RECOMMENDATIONS.md`)

**Date :** 2026-12-21  
**Statut :** Étude d'architecture (aucune migration vers Redis/multi-workers activée dans cette phase).

---

## 1. État actuel des structures en mémoire de processus

| Composant | Fichier | Données stockées en RAM | Risque en mode multi-workers (`workers > 1`) |
| :--- | :--- | :--- | :--- |
| `_REVOKED_JTIS` | `app/core/auth.py` | `set[str]` des `jti` JWT révoqués via `/api/logout`. | Un JWT révoqué sur le worker A reste accepté par le worker B et après redémarrage. |
| `_FAILED_LOGINS` | `app/core/auth.py` | `dict[str, list[float]]` (IP + username) pour anti-brute-force (`/api/login`). | Un attaquant dispose de $5 \times N$ tentatives sur $N$ workers. |
| `_quota_limiter` | `app/core/audit.py` | Fenêtre glissante `deque[float]` par `user_id` (`USER_QUOTA_PER_MINUTE`). | Quotas contournables entre workers ; mémoire non bornée si milliers d'utilisateurs. |
| `_pending_approvals` | `app/main.py` | `dict[thread_id, {user_id, content_hash, equipment_id}]` pour `/api/approve`. | `/api/approve` échoue (`404`) si la requête est routée vers un autre worker que `/api/ask`. |
| `MemorySaver` | `app/agent/graph.py` | Checkpoints `LangGraph` des threads suspendus (`interrupt()`). | Reprise d'approbation humaine impossible sur un autre worker ou après redémarrage. |

---

## 2. Stratégies de persistance, TTL et concurrence recommandées

1. **Redis (recommandé pour `_REVOKED_JTIS`, `_FAILED_LOGINS`, `_quota_limiter`) :**
   - **`_REVOKED_JTIS` :** clé `maintidoc:revoked:{jti}` avec `SETEX` de TTL égal au temps restant avant `exp` du JWT (`<= SESSION_TTL_SECONDS`).
   - **`_FAILED_LOGINS` :** compteur atomique `INCR` + `EXPIRE 60` sur `maintidoc:login_fail:{ip}:{user}`.
   - **`_quota_limiter` :** `ZSET` Redis (sliding window) avec `ZREMRANGEBYSCORE` + `EXPIRE 65` sous transaction `MULTI/EXEC` ou script Lua atomique.
2. **PostgreSQL (recommandé pour `_pending_approvals` et Checkpointer LangGraph) :**
   - Remplacer `MemorySaver` par `PostgresSaver` (`langgraph-checkpoint-postgres`) utilisant la base `maintidoc-postgres` existante.
   - Stocker `_pending_approvals` dans une table dédiée (ou étendre `approvals`) avec `expires_at` (`TTL 300 s`) et mise à jour atomique `DELETE ... RETURNING` pour éviter toute double consommation concurrente.

---

## 3. Plan de migration & tests nécessaires avant activation multi-workers

1. Introduire un protocole `SessionRevocationStore` / `RateLimiterBackend` conservant l'implémentation mémoire par défaut pour les tests unitaires hors-ligne.
2. Ajouter `langgraph-checkpoint-postgres` et tester la reprise `interrupt()` entre deux instances FastAPI distinctes partageant la même base PostgreSQL.
3. Tester la concurrence sous charge (`pytest` + requêtes parallèles sur `/api/login`, `/api/approve`, `/api/logout`) avant d'augmenter `--workers`.
