# Phase 12 — Benchmark et Choix du Moteur ASR (`PHASE_12_ASR_BENCHMARK.md`)

**Date :** 2026-12-20  
**Environnement de test :** CPU 8 cœurs logiques (`CUDA: False`), Python 3.11, `faster-whisper==1.2.1`, `ctranslate2==4.9.4`, `av==18.1.1`.

---

## 1. Comparatif technique : Whisper (`openai-whisper`) vs Faster-Whisper

| Critère | `openai-whisper` (PyTorch) | `faster-whisper` (CTranslate2) |
| :--- | :--- | :--- |
| **Backend d'inférence** | PyTorch FP32 sur CPU | CTranslate2 **INT8** natif sur CPU |
| **Dépendance `ffmpeg` CLI** | Obligatoire dans le `PATH` (absente sur cet hôte et dans le `Dockerfile` actuel) | **Non requise** (décodage intégré via PyAV `av`) |
| **Empreinte RAM & Latence CPU** | Plus élevée (FP32) | Réduite en INT8 (~2× à 4× plus rapide sur CPU) |
| **Support multilingue** | 99 langues (`fr`, `ar`, détection auto) | Identique (`fr`, `ar`, détection auto + `vad_filter`) |
| **Intégration Docker** | Nécessite `apt-get install ffmpeg` | Pip/uv pur sans paquet système supplémentaire |

---

## 2. Benchmark réel mesuré sur CPU (`scratch/benchmark_asr_phase12.py`)

Audio de test : parole française synthétisée (`3,42 s`) — *"Quel est le sens du code alarme A L zéro un ?"*.

| Modèle (`compute_type=int8`, `cpu_threads=4`) | Latence inférence | Langue détectée | Confiance langue | Transcription obtenue |
| :--- | :---: | :---: | :---: | :--- |
| `faster-whisper-tiny-int8` | **2 524 ms** | `fr` | `0,9785` | `"Quelle est le sens du code à l'armes à L0."` *(code `AL01` tronqué)* |
| `faster-whisper-base-int8` | **2 644 ms** | `fr` | `0,9961` | `"Quelle est le sens du codalarm à L01?."` *(faute `"codalarm"`)* |
| **`faster-whisper-small-int8`** | **7 481 ms** | `fr` | **`0,9781`** | **`"Quel est le sens du code alarme A L01 ?"`** *(exacte)* |

---

## 3. Décision retenue & Limites connues

- **Moteur choisi :** **`FasterWhisperEngine`** (`faster-whisper` `small` en `int8` par défaut, configurable via `ASR_MODEL_SIZE`, avec `vad_filter=True` et sans traduction automatique : `task="transcribe"`).
- **Support Français / Arabe / Darija :**
  - **Français (`fr`)** et **Arabe (`ar`)** : supportés nativement avec détection automatique de langue.
  - **Darija marocaine :** pas de code ISO séparé dans Whisper ; détectée comme `ar` ou `fr` (en cas de *code-switching* darija/français), avec une précision moindre sur les termes techniques mixtes — d'où l'étape obligatoire de **relecture et correction manuelle** dans l'UI avant l'envoi au RAG.
- **Limite fonctionnelle assumée :** ce module transcrit uniquement la parole humaine et ne diagnostique pas les anomalies acoustiques industrielles (bruit de moteur, vibration, grincement).
