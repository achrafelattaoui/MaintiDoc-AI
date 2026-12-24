# Workflow Agentique LangGraph (`app/agent/`)

Le graphe (`MaintiDocAgent`, `app/agent/graph.py`) utilise `MemorySaver` et `interrupt()` pour l'approbation humaine :

1. **`check_access`** : Vérifie la présence d'au moins un groupe autorisé côté serveur.
2. **`risk_gate`** : Contrôle déterministe (`app/agent/safety.py`) bloquant les actions interdites (failover, modification de zoning, arrêt contrôleur) sans aucun appel LLM.
3. **`analyze_request`** : Analyse d'image via `qwen2.5vl:3b` si une image est fournie, détection d'ambiguïté (`needs_clarification` pour photo de voyant ambiguë vs réponse directe pour schémas techniques).
4. **`retrieve`** : Recherche hybride RRF (dense + FTS + CLIP) filtrée par `user_groups`.
5. **`consult_history`** : Appel MCP `stdio` (`get_equipment_history`, `get_open_tickets`) si pertinent, borné à `AGENT_MAX_MCP_CALLS=3`.
6. **`build_answer`** : Détection déterministe hors-corpus (`detect_unanswerable_mismatch`), puis génération JSON structurée via Ollama (`num_predict=180`, top 3 extraits).
7. **`verify_evidence`** : Validation lexicale des citations (`app/rag/citations.py`).
8. **`human_approval`** : Interruption LangGraph (`interrupt()`) si un ticket est demandé ; génération du jeton HMAC-SHA256 uniquement après approbation explicite via `/api/approve`.
9. **`decide`** : Assemblage final de `AgentOutput`.
