# Stratégie Modèle & Décision sur le Fine-Tuning

## Modèles utilisés en production / démo
- **Génération texte :** `qwen2.5:3b` (profil `CPU_DEMO`) ou `qwen2.5vl:7b` (profil `GPU`) via Ollama.
- **Vision multimodale :** `qwen2.5vl:3b` (ou `qwen2.5vl:7b`).
- **Embeddings :** `BAAI/bge-m3` (1024-d, figé) et `CLIP ViT-B/32` (512-d, figé).
- **Reranker optionnel :** `BAAI/bge-reranker-v2-m3` (`RERANK_ENABLED=false` par défaut) et reranker lexical/code rapide (`exp2_fast_code_reranker`) évalué en Phase 5.

## Décision technique : Pourquoi ne pas fine-tuner Qwen2.5 (LoRA/QLoRA) à ce stade
1. **Volume de données insuffisant :** Le corpus actif contient **59 chunks** (`SAN-MAN-001`) et le split `train` de `eval/gold_v2.jsonl` comporte **72 exemples**. Un fine-tuning QLoRA sur 72 exemples exposerait fortement le modèle à l'oubli catastrophique et au surapprentissage.
2. **Efficacité prouvée du RAG + garde-fous déterministes :** Les améliorations ciblées de Phase 7 (correction `num_predict=180`, détection déterministe hors-corpus, tri des 3 meilleurs extraits, parsing JSON tolérant) ont porté le `behavior_match_rate` à **86,96 %** et la validité des citations à **100 %** sur `val` sans modifier aucun poids.
3. **Recommandation future :** Si le corpus s'étend à plusieurs dizaines de manuels (> 1 000 paires validées par des experts), envisager d'abord un fine-tuning léger du **reranker** (`BGE-Reranker-v2-m3` sur triplets hard-negatives) suivi avec **MLflow**, avant tout SFT/QLoRA du LLM.
