"""Optional MLflow experiment tracking for MaintiDoc evaluation and reranker runs.

Strictly dedicated to ML experiments (parameters, retrieval/generation metrics,
dataset versions, artifacts) — distinct from LangSmith LLM execution traces.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.core.config import Settings, get_settings

_FORBIDDEN_PARAM_FRAGMENTS = ("secret", "password", "token", "api_key", "auth")


def sanitize_mlflow_params(params: dict[str, Any]) -> dict[str, Any]:
    """Strip any secret-like keys before logging parameters to MLflow."""
    clean: dict[str, Any] = {}
    for k, v in params.items():
        low = k.lower()
        if any(frag in low for frag in _FORBIDDEN_PARAM_FRAGMENTS):
            continue
        clean[k] = v
    return clean


def is_mlflow_configured(settings: Settings | None = None) -> bool:
    """Return True when MLFLOW_TRACKING_URI is explicitly configured."""
    cfg = settings or get_settings()
    return bool(cfg.MLFLOW_TRACKING_URI and cfg.MLFLOW_TRACKING_URI.strip())


@contextmanager
def track_experiment_run(
    run_name: str,
    params: dict[str, Any],
    metrics: dict[str, float] | None = None,
    artifacts: list[str | Path] | None = None,
    settings: Settings | None = None,
) -> Iterator[dict[str, Any]]:
    """Log an experiment run to MLflow when configured and installed, else record summary dict."""
    cfg = settings or get_settings()
    safe_params = sanitize_mlflow_params(params)
    state: dict[str, Any] = {
        "run_name": run_name,
        "mlflow_active": False,
        "tracking_uri": cfg.MLFLOW_TRACKING_URI,
        "experiment_name": cfg.MLFLOW_EXPERIMENT_NAME,
        "params": safe_params,
        "metrics": dict(metrics or {}),
        "artifacts": [str(a) for a in (artifacts or [])],
    }

    mlflow_mod = None
    active_run = None
    if is_mlflow_configured(cfg):
        try:
            import mlflow  # type: ignore[import-not-found]

            mlflow_mod = mlflow
            mlflow.set_tracking_uri(cfg.MLFLOW_TRACKING_URI)
            mlflow.set_experiment(cfg.MLFLOW_EXPERIMENT_NAME)
            active_run = mlflow.start_run(run_name=run_name)
            state["mlflow_active"] = True
            mlflow.log_params({k: str(v)[:250] for k, v in safe_params.items()})
        except Exception:
            mlflow_mod = None
            active_run = None
            state["mlflow_active"] = False

    try:
        yield state
    finally:
        if mlflow_mod is not None and active_run is not None:
            try:
                for m_k, m_v in state["metrics"].items():
                    if isinstance(m_v, (int, float)):
                        mlflow_mod.log_metric(m_k, float(m_v))
                for art in state["artifacts"]:
                    p = Path(art)
                    if p.is_file():
                        mlflow_mod.log_artifact(str(p))
            finally:
                mlflow_mod.end_run()


def export_mlflow_compatible_summary(
    output_path: str | Path,
    run_name: str,
    params: dict[str, Any],
    metrics: dict[str, float],
) -> Path:
    """Write a deterministic MLflow-compatible JSON run summary for offline reproducibility."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_name": run_name,
        "params": sanitize_mlflow_params(params),
        "metrics": metrics,
    }
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return target
