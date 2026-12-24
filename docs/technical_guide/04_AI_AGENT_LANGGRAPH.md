# 04 — Agent AI et LangGraph

### A. Présentation
- **Objectif :** Orchestrer de manière déterministe, bornée et traçable le raisonnement de l'assistant technique MaintiDoc AI : contrôle d'accès, garde-fou de sécurité, analyse de requête, recherche hybride, consultation d'historique, génération LLM, vérification des citations et validation humaine.
- **Rôle dans MaintiDoc AI :** Cerveau décisionnel garantissant qu'aucune action dangereuse n'est exécutée automatiquement et qu'aucune réponse non fondée n'est présentée comme certaine.
- **Technologies utilisées :** LangGraph (`StateGraph`, `MemorySaver`, `interrupt()`, `Command(resume=...)`), Pydantic (`AgentState`, `AgentOutput`), YAML (`prompts/`).

### B. Arborescence
- `app/agent/graph.py`
- `app/agent/nodes.py`
- `app/agent/state.py`
- `app/agent/safety.py`
- `app/agent/prompts.py`
- `app/agent/tools.py`
- `app/agent/llm.py`
- `prompts/answer_v1.yaml`, `prompts/evidence_check_v1.yaml`, `prompts/visual_analysis_v1.yaml`

### C. Tableau des fichiers
| Fichier | Chemin exact | Rôle & Classes/fonctions clés | Appelants / Appelés |
|---|---|---|---|
| **Graphe LangGraph** | `app/agent/graph.py` | `build_maintidoc_graph` (@L109), `MaintiDocAgent` (@L208 : `run`, `resume_approval`), 7 fonctions de routage (`route_after_*` @L20–L81) | Appelé par `app/main.py` et `scripts/ask.py` ; appelle `AgentNodes` |
| **Nœuds** | `app/agent/nodes.py` | `AgentNodes` (@L36) : `check_access` (@L94), `risk_gate` (@L134), `analyze_request` (@L240), `retrieve` (@L364), `consult_history` (@L426), `build_answer`, `verify_evidence`, `human_approval`, `decide` | Appelé par `graph.py` ; appelle `safety.py`, `search.py`, `tools.py`, `llm.py`, `citations.py` |
| **États** | `app/agent/state.py` | `AgentState` (@L90), `AgentOutput` (@L57), `CitationItem` (@L10), `TicketDraft` (@L44), `ExecutionMetadata` (@L23), `EvidenceEntry` (@L75) | Utilisé par `graph.py`, `nodes.py`, `main.py` |
| **Sécurité agentique** | `app/agent/safety.py` | `SafetyVerdict` (@L11), `evaluate_risk_gate` (@L66), `detect_prompt_injection` (@L132), `evaluate_pre_retrieval_safety` (@L198), `evaluate_post_generation_safety` (@L244) | Appelé par `AgentNodes.risk_gate` |
| **Prompts** | `app/agent/prompts.py` | `PromptTemplate` (@L12), `PromptRegistry` (@L27 : `get_prompt`, `get_prompt_version`) | Charge `prompts/*.yaml` ; appelé par `nodes.py` |
| **Outils** | `app/agent/tools.py` | `HistoryItem` (@L11), `HistoryTool` (@L26), `MockHistoryTool` (@L39) | Appelé par `consult_history` dans `nodes.py` |
| **Client LLM** | `app/agent/llm.py` | `LLMClient` (@L35), `OllamaClient` (@L64), `FakeLLM` (@L257) | Appelé par `nodes.py` (`build_answer`, `analyze_request`) |

### D. Explication du fonctionnement (Ordre réel d'exécution)
1. **`check_access` (`nodes.py:94`) :** Vérifie que `user_groups` n'est pas vide ; sinon abstention immédiate (`route_after_access` -> `decide`).
2. **`risk_gate` (`nodes.py:134`) :** Exécute `evaluate_risk_gate()` et `detect_prompt_injection()`. Bloque de manière déterministe les actions hors périmètre (ex. failover, suppression, zoning) sans appeler le LLM (`route_after_risk_gate` -> `decide`).
3. **`analyze_request` (`nodes.py:240`) :** Détecte si une image est fournie, si une création de ticket est demandée, ou si la question est ambiguë (`needs_clarification`).
4. **`retrieve` (`nodes.py:364`) :** Appelle `HybridRrfSearcher.search(...)` avec `user_groups`. En cas de manque de preuves, abstention contrôlée.
5. **`consult_history` (`nodes.py:426`) :** Appelle `HistoryTool.search_history(...)` pour enrichir le contexte avec les incidents passés.
6. **`build_answer` :** Formate le prompt (`PromptRegistry`), appelle `OllamaClient.generate(...)` (ou `FakeLLM` en test/mock) avec budget max (`AGENT_MAX_LLM_CALLS=6`).
7. **`verify_evidence` :** Vérifie chaque citation (`validate_citations` dans `app/rag/citations.py`, seuil `0,25`). Si une citation est non soutenue, elle est retirée et signalée dans `uncertainties` ; possibilité d'une reformulation contrôlée (`AGENT_MAX_REFORMULATIONS=1`).
8. **`human_approval` (conditionnel) :** Uniquement si un ticket est demandé (`needs_human_approval`), appelle `interrupt()` de LangGraph (checkpointer `MemorySaver`) et suspend le graphe jusqu'à `resume_approval(thread_id, approved, approval_token)`.
9. **`decide` :** Assemble le `AgentOutput` final (`status`, `answer`, `citations`, `proposed_action`, `uncertainties`, `metadata`).

