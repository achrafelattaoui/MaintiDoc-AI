# MaintiDoc AI — Analyse des Causes Racines (Root Cause Analysis)

1. **ISS-01 (`feedback.js` / `sources.js` sans `credentials: "same-origin"` ni gestion `401`) :**
   - *Cause :* les modules Phase 10 (`sources.js`) et Phase 11 (`feedback.js`) ont été développés avant la Phase 17/Phase 2 (qui a activé l'authentification cookie persistante et `DEMO_MODE=false`).
   - *Impact :* lors d'une session expirée (`401`), l'utilisateur voyait uniquement un message d'erreur générique sans redirection vers la modale de connexion.
2. **ISS-02 (`orjson 3.13.0` / `pillow 13.0.0`) :**
   - *Cause :* `pip index versions` confirme que `3.13.0` (pour `orjson`) et `13.0.0` (pour `pillow`) sont les versions les plus récentes disponibles sur PyPI ; aucun correctif amont n'est encore publié.
3. **ISS-03 (Espace libre `C:` à `0,93 Go`) :**
   - *Cause :* `docker_data.vhdx` (`85,27 Go`) conserve les blocs alloués par les anciens builds/images tant qu'une compaction à froid (`wsl --shutdown` + `Optimize-VHD`) n'est pas autorisée.
4. **ISS-04 (`I001`, `UP017`, `UP035`, `UP012`) :**
   - *Cause :* imports non triés et usage de `datetime.timezone.utc` au lieu de l'alias Python 3.11 `datetime.UTC`.
