# PHASE 13.9 — Arguments et Réponses pour la Soutenance

**Date :** 2026-12-23  

## 1. Pitch synthétique (1 minute)

> « MaintiDoc AI est un assistant de maintenance industrielle 100 % souverain et local, basé sur un RAG multimodal (BGE-M3, CLIP, PostgreSQL/pgvector, LangGraph) et Ollama (`qwen2.5:3b`), livré dans une image Docker optimisée de `2,56 Go`. Nos benchmarks prouvent que le RAG est indispensable : sans RAG, `qwen2.5:3b` obtient `0,1809` de Token F1, contre `0,3231` avec RAG stabilisé et `100 %` de validité des citations sur `val`. Pour aller plus loin sur l'ancrage documentaire, l'abstention et la résistance aux injections, nous avons préparé un pipeline QLoRA complet (`105` exemples ChatML v2 vérifiés, script reproductible validé en `--dry-run`, export GGUF vers Ollama `qwen2.5:3b-maintidoc-ft`), prêt à être exécuté dès la mise à disposition d'un GPU NVIDIA privé. »

## 2. Questions probables du jury et réponses exactes

1. **Pourquoi ne pas avoir lancé le Fine-Tuning sur votre machine ?**  
   *Réponse :* Par rigueur technique et souveraineté : la machine locale dispose uniquement d'un GPU intégré `Intel(R) Iris(R) Xe Graphics` (`CUDA: False`) et de `~5,71 Go` libres. Conformément à notre règle de confidentialité, nous n'avons pas envoyé les données industrielles vers un GPU Cloud public et avons documenté le blocage (`NOT READY`).

2. **Pourquoi 105 exemples et non 500 ?**  
   *Réponse :* Un seul manuel réel est disponible (`SAN-MAN-001.pdf`, 9 pages) ; les autres PDF (`COMP-SCREW-002`, `PUMP-CENTRIF-001`) sont des placeholders. Nous avons refusé l'inflation synthétique par duplication pour éviter le surapprentissage et l'hallucination.

3. **Le Fine-Tuning remplace-t-il le RAG ?**  
   *Réponse :* Non. Le RAG apporte la connaissance documentaire vérifiable et traçable ; le Fine-Tuning QLoRA (`r=16`, `alpha=32`, 4-bit NF4) vise à améliorer le respect des preuves `<retrieved_evidence>`, l'abstention et la sécurité.

4. **Comment évitez-vous la fuite de données dans l'évaluation ?**  
   *Réponse :* `0` doublon (`>= 0.85`) dans `train_v2`, `0` fuite vers le split `test` (`20` scénarios gelés dans `eval/gold_v2.jsonl`), et séparation stricte de `validation` (`23` exemples).