### E. Relations entre fichiers
`app/main.py` → `MaintiDocAgent.run()` (`graph.py`) → `AgentNodes` (`nodes.py`) → `[safety.py, search.py, tools.py, prompts.py, llm.py, citations.py]` → `AgentOutput` (`state.py`).

### F. Flux de données (Scénario détaillé)
`Question ("Quel est le sens de AL-01 ?")` → `POST /api/ask` → `MaintiDocAgent.run()` → `check_access` (OK) → `risk_gate` (autorisé) → `analyze_request` (texte seul) → `retrieve` (`HybridRrfSearcher` -> chunks `SAN-MAN-001` p.5) → `consult_history` → `build_answer` (`OllamaClient` `qwen2.5:3b`) → `verify_evidence` (`overlap >= 0,25`) → `decide` → `AgentOutput` → UI / Telegram.

### G. Comment retrouver une fonction
- Graphe & transitions : `build_maintidoc_graph` dans [app/agent/graph.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/graph.py#L109).
- Garde-fou déterministe : `evaluate_risk_gate` dans [app/agent/safety.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/safety.py#L66).

### H. Comment tester cette partie
```powershell
.venv\Scripts\python.exe -m pytest tests\test_agent.py tests\test_alarm_routing.py -q
```

### I. Questions possibles du professeur
1. **Que décide le code vs que décide le LLM dans votre agent ?** Le code décide du RBAC, du `risk_gate`, du routage du graphe, des budgets (appels/timeouts), de la vérification des citations (`0,25`) et de l'`interrupt()` humain ; le LLM décide uniquement de la formulation de la réponse à partir du contexte récupéré.
2. **Comment fonctionne `interrupt()` dans LangGraph ?** `MemorySaver` sauvegarde l'état du graphe par `thread_id` ; lorsque `human_approval` appelle `interrupt()`, le graphe s'interrompt et retourne un brouillon de ticket, puis reprend via `Command(resume=...)` après validation humaine.
3. **Comment gérez-vous les questions dangereuses comme le failover ?** `evaluate_risk_gate()` dans `safety.py` détecte l'opération active hors périmètre et court-circuite vers `decide` avec `abstained` sans aucun appel LLM.
4. **Que fait `verify_evidence` si le LLM cite une page qui ne soutient pas sa phrase ?** `LexicalOverlapEvaluator` calcule le chevauchement lexical ; si `< 0,25`, la citation est retirée et ajoutée dans `uncertainties`.
5. **Comment évitez-vous les boucles infinies dans LangGraph ?** `_check_budget()` vérifie `AGENT_MAX_LLM_CALLS` (6), `AGENT_MAX_TOOL_CALLS` (3), `AGENT_MAX_REFORMULATIONS` (1) et le timeout global (`effective_agent_timeout`).
6. **Où sont stockés les prompts système ?** Dans `prompts/*.yaml` (`answer_v1.yaml`, `evidence_check_v1.yaml`, `visual_analysis_v1.yaml`), chargés par `PromptRegistry`.
7. **Que se passe-t-il en cas d'injection de prompt dans la question ?** `detect_prompt_injection()` dans `safety.py` l'intercepte dès `risk_gate`.
8. **La mémoire `MemorySaver` survit-elle à un redémarrage du serveur ?** Non, `MemorySaver` est en mémoire processus ; la persistance durable des tickets/approbations et sessions est assurée dans PostgreSQL.
9. **Pourquoi `consult_history` est-il un nœud séparé ?** Pour séparer la recherche documentaire statique (manuel SAN) de la consultation des incidents passés (`tickets`).
10. **Où est défini le schéma de sortie `AgentOutput` ?** Dans [app/agent/state.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/state.py#L57).
