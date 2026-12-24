# PHASE 13.8A — Comparaison des Options d'Infrastructure GPU Privée

**Date :** 2026-12-23  
*(Note : la disponibilité matérielle réelle des options A, C et D dans votre organisation n'est pas vérifiable depuis ce poste et reste à confirmer par l'utilisateur.)*

## Tableau comparatif (Options A, B, C, D)

| Critère | A. Serveur GPU privé de l'organisation | B. Workstation personnelle avec GPU NVIDIA | C. Serveur GPU dédié privé via SSH | D. Infrastructure GPU de l'établissement / entreprise |
|---|---|---|---|---|
| **GPU & VRAM** | Dépend du parc interne (visé >= 16 Go VRAM) | Dépend du matériel acquis (ex. RTX 3090/4080/4090 16–24 Go) | Configurable (>= 16–24 Go VRAM) selon offre dédiée | Souvent 16–80 Go VRAM (A10/L4/A100/V100) selon cluster |
| **CUDA & Logiciel** | Contrôle complet (Linux + CUDA 12.1/12.4) | Contrôle complet (Windows WSL2 ou Linux) | Contrôle root complet via SSH | Parfois contraint par modules/conteneurs imposés |
| **RAM & Stockage** | Généralement >= 32 Go RAM, stockage interne | Configurable (32 Go RAM, NVMe) | >= 32 Go RAM, disque dédié | Élevé, parfois quotas sur `/home` |
| **Confidentialité** | **Maximale** (100 % intra-muros) | **Maximale** (100 % local) | **Élevée** si contrat privé dédié & disques chiffrés (hors cloud multi-tenant) | **Élevée à Maximale** (réseau interne établissement) |
| **Coût estimatif** | Marginal (matériel déjà amorti) | Élevé si achat matériel neuf | Coût locatif mensuel/horaire selon fournisseur dédié | Nul/interne si accès académique ou entreprise |
| **Disponibilité** | À confirmer auprès de l'IT | Immédiate une fois le poste disponible | Rapide après validation/commande | Soumise à file d'attente / autorisation |
| **Facilité de config** | Élevée (SSH + `.venv-qlora`) | Élevée | Élevée | Moyenne (règles cluster / proxy HF) |
| **Conservation interne des données** | **Oui (100 %)** | **Oui (100 %)** | **Oui** (avec nettoyage sécurisé en fin de run) | **Oui (100 %)** |
