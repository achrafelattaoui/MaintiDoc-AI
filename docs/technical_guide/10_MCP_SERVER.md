# 10 — Serveur MCP & Workflow Human-in-the-Loop (HITL)

## A. Objectif de cette partie
Exposer des outils industriels structurés (consultation de l'historique équipement, consultation des tickets ouverts, création de tickets de maintenance) via le protocole **MCP (Model Context Protocol)** en imposant une validation humaine cryptographique (**Human-in-the-Loop**) avant toute action d'écriture (`create_ticket`).

## B. Fonctionnement détaillé
1. **Trois outils MCP** exposés par `McpServer` (`mcp_server/server.py`) :
   - `get_equipment_history` (`GetEquipmentHistoryArgs@L33`, `_get_equipment_history@L262`) : lecture seule.
   - `get_open_tickets` (`GetOpenTicketsArgs@L39`, `_get_open_tickets@L301`) : lecture seule.
   - `create_ticket` (`CreateTicketArgs@L44`, `_create_ticket@L337`) : écriture protégée par approbation humaine.
2. **Sécurité cryptographique & Idempotence** (`mcp_server/security.py`) :
   - `compute_content_hash@L50` calcule l'empreinte des arguments du ticket.
   - `compute_idempotency_key@L56` empêche la création de doublons lors de réessais.
   - `generate_approval_token@L68` signe un jeton d'approbation HMAC via `MCP_APPROVAL_SECRET` (`get_approval_secret@L23`).
   - `verify_approval_token@L105` vérifie la signature, l'expiration et la correspondance exacte avec le hash du contenu approuvé (impossible de modifier le ticket après validation).
   - `hash_token_identifier@L176` évite de stocker le token brut en clair dans la table `approvals`.
3. **Intégration LangGraph & API** : lorsque l'agent décide de créer un ticket, le graphe s'interrompt (`status="approval_required"`) et attend la confirmation humaine via `POST /api/tickets/approve` (`approve_ticket` dans `app/main.py`).

## C. Étapes d'exécution d'une création de ticket
1. L'utilisateur demande la création d'un ticket de maintenance dans le chat.
2. L'agent LangGraph prépare l'appel à `create_ticket` et génère une demande d'approbation (`content_hash` + `approval_token`).
3. L'API retourne une réponse demandant confirmation à l'utilisateur dans l'interface web.
4. L'utilisateur clique sur « Approuver » -> `POST /api/tickets/approve`.
5. `McpServer.execute_tool@L178` appelle `verify_approval_token@L105`, puis `_create_ticket@L337` insère le ticket dans PostgreSQL (`tickets`, `approvals`).

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `mcp_server/server.py` | Implémentation du serveur MCP (JSON-RPC stdio + exécution des outils) |
| `mcp_server/security.py` | Secrets HMAC, hash de contenu, clé d'idempotence, tokens d'approbation |
| `db/migrations/006_mcp_tickets_and_approvals.sql` | Tables PostgreSQL `tickets` et `approvals` |
| `app/main.py` | Endpoint `POST /api/tickets/approve` (`approve_ticket`) |
| `scripts/ask.py` | Support CLI de l'approbation humaine (`handle_human_approval@L71`) |

## E. Classes et fonctions importantes
- `mcp_server/security.py` : `get_approval_secret@L23`, `compute_content_hash@L50`, `compute_idempotency_key@L56`, `generate_approval_token@L68`, `verify_approval_token@L105`, `hash_token_identifier@L176`.
- `mcp_server/server.py` : `GetEquipmentHistoryArgs@L33`, `GetOpenTicketsArgs@L39`, `CreateTicketArgs@L44`, `get_db_connection@L54`, `log_metadata@L72`, `McpServer@L83` (`handle_request@L89`, `execute_tool@L178`, `_get_equipment_history@L262`, `_get_open_tickets@L301`, `_create_ticket@L337`), `run_stdio_server@L465`.

## F. Relations entre fichiers et communications
- Le graphe LangGraph (`app/agent/`) communique avec `McpServer` pour exécuter les outils métier.
- `McpServer` lit et écrit dans PostgreSQL via `get_db_connection@L54`.
- `app/main.py` sert de passerelle HTTP pour valider l'approbation humaine depuis le frontend.

## G. Technologies utilisées
- **MCP (Model Context Protocol)** en mode stdio (`run_stdio_server`).
- **Pydantic** pour la validation stricte des schémas d'arguments (`GetEquipmentHistoryArgs`, `GetOpenTicketsArgs`, `CreateTicketArgs`).
- **HMAC / SHA-256** pour l'intégrité des jetons d'approbation.
- **PostgreSQL** (`tickets`, `approvals`).

## H. Tests qui valident cette partie
- Tests unitaires MCP, sécurité des tokens, idempotence et HITL dans `tests/` (inclus dans les `203 passed` de `pytest -m "not integration"`).
- Présence vérifiée en base live : 4 enregistrements dans la table `tickets`.

## I. Questions probables du professeur (Soutenance)
1. **Qu'est-ce que MCP et quel est son intérêt dans MaintiDoc AI ?**
   Le Model Context Protocol standardise l'exposition d'outils métier (historique, tickets) à un agent IA en séparant clairement le raisonnement LLM de l'exécution contrôlée en base.
2. **Pourquoi imposer un mécanisme Human-in-the-Loop sur `create_ticket` et pas sur `get_open_tickets` ?**
   `get_open_tickets` et `get_equipment_history` sont des lectures sans effet de bord ; `create_ticket` modifie l'état du système de maintenance et doit être validé par un humain.
3. **Comment empêchez-vous qu'un ticket soit modifié entre la demande d'approbation et son exécution ?**
   `compute_content_hash` calcule le hash des paramètres du ticket et l'intègre au jeton signé par `generate_approval_token` ; `verify_approval_token` rejette toute divergence.
4. **À quoi sert `compute_idempotency_key` ?**
   À garantir qu'un double clic ou une relance réseau ne crée pas deux tickets identiques en base PostgreSQL.
5. **Pourquoi hacher le jeton avec `hash_token_identifier` avant de le journaliser/stocker ?**
   Pour éviter qu'une fuite de logs ou de table d'audit ne permette de rejouer un jeton d'approbation valide.
6. **Que se passe-t-il si `MCP_APPROVAL_SECRET` n'est pas configuré en production ?**
   `get_approval_secret` applique les règles de sécurité configurées pour bloquer l'utilisation de secrets faibles en environnement de production.
7. **Comment l'agent LangGraph gère-t-il la pause d'approbation ?**
   Il retourne un état intermédiaire indiquant qu'une approbation est requise ; l'exécution ne reprend qu'après réception du jeton validé sur `/api/tickets/approve`.
8. **Comment les arguments envoyés par le LLM sont-ils validés ?**
   Par des modèles Pydantic (`CreateTicketArgs`, etc.) avant toute requête SQL.
9. **Peut-on tester le workflow HITL sans l'interface web ?**
   Oui, via le script CLI `scripts/ask.py` qui implémente `handle_human_approval`.
10. **Où sont persistés les tickets et leurs preuves d'approbation ?**
    Dans les tables `tickets` et `approvals` ajoutées par `db/migrations/006_mcp_tickets_and_approvals.sql`.
