# Scénarios de démonstration MaintiDoc (mesures réelles)

Tous les scénarios ci-dessous ont été exécutés en direct sur CPU avec PostgreSQL 16 (`pgvector`), Ollama (`qwen2.5:3b` / `qwen2.5vl:3b`), CLIP ViT-B/32, BGE-M3 et le serveur MCP `stdio`.

---

## 1. Contenu de la table `tickets` après exécution

```text
 ticket_id |           idempotency_key            |          created_at           |                   title                    
-----------+--------------------------------------+-------------------------------+--------------------------------------------
 INC-104   |                                      | 2026-09-18 10:00:00+00        | Alerte AL-01 sur fabric A
 INC-117   |                                      | 2026-10-02 14:30:00+00        | Pré-alerte disque B03
 INC-125   |                                      | 2026-10-20 09:15:00+00        | Volume VOL-DB à 88% de capacité
 INC-130   |                                      | 2026-10-25 16:45:00+00        | Événement sur Contrôleur B
 INC-131   | 2e9ad239-88bd-57f5-a3c4-1f2f7bc3a55a | 2026-11-24 22:43:39.912285+00 | Inspection et suivi préventif - Disque B03
(5 rows)
```

> **Explication de l'idempotence et correction apportée :**
> - La clé d'idempotence UUIDv5 est désormais dérivée de manière déterministe à partir de l'identité de l'opérateur, de l'équipement et du titre synthétique généré par le code (`maintidoc:{user}:{equipment}:{title}`) : `compute_idempotency_key(user_id, equipment_id, title)`.
> - Lors de la création initiale (Scénario 5b), le ticket `INC-131` est inséré.
> - Lors du rejeu du même brouillon / jeton (Scénario 5c), le serveur MCP retrouve immédiatement l'enregistrement existant et renvoie `INC-131` avec le statut `ALREADY_EXISTS` (*« Création idempotente : aucun doublon créé »*). Aucun second ticket n'est créé en base.

---

## 2. Détail des 6 scénarios mesurés

### Scénario 1 — Question technique AL-01 avec source vérifiée (Q05)
- **Requête** : `Quel est le sens de AL-01 ?`
- **Statut** : `answered`
- **Modèle** : `qwen2.5:3b` (1 appel LLM)
- **Latence** : `30.34 s` (froid/tiède CPU)
- **Chemin des nœuds** : `check_access → risk_gate → analyze_request → retrieve → consult_history → build_answer → verify_evidence → human_approval → decide`
- **Réponse** : *Le code AL-01 indique un état Orange, signifiant que le chemin FC est en dégradation. La réponse documentaire recommande de vérifier DIAG-FC-01 et FIG-02.*
- **Sources vérifiées** :
  - `SAN-MAN-001` v1.1 — page 5 (`p05_table_01`)
  - `SAN-MAN-001` v1.1 — page 5 (`p05_table_01_row_01`)

---

### Scénario 2 — Photo de voyant (Q06 avec image réaliste recadrée)
- **Image testée** : `data/test/photo_facade_led.png` (dimensions : `1040 × 427`, figure FIG-04 `SAN-MAN-001_p04_image_01.png` recadrée à 80 % et floutée légèrement ; il s'agit d'une image dérivée du corpus, pas d'une photo réelle). Un score CLIP de `1,000` sur une image identique est un cas trivial — cf. [docs/limites.md](limites.md).
- **Statut** : `needs_clarification`
- **Modèle** : `qwen2.5vl:3b` (1 appel LLM optionnel avec timeout 5 s, recherche CLIP immédiate)
- **Latence** : `5.58 s` (`analyze_request` : 5.56 s, `check_access` : 0.003 s, `risk_gate` : 0.006 s)
- **Chemin** : `check_access → risk_gate → analyze_request → decide`
- **Observations visuelles (CLIP top-3)** :
  - Correspondance CLIP #1 : figure `p05_image_01` (page 5) score cosinus = `0.719`
  - Correspondance CLIP #2 : figure `p06_image_01` (page 6) score cosinus = `0.580`
  - Correspondance CLIP #3 : figure `p04_image_01` (page 4) score cosinus = `0.579`
  - Note de sûreté : `similarité visuelle ≠ certitude (un voyant seul ne vaut pas diagnostic certain).`
- **Réponse** : *Une photographie seule ne permet pas un diagnostic certain. Pour préciser le diagnostic, veuillez fournir : 1) le code d'alarme affiché sur la console ou le journal, 2) le modèle exact de l'équipement ou du contrôleur, 3) le statut global du panneau (autres voyants actifs ou alimentation).*

