"""Pure-Python SVG chart and standalone HTML report generator for Phase 6."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any


def _bar_chart_svg(
    title: str,
    labels: list[str],
    values: list[float],
    unit: str = "",
    max_val: float | None = None,
    color: str = "#2563eb",
    subtitle: str = "",
) -> str:
    """Generate a clean horizontal bar chart in SVG."""
    width = 720
    bar_h = 26
    gap = 12
    top_pad = 55
    left_pad = 190
    right_pad = 90
    height = top_pad + len(labels) * (bar_h + gap) + 25
    chart_w = width - left_pad - right_pad
    vmax = max_val if max_val is not None else (max(values) * 1.15 if values and max(values) > 0 else 1.0)

    bars = []
    for idx, (lbl, val) in enumerate(zip(labels, values, strict=False)):
        y = top_pad + idx * (bar_h + gap)
        bw = max(2.0, (val / vmax) * chart_w) if vmax > 0 else 2.0
        bars.append(
            f'<text x="{left_pad - 10}" y="{y + 17}" text-anchor="end" font-size="12" fill="#1e293b">{html.escape(lbl)}</text>'
            f'<rect x="{left_pad}" y="{y}" width="{bw:.1f}" height="{bar_h}" rx="4" fill="{color}"/>'
            f'<text x="{left_pad + bw + 8:.1f}" y="{y + 17}" font-size="12" font-weight="600" fill="#0f172a">{val:.4g}{html.escape(unit)}</text>'
        )

    sub_el = (
        f'<text x="20" y="38" font-size="11" fill="#64748b">{html.escape(subtitle)}</text>'
        if subtitle
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:Segoe UI,Arial,sans-serif;">'
        f'<text x="20" y="22" font-size="14" font-weight="700" fill="#0f172a">{html.escape(title)}</text>'
        f'{sub_el}'
        f'{"".join(bars)}'
        f"</svg>"
    )


def _scatter_quality_latency_svg(
    title: str,
    points: list[tuple[str, float, float]],
    subtitle: str = "",
) -> str:
    """Generate a quality (nDCG@5) vs latency (log10 ms) SVG scatter plot."""
    width, height = 720, 340
    left, right, top, bottom = 70, 40, 55, 50
    pw, ph = width - left - right, height - top - bottom

    import math
    xs = [math.log10(max(1.0, p[1])) for p in points]
    min_x = min(xs) - 0.3 if xs else 0.0
    max_x = max(xs) + 0.5 if xs else 5.0
    min_y, max_y = 0.4, 1.05

    dots = []
    for (name, lat_ms, ndcg), lx in zip(points, xs, strict=False):
        cx = left + ((lx - min_x) / max(max_x - min_x, 1e-6)) * pw
        cy = top + (1.0 - (ndcg - min_y) / (max_y - min_y)) * ph
        dots.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="#0284c7"/>'
            f'<text x="{cx + 9:.1f}" y="{cy + 4:.1f}" font-size="11" fill="#0f172a">'
            f'{html.escape(name)} ({ndcg:.3f}, {lat_ms:.0f}ms)</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;font-family:Segoe UI,Arial,sans-serif;">'
        f'<text x="20" y="22" font-size="14" font-weight="700" fill="#0f172a">{html.escape(title)}</text>'
        f'<text x="20" y="38" font-size="11" fill="#64748b">{html.escape(subtitle)}</text>'
        f'<line x1="{left}" y1="{top + ph}" x2="{left + pw}" y2="{top + ph}" stroke="#94a3b8"/>'
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + ph}" stroke="#94a3b8"/>'
        f'<text x="{left + pw / 2}" y="{height - 12}" text-anchor="middle" font-size="11" fill="#475569">Latence moyenne (échelle log10 ms)</text>'
        f'<text x="18" y="{top + ph / 2}" transform="rotate(-90 18,{top + ph / 2})" text-anchor="middle" font-size="11" fill="#475569">nDCG@5</text>'
        f'{"".join(dots)}'
        f"</svg>"
    )


def generate_visualizations_and_html(
    run_dir: Path,
    retrieval_summary: dict[str, dict[str, Any]],
    generation_metrics: dict[str, Any],
    citation_metrics: dict[str, Any],
    multimodal_metrics: dict[str, Any],
    latency_metrics: dict[str, Any],
    behavior_matrix: dict[str, Any],
) -> list[Path]:
    """Create SVG charts and a standalone report.html inside run_dir/charts/."""
    charts_dir = run_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    cfgs = list(retrieval_summary.keys())
    n_ret = retrieval_summary[cfgs[0]]["Count"] if cfgs else 0

    svg_specs = [
        (
            "recall_at_5.svg",
            _bar_chart_svg(
                "Comparaison Recall@5 par stratégie (split test)",
                cfgs,
                [float(retrieval_summary[c]["Recall@5"]) for c in cfgs],
                max_val=1.05,
                color="#16a34a",
                subtitle=f"Effectif évaluable page-level : n={n_ret}",
            ),
        ),
        (
            "ndcg_at_5.svg",
            _bar_chart_svg(
                "Comparaison nDCG@5 par stratégie (split test)",
                cfgs,
                [float(retrieval_summary[c]["nDCG@5"]) for c in cfgs],
                max_val=1.05,
                color="#2563eb",
                subtitle=f"Effectif évaluable page-level : n={n_ret}",
            ),
        ),
        (
            "top1_rate.svg",
            _bar_chart_svg(
                "Taux Top-1 (%) par stratégie (split test)",
                cfgs,
                [float(retrieval_summary[c]["Top-1_rate"]) * 100.0 for c in cfgs],
                unit="%",
                max_val=105.0,
                color="#7c3aed",
                subtitle=f"Effectif évaluable page-level : n={n_ret}",
            ),
        ),
        (
            "latency_mean_ms.svg",
            _bar_chart_svg(
                "Latence moyenne de retrieval (ms, split test)",
                cfgs,
                [float(retrieval_summary[c]["LatencyMean_ms"]) for c in cfgs],
                unit=" ms",
                color="#ea580c",
                subtitle="Mesurée par requête via time.perf_counter() sur CPU",
            ),
        ),
        (
            "quality_vs_latency.svg",
            _scatter_quality_latency_svg(
                "Compromis Qualité (nDCG@5) vs Latence (split test)",
                [(c, float(retrieval_summary[c]["LatencyMean_ms"]), float(retrieval_summary[c]["nDCG@5"])) for c in cfgs],
                subtitle=f"n={n_ret} scénarios vérifiés (plus haut et plus à gauche = meilleur)",
            ),
        ),
    ]

    mod_data = multimodal_metrics.get("by_modality", {})
    if mod_data:
        m_labels = [f"{m} (n={d['count']})" for m, d in mod_data.items()]
        m_vals = [float(d.get("mean_token_f1", 0.0)) for d in mod_data.values()]
        svg_specs.append(
            (
                "modality_token_f1.svg",
                _bar_chart_svg(
                    "Token F1 moyen par modalité (génération test)",
                    m_labels,
                    m_vals,
                    max_val=1.05,
                    color="#0891b2",
                    subtitle="Note : effectif image/text_image faible (n=2 et n=1), indicatif uniquement",
                ),
            )
        )

    svg_blocks = []
    for fname, content in svg_specs:
        p = charts_dir / fname
        p.write_text(content, encoding="utf-8")
        created.append(p)
        svg_blocks.append(f'<div style="margin-bottom:20px;">{content}</div>')

    cm = behavior_matrix.get("confusion_matrix", {})
    cm_rows = "".join(
        f"<tr><th>{exp}</th><td>{cm.get(exp, {}).get('answered', 0)}</td>"
        f"<td>{cm.get(exp, {}).get('abstained', 0)}</td>"
        f"<td>{cm.get(exp, {}).get('needs_clarification', 0)}</td></tr>"
        for exp in ("answered", "abstained", "needs_clarification")
    )

    html_report = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8"/>
<title>MaintiDoc — Rapport d'évaluation finale Phase 6</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; max-width: 960px; margin: 24px auto; color: #0f172a; line-height: 1.5; }}
  h1, h2 {{ color: #1e3a8a; }}
  table {{ border-collapse: collapse; width: 100%; margin: 16px 0; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; font-size: 13px; }}
  th {{ background: #f1f5f9; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 16px 0; }}
  .kpi {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; }}
  .kpi .val {{ font-size: 20px; font-weight: 700; color: #0f172a; }}
</style>
</head>
<body>
<h1>MaintiDoc — Évaluation Finale Phase 6 (Split Test Indépendant)</h1>
<div class="kpi-grid">
  <div class="kpi"><div>Scénarios test vérifiés</div><div class="val">{generation_metrics.get('count', 0)}</div></div>
  <div class="kpi"><div>Token F1 moyen</div><div class="val">{generation_metrics.get('mean_token_f1', 0.0):.3f}</div></div>
  <div class="kpi"><div>Validité citations</div><div class="val">{citation_metrics.get('mean_validity_rate', 0.0)*100:.1f}%</div></div>
  <div class="kpi"><div>Latence totale moy.</div><div class="val">{latency_metrics.get('total_ms', {}).get('mean_ms', 0.0)/1000:.2f} s</div></div>
</div>

<h2>Matrice des comportements attendus vs observés</h2>
<table>
  <tr><th>Attendu \\ Observé</th><th>answered</th><th>abstained</th><th>needs_clarification</th></tr>
  {cm_rows}
</table>

<h2>Visualisations</h2>
{"".join(svg_blocks)}
</body>
</html>"""
    html_path = run_dir / "report.html"
    html_path.write_text(html_report, encoding="utf-8")
    created.append(html_path)
    return created
