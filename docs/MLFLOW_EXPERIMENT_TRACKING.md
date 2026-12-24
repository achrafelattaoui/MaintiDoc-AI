# Suivi d'Expériences ML avec MLflow (`eval/mlflow_tracking.py`)

## Rôle
MLflow est dédié au **cycle de vie des expérimentations ML/evaluation** (paramètres RRF, configuration du reranker, métriques `Recall@5`, `nDCG@5`, `MRR@10`, `Token F1`, artefacts JSON/CSV), distinct des traces d'exécution LLM gérées par LangSmith.

## Utilisation
```env
MLFLOW_TRACKING_URI=http://127.0.0.1:5000
MLFLOW_EXPERIMENT_NAME=maintidoc-eval
```
- `track_experiment_run()` enregistre automatiquement les paramètres (filtrés par `sanitize_mlflow_params()` pour exclure `secret`, `password`, `token`, `api_key`), les métriques et les artefacts lorsque `MLFLOW_TRACKING_URI` et le paquet `mlflow` sont disponibles.
- En mode hors-ligne, `export_mlflow_compatible_summary()` produit un résumé JSON reproductible dans `eval/results/`.
