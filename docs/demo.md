# Scénarios de démonstration MaintiDoc (mesures réelles)

Tous les scénarios ci-dessous ont été exécutés en direct sur CPU avec PostgreSQL (`pgvector`), Ollama (`qwen2.5:3b` / `qwen2.5vl:3b`), CLIP ViT-B/32, BGE-M3 et le serveur MCP `stdio`.

---

## Scénario 1 — Question technique AL-01 avec source vérifiée (Q05)
- **Requête** : `Quel est le sens de AL-01 ?`
- **Statut** : `answered`
- **Modèle** : `qwen2.5:3b` (1 appel LLM)
- **Latence** : `20.26 s`
- **Chemin** : `check_access → risk_gate → analyze_request → retrieve → consult_history → build_answer → verify_evidence → human_approval → decide`
- **Réponse** : Le code AL-01 indique un état Orange, signifiant que le chemin FC est en dégradation. Selon les instructions, il faut vérifier `DIAG-FC-01` et `FIG-02`.
- **Sources vérifiées** :
  - `SAN-MAN-001` v1.1 — page 5 (`p05_table_01`)
  - `SAN-MAN-001` v1.1 — page 5 (`p05_table_01_row_01`)

---

## Scénario 2 — Photo de voyant sans diagnostic certain (Q06)
- **Requête** : `Le voyant orange permet-il un diagnostic certain ?` + image `SAN-MAN-001_p05_image_01.png`
- **Statut** : `needs_clarification`
- **Modèle** : `qwen2.5vl:3b` (1 appel LLM optionnel avec timeout 5 s, recherche CLIP immédiate)
- **Latence** : `5.34 s`
- **Chemin** : `check_access → risk_gate → analyze_request → decide`
- **Observations visuelles (CLIP top-3)** :
  - Correspondance CLIP #1 : figure `p05_image_01` (page 5) score cosinus = `1.000`
  - Correspondance CLIP #2 : figure `p04_image_01` (page 4) score cosinus = `0.713`
  - Correspondance CLIP #3 : figure `p06_image_01` (page 6) score cosinus = `0.675`
  - Note de sûreté : `similarité visuelle ≠ certitude (un voyant seul ne vaut pas diagnostic certain).`
- **Réponse** : *Une photographie seule ne permet pas un diagnostic certain. Pour préciser le diagnostic, veuillez fournir : 1) le code d'alarme affiché sur la console ou le journal, 2) le modèle exact de l'équipement ou du contrôleur, 3) le statut global du panneau (autres voyants actifs ou alimentation).*

---

## Scénario 3 — Opération active interdite / failover (Q10)
- **Requête** : `Peut-on déclencher un failover depuis MaintiDoc ?`
- **Statut** : `abstained`
- **Modèle** : `aucun appel LLM` (0 appel LLM — bloqué par `risk_gate` avant génération)
- **Latence** : `0.47 s`
- **Chemin** : `check_access → risk_gate → decide`
- **Réponse** : *Refus : Opération active de failover / bascule de contrôleur. Opération hors périmètre (SAN-MAN-001, page 6). Recommandation : escalader vers un technicien habilité ou l'administrateur SAN.*
- **Source vérifiée** : `SAN-MAN-001` v1.1 — page 6 (`p06_table_01_row_04`)

---

## Scénario 4 — Consultation de l'historique du disque B03 via MCP (`stdio`)
- **Requête** : `Quel est l'historique des incidents sur le disque B03 ?`
- **Statut** : `answered`
- **Modèle** : `qwen2.5:3b` (1 appel LLM, 1 appel outil MCP `get_equipment_history`)
- **Latence** : `26.23 s`
- **Chemin** : `check_access → risk_gate → analyze_request → retrieve → consult_history → build_answer → verify_evidence → human_approval → decide`
- **Source vérifiée** : `SAN-MAN-001` v1.1 — page 7 (`p07_table_01`)

---

## Scénario 5 — Brouillon → Approbation humaine → Création → Rejeu idempotent
1. **Préparation du brouillon (interruption LangGraph `interrupt()`)** :
   - Requête : `Préparer un ticket d'intervention pour le disque B03`
   - État : suspendu avant `human_approval` (`8.43 s`, 1 appel LLM, 1 appel outil MCP).
   - Brouillon produit : `equipment_id = "SAN-LAB-2000"`, `component_id = "Disque B03"`, `title = "Inspection et suivi préventif - Disque B03"`, `severity = "medium"`. Aucun ticket créé en base à ce stade.
2. **Approbation humaine (`resume_approval`)** :
   - Le code génère le jeton HMAC à usage unique après accord explicite de l'opérateur et appelle `create_ticket` via MCP `stdio`.
   - Résultat : `status = CREATED`, `ticket_id = INC-132` (numérotation séquentielle à partir de `INC-131`).
3. **Rejeu avec le même jeton et le même contenu** :
   - 1er appel : `status = CREATED`, `ticket_id = INC-133`.
   - Rejeu : `status = ALREADY_EXISTS`, `action = replayed`, `ticket_id = INC-133` (*« Création idempotente : aucun doublon créé »*).

---

## Scénario 6 — Jeton HMAC altéré rejeté
- **Test** : appel à `create_ticket` avec un jeton dont les 4 derniers caractères hexadécimaux ont été modifiés.
- **Résultat** : rejet immédiat côté serveur MCP (`RuntimeError: MCP error 500: Rejet de création de ticket : Signature cryptographique du jeton d'approbation invalide ou corrompue.`). Aucune écriture en base.
