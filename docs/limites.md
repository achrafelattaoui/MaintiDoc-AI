# Limites connues du système MaintiDoc

Ce document recense les limites techniques, fonctionnelles et de sécurité de la version actuelle de démonstration (Parties 1 à 4).

## 1. Corpus documentaire restreint (document fictif unique)
- Le système est indexé sur un **unique document technique fictif** : `SAN-MAN-001` (version `1.1`, 9 pages, `legacy/Manuel_Maintenance_SAN_Projet_Integrateur.pdf`).
- Les réponses, tableaux d'alarmes et schémas visuels sont strictement bornés à ce manuel.
- Une incohérence volontaire de version existe dans le document source (couverture `1.1` vs annexe page 9 `1.0`) : l'agent la signale dans ses incertitudes lorsqu'elle est pertinente.

## 2. Aide documentaire sans diagnostic garanti
- MaintiDoc est un **assistant de recherche et de consultation documentaire** : il ne remplace pas l'expertise d'un technicien habilité ni les procédures constructeur officielles.
- Les observations visuelles (CLIP ViT-B/32 et VLM) reposent sur une **similarité visuelle qui ne vaut jamais certitude** (`similarité visuelle ≠ certitude`). Une photo de voyant seul nécessite toujours une confirmation par code d'alarme, modèle et contexte du panneau.
- Aucun contrôleur physique ni interface d'administration SAN n'est piloté par l'agent ; les opérations actives ou destructives (failover, suppression de LUN/volume, modification de zoning) sont bloquées par `risk_gate`.

## 3. Contrôle d'accès (RBAC) déclaratif côté client
- Les groupes d'habilitation (`techniciens_stockage`, `responsables`, etc.) sont **déclarés directement côté client** (formulaire web ou argument CLI) sans fournisseur d'identité (OIDC/SAML/JWT).
- Ce mécanisme sert uniquement à démontrer le pré-filtrage vectoriel et lexical par groupes (`access_groups`) dans PostgreSQL et le serveur MCP. Il ne constitue pas une authentification de production.

## 4. Jeton d'approbation HMAC généré dans le même processus
- Le jeton d'approbation à usage unique (lié à l'utilisateur, à l'équipement et au hash SHA-256 du brouillon) est généré par `mcp_server/security.py` au sein du **même processus applicatif Python** que l'orchestrateur après l'interruption `interrupt()` de LangGraph.
- Le LLM n'a jamais accès ni au secret HMAC ni à l'outil `create_ticket`, mais en production la signature et la validation devraient être isolées dans un service d'approbation distinct (avec authentification forte de l'opérateur).

## 5. Performance sur CPU uniquement
- L'inférence des modèles locaux (`qwen2.5:3b` pour le texte, `qwen2.5vl:3b` pour la vision) s'exécute à **100 % sur CPU** via Ollama, sans accélération GPU.
- La latence observée dépend fortement de l'état de chargement du modèle en mémoire (à froid : ~40–60 s ; à chaud : ~5–15 s). Un profil `CPU_DEMO` avec un budget de temps adapté (`120 s`) est utilisé par défaut.


## Idempotence des tickets

La clé d'idempotence est calculée à partir de : `user_id + equipment_id + title`.

**Comportement attendu** : deux brouillons distincts pour le même composant avec des titres
différents créent deux tickets distincts. Le rejeu d'un appel identique (même utilisateur,
même équipement, même titre) renvoie le ticket existant sans doublon.

**Limite documentée** : si deux opérateurs différents créent simultanément un ticket pour le
même équipement avec exactement le même titre synthétique, seul le premier appel réussit
(le second reçoit HTTP 409 ALREADY_EXISTS). En pratique, le titre est construit de manière
déterministe par le code depuis la question, ce cas est donc peu probable en démo.

Pour une idempotence stricte par brouillon (draft_id + content_hash), voir la feuille de route
d'amélioration future.
