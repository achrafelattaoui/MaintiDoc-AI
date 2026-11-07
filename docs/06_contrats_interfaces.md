# 06 - Spécification des Contrats d'Interfaces et Schémas de Données

Ce document formalise les contrats d'échanges, les schémas de données et les spécifications d'API unifiant les composants de **MaintiDoc** (FastAPI, Qdrant, Serveur MCP, LangGraph et Token d'approbation).

---

## 1. Contrats d'Interface FastAPI (Entrées / Sorties Applicatives)

### 1.1 Requête Utilisateur Multimodale (`POST /api/v1/chat/query`)
Format : `multipart/form-data` (pour supporter le téléversement binaire d'images sans encodage base64 verbeux).

```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "equipment_id": "PUMP-401A",
  "query_text": "Quelle est la cause d'une fuite au niveau du presse-étoupe ?",
  "image_file": "(binaire JPEG/PNG optionnel, max 1024x1024 normalisé)"
}
```
*En-tête HTTP obligatoire :* `Authorization: Bearer <JWT>` contenant les claims `user_id` et `groups: ["techniciens_pompes"]`.

### 1.2 Réponse Structurée de Synthèse Documentaire
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "COMPLETED",
  "response_text": "D'après le manuel d'atelier, une fuite au niveau du presse-étoupe de la pompe centrifuge résulte généralement d'une usure du tressage ou d'un défaut de serrage de la fouloir...",
  "citations": [
    {
      "citation_id": "CIT-001",
      "document_id": "MAN-PUMP-CENTRIF-V2.pdf",
      "document_title": "Manuel de Maintenance Pompes Série C",
      "page_number": 42,
      "figure_id": "FIG-4.2",
      "figure_caption": "Vue en coupe du presse-étoupe et tresse PTFE",
      "image_url": "/api/v1/assets/figures/fig_pump_42_4_2.png",
      "confidence_score": 0.94
    }
  ],
  "ticket_proposal": null,
  "execution_metrics": {
    "llm_calls": 2,
    "mcp_calls": 1,
    "total_latency_ms": 4820
  }
}
```

---

## 2. Schéma du Payload Vectoriel Qdrant

Chaque point inséré dans les collections Qdrant (`pompes_collection`, `compresseurs_collection`) dispose d'un vecteur dense (1024 dim - BGE-M3), d'un vecteur sparse (lexical) et d'un payload normalisé :

```json
{
  "id": "e3b0c442-98fc-1c14-9af0-2b3bc6b65f32",
  "vector": {
    "dense": [0.0124, -0.0451, "...", 0.0891],
    "sparse": {
      "indices": [1042, 5903, 12094],
      "values": [0.42, 0.89, 0.15]
    }
  },
  "payload": {
    "doc_id": "MAN-PUMP-CENTRIF-V2.pdf",
    "equipment_family": "pompes",
    "access_group": "techniciens_pompes",
    "page_number": 42,
    "chunk_index": 3,
    "is_figure": true,
    "figure_id": "FIG-4.2",
    "figure_caption": "Vue en coupe du presse-étoupe et tresse PTFE",
    "minio_object_key": "figures/pompes/MAN-PUMP-CENTRIF-V2_p42_fig4-2.png",
    "text_content": "La fouloir de presse-étoupe doit être serrée progressivement pour assurer une étanchéité sans échauffement excessif...",
    "license_type": "CC-BY-SA-4.0",
    "indexed_at": "2026-11-01T10:00:00Z"
  }
}
```

> **Contrainte RBAC :** Le filtre de requête Qdrant applique impérativement :
> `{"must": [{"key": "access_group", "match": {"any": user_groups}}]}`.

---

## 3. Schéma des Outils MCP (Model Context Protocol)

Le serveur MCP expose les 3 fonctions d'accès et d'action sur le système de GMAO simulé :

### 3.1 `get_equipment_history`
- **Description :** Retourne les 5 dernières interventions techniques sur l'équipement.
- **Paramètres :**
  - `equipment_id` (string, requis) : Identifiant normé de la machine (ex. `PUMP-401A`, `COMP-102B`).
- **Schéma de Réponse :**
  ```json
  {
    "equipment_id": "PUMP-401A",
    "history": [
      {
        "intervention_id": "INT-2026-081",
        "date": "2026-09-14",
        "technician_id": "TECH-12",
        "nature": "Remplacement garniture mécanique",
        "hours_meter": 4200,
        "status": "CLOSED"
      }
    ]
  }
  ```

### 3.2 `get_open_tickets`
- **Description :** Liste les tickets d'incidents non résolus sur l'équipement concerné.
- **Paramètres :**
  - `equipment_id` (string, requis).
- **Schéma de Réponse :**
  ```json
  {
    "equipment_id": "PUMP-401A",
    "open_tickets": [
      {
        "ticket_id": "TICK-2026-8802",
        "created_at": "2026-11-05T08:30:00Z",
        "severity": "MEDIUM",
        "title": "Vibration anormale palier côté accouplement",
        "status": "IN_PROGRESS"
      }
    ]
  }
  ```

### 3.3 `create_ticket`
- **Description :** Enregistre un nouvel ordre de travail dans la GMAO après validation humaine explicite.
- **Paramètres :**
  - `equipment_id` (string, requis)
  - `title` (string, max 120 car., requis)
  - `description` (string, max 2000 car., requis)
  - `severity` (enum: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`, requis)
  - `approval_token` (string HMAC signé, requis)
  - `idempotency_key` (UUIDv5, requis)
- **Schéma de Réponse :**
  ```json
  {
    "status": "CREATED",
    "ticket_id": "TICK-2026-9041",
    "idempotency_key": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "created_at": "2026-11-07T14:22:10Z"
  }
  ```

---

## 4. Spécification Cryptographique de l'Approval Token et de l'Idempotence

Le jeton d'approbation scelle l'intention utilisateur sans dépendre d'un état volatile en mémoire :

$$\text{Payload} = \text{user\_id} \parallel \text{equipment\_id} \parallel \text{SHA256}(\text{title} \parallel \text{description}) \parallel \text{timestamp\_expiry}$$

$$\text{approval\_token} = \text{Base64Url}(\text{Payload}) \mathbin{\Vert} \text{HMAC-SHA256}(K_{\text{secret}}, \text{Payload})$$

- **Durée de validité :** 900 secondes (15 minutes).
- **Dérivation de la clé d'idempotence :**
  $$\text{idempotency\_key} = \text{UUIDv5}(\text{Namespace\_DNS}, \text{approval\_token})$$
- **Règle de validation MCP :**
  1. Vérification de la signature HMAC avec la clé secrète partagée.
  2. Vérification que $\text{timestamp\_expiry} > \text{now()}$.
  3. Vérification dans la table `audit_idempotency` de PostgreSQL : si `idempotency_key` existe déjà, retourner le ticket existant avec le code statut `DUPLICATE_IGNORED` sans réécrire.