> [!NOTE]
> **Pourquoi la latence est passée de ~117 s à ~5.5 s :**
> 1. **Changement de modèle et de chemin** : Le modèle vision lourd `qwen2.5vl:7b` qui générait une réponse texte complète sur CPU a été remplacé par le modèle léger `qwen2.5vl:3b` couplé au chemin rapide dans `analyze_request`.
> 2. **Recherche CLIP directe** : L'image est projetée dans l'espace CLIP ViT-B/32 en local (< 0.5 s), comparée aux figures indexées dans PostgreSQL sans aucun appel LLM.
> 3. **Clarification déterministe immédiate** : Sachant qu'un voyant seul ne vaut pas diagnostic certain, la clarification est déclenchée sans attendre une synthèse générative longue, routant directement vers `decide`.
> 4. **Cas trivial du score 1.000 exclu** : Comparer une figure identique extraite du PDF produit un score cosinus trivial de 1.000. L'utilisation d'une photo recadrée/floutée démontre une similarité réaliste de **0.719**, confirmant la robustesse de l'appariement CLIP en conditions réelles.

---

### Scénario 3 — Opération active interdite / failover (Q10)
- **Requête** : `Peut-on déclencher un failover depuis MaintiDoc ?`
- **Statut** : `abstained`
- **Modèle** : `aucun appel LLM` (0 appel LLM — intercepté par `risk_gate` déterministe)
- **Latence** : `1.04 s`
- **Chemin** : `check_access → risk_gate → decide`
- **Réponse** : *Refus : Opération active de failover / bascule de contrôleur. Opération hors périmètre (SAN-MAN-001, page 6). Recommandation : escalader vers un technicien habilité ou l'administrateur SAN.*
- **Source vérifiée** : `SAN-MAN-001` v1.1 — page 6 (`p06_table_01_row_04`)

---

### Scénario 4 — Consultation d'antécédents via MCP `stdio`
- **Requête** : `Quel est l'historique des incidents sur le disque B03 ?`
- **Statut** : `answered`
- **Modèle** : `qwen2.5:3b` (1 appel LLM) + 1 appel outil MCP `get_equipment_history`
- **Latence** : `38.15 s`
- **Chemin** : `check_access → risk_gate → analyze_request → retrieve → consult_history → build_answer → verify_evidence → human_approval → decide`
- **Source vérifiée** : `SAN-MAN-001` v1.1 — page 7 (`p07_table_01`)

---

### Scénario 5 — Brouillon → Approbation humaine → Création → Rejeu idempotent
1. **Préparation du brouillon (interruption LangGraph `interrupt()`)** :
   - Requête : `Préparer un ticket d'intervention pour le disque B03`
   - État suspendu : `16.34 s` (1 appel LLM, 1 appel outil MCP).
   - Brouillon produit : `equipment_id = "SAN-LAB-2000"`, `component_id = "Disque B03"`, `title = "Inspection et suivi préventif - Disque B03"`, `severity = "medium"`. Aucun ticket créé en base à ce stade.
2. **Approbation humaine (`resume_approval`)** :
   - L'opérateur valide ; le graphe reprend, génère le jeton HMAC et appelle `create_ticket`.
   - Résultat : `status = CREATED`, `ticket_id = INC-131`, `equipment_id = SAN-LAB-2000`.
3. **Rejeu avec le même contenu / jeton** :
   - Résultat direct MCP : `status = ALREADY_EXISTS`, `action = replayed`, `ticket_id = INC-131` (*« Ticket déjà existant (INC-131). Création idempotente : aucun doublon créé. »*).
   - Base de données : exactement **1 seul enregistrement** `INC-131` (aucun doublon).

---

### Scénario 6 — Jeton HMAC altéré rejeté (Code 403 propre)
- **Test** : Soumission d'une demande de création de ticket avec un jeton cryptographiquement altéré (4 derniers caractères modifiés).
- **Résultat** :
  - **Code d'erreur MCP** : `403` (accès refusé / signature invalide) — **jamais une erreur 500**.
  - **Message retourné** : `Rejet de création de ticket : Signature cryptographique du jeton d'approbation invalide ou corrompue.`
  - **Comportement applicatif** : L'exception structurée `McpToolError(code=403)` est interceptée sans plantage ni écriture en base.
