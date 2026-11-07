# 01 - Cadrage du Projet MaintiDoc

## 1. Description Générale
**MaintiDoc** est un assistant documentaire multimodal et agentique conçu pour assister les techniciens de maintenance industrielle sur site. Le système permet d'interroger la documentation technique complexe (manuels constructeurs, guides de dépannage, schémas de tuyauterie et instrumentation P&ID, éclatés mécaniques), d'analyser visuellement des photographies de panneaux de commande ou de plaques signalétiques, de consulter l'historique d'intervention via le protocole MCP (*Model Context Protocol*), et d'initier la rédaction assistée d'un ticket d'incident dans la GMAO (*Gestion de Maintenance Assistée par Ordinateur*).

> [!IMPORTANT]
> **Avertissement Opérationnel et Légal :**
> MaintiDoc est strictement un système d'aide à la consultation documentaire et à la préparation administrative.
> - Le système ne pilote, n'actionne et ne télécommande aucun équipement physique ni automate programmable (PLC/SCADA).
> - Le système ne garantit en aucun cas l'exactitude des diagnostics ni la complétude des procédures de dépannage proposées.
> - L'utilisation de MaintiDoc ne dispense en aucun cas du respect strict des protocoles de sécurité industrielle, notamment les procédures de consignation électrique, fluidique et mécanique (LOTO - *Lockout / Tagout*).
> - Seul un technicien humain habilité et qualifié demeure responsable des décisions prises et des opérations exécutées sur les installations.

---

## 2. Périmètre Applicatif et Matériel

### 2.1 Équipements Cibles
Le système restreint son périmètre opérationnel initial à deux familles d'équipements industriels :
- **Famille A : Pompes centrifuges** (garnitures mécaniques, roulements, hydraulique, lignage moteur-pompe, cavitation).
- **Famille B : Compresseurs d'air industriels** (étages à vis ou à pistons, séparateurs d'huile, refroidisseurs, vannes de régulation, filtres).

### 2.2 Corpus Documentaire
- **Volume initial :** 30 à 50 documents techniques représentatifs (manuels d'utilisation, guides d'atelier, nomenclatures de pièces détachées, fiches de sécurité, schémas électriques et P&ID).
- **Nature :** Données synthétiques ou libres de droits (licences permissives Open Source / Creative Commons / manuels constructeurs déclassifiés).
- **Format source :** Fichiers PDF textuels natifs, schémas vectoriels, et scans avec passages basse résolution nécessitant une reconnaissance optique de caractères (OCR).
- **Données personnelles :** Aucune donnée à caractère personnel (RGPD) n'est incluse ; les matricules d'opérateurs, identifiants d'équipements et tickets d'incidents sont strictement fictifs.

---

## 3. Personas et Groupes d'Accès (RBAC)

L'accès à l'information et aux fonctionnalités est gouverné par un contrôle d'accès basé sur les rôles (*Role-Based Access Control* - RBAC) :

| Rôle / Groupe d'accès | Droits Documentaires | Outils MCP Autorisés | Capacité Ticket |
| :--- | :--- | :--- | :--- |
| `techniciens_pompes` | Documentation de la Famille A (Pompes) | `get_equipment_history`, `get_open_tickets` (Famille A) | Préparation et soumission de ticket Famille A |
| `techniciens_compresseurs` | Documentation de la Famille B (Compresseurs) | `get_equipment_history`, `get_open_tickets` (Famille B) | Préparation et soumission de ticket Famille B |
| `responsables` | Documentation globale (Familles A & B) | Tous les outils MCP sur l'ensemble du parc | Préparation, validation croisée et soumission de tickets |

---

## 4. Périmètre du Système (In-Scope vs Out-of-Scope)

```mermaid
flowchart TD
    subgraph IN_SCOPE["Périmètre Inclus (In-Scope)"]
        direction TB
        I1["Indexation multimodale hybride (BGE-M3 + CLIP)"]
        I2["Citations obligatoires : Document + Page + Figure"]
        I3["Analyse de photos (plaques, manomètres, voyants)"]
        I4["Consultation GMAO via MCP (Historique, Tickets)"]
        I5["Brouillon de ticket avec confirmation explicite (HITL)"]
        I6["Filtrage RBAC strict à la requête"]
    end

    subgraph OUT_OF_SCOPE["Hors Périmètre (Out-of-Scope)"]
        direction TB
        O1["Contrôle d'actionneurs / Écriture SCADA / PLC"]
        O2["Création autonome de ticket sans validation humaine"]
        O3["Ingestion de données personnelles (RGPD)"]
        O4["Garantie contractuelle de justesse de panne"]
        O5["Maintenance prédictive par streaming IoT temps-réel"]
        O6["Validation automatique de consignations (LOTO)"]
    end

    IN_SCOPE -.->|"Complète sans remplacer"| OUT_OF_SCOPE
```

---

## 5. Spécifications des Entrées / Sorties

### 5.1 Entrées du Système
1. **Requête utilisateur (Texte) :** Question en langage naturel (français privilégié), identifiant d'équipement optionnel (ex. `PUMP-401A`), description de symptômes.
2. **Entrée visuelle (Image facultative) :** Cliché numérique d'un composant, d'un manomètre analogique, d'un code défaut sur écran LCD ou d'une plaque constructeur (JPEG/PNG, résolution max 4096×4096 px).
3. **Contexte de sécurité (Session Token) :** Jeton JWT authentifié transmettant le `user_id` et les `groups` (`techniciens_pompes`, etc.).
4. **Action d'approbation humaine (Bouton d'interaction) :** Jeton d'approbation cryptographique signé confirmant la création d'un ticket.

