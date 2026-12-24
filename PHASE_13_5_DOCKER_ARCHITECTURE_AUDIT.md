# PHASE 13.5 — Audit de l'Architecture Docker Initiale

**Date :** 2026-12-22  
**Image de référence :** `maintidoc-ai:phase12.2` (`efa7de68a7a6`)

## 1. État initial constaté

| Composant | Constat Phase A |
|---|---|
| Taille image `maintidoc-ai:phase12.2` | **10,9 Go** |
| Couche `COPY /install /usr/local` | **7,09 Go** |
| Image de base | `python:3.11-slim` (88 Mo Debian + ~53,7 Mo Python) |
| Données applicatives embarquées | `data/raw/` (`4,99 Mo`, incl. `SAN-MAN-001.pdf`), `data/processed/` (`3,17 Mo`, 6 images), `app/` (`1,18 Mo`) |
| Démarrage conteneur baseline (`maintidoc-bench-before`) | `3,2 s` |
| RAM au repos baseline | `111,6 MiB / 15,47 GiB` |
| CPU au repos baseline | `0,16 %` |
| Latence RAG froide baseline (Phase 12.2D) | `96,33 s` |

## 2. Packages les plus volumineux dans `maintidoc-ai:phase12.2`

L'inspection de `/usr/local/lib/python3.11/site-packages` dans `maintidoc-ai:phase12.2` a révélé :

- `nvidia/` : **3 264,6 Mo**
- `torch/` (wheel CUDA) : **1 184,4 Mo**
- `triton/` : **996,7 Mo**
- `cuda/` : **30,1 Mo**
- `pymupdf/` : `115,6 Mo`
- `transformers/` : `115,4 Mo`
- `scipy/` : `106,6 Mo`
- `av.libs/` : `100,5 Mo`
- `ctranslate2.libs/` : `83,6 Mo`
- `pandas/` : `76,7 Mo`
- `onnxruntime/` : `76,4 Mo`

**Diagnostic principal :** `~5,48 Go` de bibliothèques CUDA/NVIDIA/Triton étaient embarqués inutilement dans une image destinée à l'inférence CPU (`PROFILE=CPU_DEMO`).

## 3. Lacunes identifiées dans `Dockerfile`, `.dockerignore` et `docker-compose.yml`

1. **`Dockerfile` :** `pip install --prefix=/install .` tirait PyTorch CUDA depuis PyPI par défaut et copiait `app/` avant `pip install`, invalidant le cache des dépendances à chaque modification de code.
2. **`.dockerignore` :** n'excluait pas `docs/`, `tests/`, `eval/`, `training/`, ni les rapports `*.md` (hormis `README.md`).
3. **`docker-compose.yml` :** ne transmettait pas `OLLAMA_MODEL` (causant un défaut à `qwen2.5:7b` au lieu de `qwen2.5:3b`), ne montait pas de volume persistant pour le cache Hugging Face, et ne définissait ni `extra_hosts` (`host.docker.internal:host-gateway`), ni limites mémoire, ni rotation de logs.
4. **`app/audio/asr.py` :** `FasterWhisperEngine._get_model()` ne tentait pas `local_files_only=True` en priorité (contrairement à `BgeM3TextEmbedder` et `ClipVisualEmbedder`).
