# PHASE 13.8A — Estimation des Coûts (Financiers et Énergétiques)

**Date :** 2026-12-23  
*(Aucun tarif fournisseur n'est inventé ; les ordres de grandeur ci-dessous concernent le périmètre réel du pilote de 105 exemples.)*

## 1. Estimation énergétique (Option A / B / D — matériel interne)

- **Durée d'un run pilote (`105` exemples, `3` époques) :** quelques minutes d'entraînement GPU actif + conversion GGUF (~`10 à 20 minutes` au total pour un cycle complet).
- **Consommation électrique estimative :** pour un GPU de `200 W` à `350 W` (plus ~`100 W` CPU/système) pendant `20 minutes`, l'énergie consommée est d'environ **`0,10 à 0,15 kWh`** par cycle complet, soit un coût énergétique négligeable (quelques centimes d'euro par run).

## 2. Estimation financière par scénario

| Scénario | Coût d'accès / matériel | Coût par run pilote | Remarque |
|---|---|---|---|
| **Option A / D (Serveur interne organisation / établissement)** | **0 € marginal** (infrastructure existante) | ~0,02–0,05 € d'électricité | Solution la plus économique et la plus souveraine |
| **Option B (Workstation personnelle)** | **0 €** si déjà détenue ; investissement matériel si achat | ~0,02–0,05 € d'électricité | Rentable uniquement si réutilisée sur de nombreux projets |
| **Option C (Serveur dédié privé SSH)** | Location selon contrat privé (non inventé) | Inclus dans la location | Pertinent uniquement si aucune machine interne (A/B/D) n'est disponible |