### 5.2 Sorties du Système
1. **Synthèse explicative :** Réponse structurée (étapes de contrôle recommandées, causes potentielles d'après le manuel).
2. **Citations vérifiables :** Liste formelle d'ancres documentaires mentionnant explicitement :
   - Nom complet du document et version
   - Numéro de page exact
   - Identifiant de l'illustration, du schéma ou de la table (ex. `Figure 3.2 - Vue en coupe du presse-étoupe`)
3. **Données de contexte GMAO :** Synthèse textuelle de l'historique et des tickets ouverts retournés par les outils MCP.
4. **Brouillon de ticket :** Pré-remplissage standardisé (titre, sévérité estimée, description, pièces suggérées, équipement concerné) en attente d'approbation.
5. **Accusé d'enregistrement de ticket :** Identifiant unique du ticket généré par la GMAO après validation humaine.

---

## 6. Hypothèses Techniques à Valider

Les hypothèses suivantes conditionnent le déploiement sur banc d'essai et doivent être validées avant passage à l'échelle :

> [!WARNING]
> **Hypothèses d'Infrastructure et d'Exécution :**
> - **Hypothèse H1 (Ressource VRAM) :** Le modèle unifié `Qwen2.5-VL-7B-Instruct` peut opérer de façon stable avec un moteur d'inférence haute performance (vLLM ou SGLang) sur une station dotée d'un GPU unique de 24 Go de VRAM (ex. NVIDIA RTX 3090/4090 ou A10G) en quantification AWQ ou FP8. À défaut, un partitionnement CPU/GPU ou une quantification 4-bit (bitsandbytes) sera nécessaire au détriment de la latence.
> - **Hypothèse H2 (Latence VLM) :** Le temps d'inférence unitaire pour une passe multimodale complète (image + prompt système + contexte RAG) reste inférieur à 10 secondes sur GPU dédié.
> - **Hypothèse H3 (Qualité OCR local) :** La solution combinée PyMuPDF + Tesseract OCR/PaddleOCR est suffisante pour transcrire avec fidélité les tables et schémas cotés sans recourir à un service cloud propriétaire.
> - **Hypothèse H4 (Adhérence du protocole MCP) :** L'intégration du serveur MCP pour la GMAO fictive respecte la latence réseau locale (< 100 ms par appel d'outil).

---

## 7. Contraintes du Système

### 7.1 Contraintes d'Orchestration et Budgets d'Exécution
Pour éviter les blocages opérationnels, les dérives de coûts et les boucles de raisonnement infinies, le graphe d'agent applique des seuils infranchissables :
- **Budget d'appels MCP :** Strictement limité à **3 appels outils** au maximum par session de résolution.
- **Budget d'appels Modèle (LLM/VLM) :** Strictement limité à **6 invocations** au maximum par tour complet.
- **Budget temporel (Timeout) :** Interruption automatique du flux de traitement autonome après **60 secondes** si aucun état terminal n'est atteint, basculant vers une réponse dégradée avec explication d'échec.

### 7.2 Contraintes de Déploiement et Environnement
- Déploiement conteneurisé reproductible via **Docker Compose**.
- Solution hermétique exécutable sur réseau d'entreprise restreint (aucun appel vers des API d'IA externes ou fermées type OpenAI / Anthropic).
- Séparation stricte des données et des logs : aucune donnée documentaire brute ni image utilisateur ne doit être journalisée dans le système d'observabilité.

---

## 8. Critères de Réussite Proposés

Les indicateurs suivants constituent les **objectifs cibles** soumis à qualification empirique lors de la phase de test (et non des résultats d'ores et déjà acquis) :

| Indicateur (KPI) | Définition / Méthode de Mesure | Valeur Cible Visée |
| :--- | :--- | :--- |
| **Grounding Rate (Ancrage documentaire)** | Pourcentage de réponses contenant au moins une référence vérifiable (Page + Document) issue du contexte extrait. | $\ge 95\%$ des réponses techniques |
| **Exactitude des citations (Citation Precision)** | Ratio de citations dont le contenu textuel/visuel correspond rigoureusement à l'information de la page désignée. | $\ge 90\%$ sur échantillon de test annoté |
| **Étanchéité RBAC** | Taux de blocage des requêtes tentant d'accéder à la famille documentaire hors du groupe de l'utilisateur. | $100\%$ (zéro tolérance pour les fuites transverses) |
| **Sécurité d'écriture GMAO** | Taux de création de tickets sans jeton d'approbation humain valide ou en doublon non détecté. | $0\%$ d'actions non autorisées ou dupliquées |
| **Respect des budgets de calcul** | Fréquence de dépassement des limites (6 appels modèle, 3 appels MCP, timeout 60s). | $\le 1\%$ des exécutions normales |
| **Adhésion utilisateur (HITL)** | Taux d'acceptation ou de modification mineure des brouillons de tickets proposés aux techniciens. | Objectif de travail $\ge 80\%$ |

