# 06 — Modèles IA et Ollama

### A. Présentation
- **Objectif :** Documenter tous les modèles d'IA locaux utilisés par MaintiDoc AI (génération, embeddings, vision, reranking, ASR), leurs paramètres et la politique stricte d'inférence interne.
- **Rôle dans MaintiDoc AI :** Garantir une IA 100 % locale sans aucune dépendance à OpenAI, Gemini, Claude, Groq ou Together.
- **Technologies utilisées :** Ollama, Qwen2.5 (`qwen2.5:3b` en production, `qwen2.5:3b-maintidoc-ft` expérimental, `qwen2.5vl:3b`/`7b`), BAAI/bge-m3, CLIP ViT-B/32, BAAI/bge-reranker-v2-m3, Faster-Whisper `small` INT8.

### B. Arborescence
- `app/agent/llm.py` (`OllamaClient`)
- `app/rag/embeddings.py` (`BgeM3TextEmbedder`, `ClipVisualEmbedder`)
- `app/rag/reranker.py` (`BgeReranker`)
- `app/audio/asr.py` (`FasterWhisperEngine`)
- `app/core/config.py` (`Settings` : profils `CPU_DEMO` et `GPU`)

### C. Tableau des modèles
| Modèle | Utilité | Fichier qui le charge | Entrées / Sorties | Statut |
|---|---|---|---|---|
| **`qwen2.5:3b`** | LLM texte principal (génération RAG) | `app/agent/llm.py` (`OllamaClient`) | Prompt système + contexte RAG → Réponse structurée | **Production par défaut** |
| **`qwen2.5:3b-maintidoc-ft`** | Modèle fine-tuné QLoRA (GGUF Q4_K_M) | Ollama tag local | Idem | **Expérimental uniquement** |
| **`qwen2.5vl:3b` / `7b`** | Modèle vision-langage (analyse photo) | `app/agent/llm.py` (`OllamaClient` + `_encode_image`) | Prompt + image redimensionnée (`MAX_IMAGE_DIM=256`) → Observations | Optionnel (si image) |
| **`BAAI/bge-m3`** | Embeddings textuels denses (`1024`-d) | `app/rag/embeddings.py` (`BgeM3TextEmbedder`) | Texte / requête → Vecteur `1024` floats | **Actif** |
| **`clip-ViT-B-32`** | Embeddings visuels multimodaux (`512`-d) | `app/rag/embeddings.py` (`ClipVisualEmbedder`) | Image ou requête → Vecteur `512` floats | **Actif** |
| **`BAAI/bge-reranker-v2-m3`** | Reranking cross-encoder | `app/rag/reranker.py` (`BgeReranker`) | Paires (requête, passage) → Scores | Optionnel (`false` par défaut) |
| **`faster-whisper` `small`** | Transcription vocale (STT INT8 CPU) | `app/audio/asr.py` (`FasterWhisperEngine`) | Audio validé (`<= 10 Mo`, `<= 60 s`) → Texte | **Actif** |

### D. Explication du fonctionnement
1. `Settings.get_model_for_request(has_image)` (`app/core/config.py:178`) sélectionne `TEXT_MODEL` (`qwen2.5:3b`) ou `VISION_MODEL` (`qwen2.5vl:3b`) en `CPU_DEMO`, ou `GPU_MODEL` (`qwen2.5vl:7b`) en `GPU`.
2. `OllamaClient.__init__()` appelle `_inspect_model()` (`POST /api/show` sur `OLLAMA_BASE_URL`) : si Ollama est injoignable, il lève `RuntimeError` sans fallback silencieux vers un mock.
3. `OllamaClient.generate()` appelle `POST /api/generate` (ou `/api/chat` selon implémentation) avec le timeout configuré (`OLLAMA_TIMEOUT_SECONDS`).
4. Les modèles Hugging Face (`BGE-M3`, `CLIP`) sont chargés depuis `/home/maintidoc/.cache/huggingface` en mode hors ligne (`HF_HUB_OFFLINE=1`).

### E. Relations entre fichiers
`app/core/config.py` → `app/main.py` (`get_agent`, `get_asr_engine`) → `[app/agent/llm.py, app/rag/embeddings.py, app/rag/reranker.py, app/audio/asr.py]`.

### F. Flux de données
Requête → `BgeM3TextEmbedder` / `ClipVisualEmbedder` → PostgreSQL → Contexte → `OllamaClient` (`http://host.docker.internal:11434`) → `LLMResponse` (texte + latence + comptage tokens/appels).

### G. Comment retrouver une fonction
- Appels HTTP Ollama : `OllamaClient._inspect_model` (@L97) et `OllamaClient.generate` (@L186) dans [app/agent/llm.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/agent/llm.py).
- Choix modèle CPU/GPU : `Settings.get_model_for_request` dans [app/core/config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py#L178).

### H. Comment tester cette partie
```powershell
curl.exe -fsS http://127.0.0.1:11434/api/tags
.venv\Scripts\python.exe -m pytest tests\test_real_embeddings.py -q
```

### I. Questions possibles du professeur
1. **Pourquoi `qwen2.5:3b` reste-t-il le modèle de production à la place de `qwen2.5:3b-maintidoc-ft` ?** Les évaluations comparatives sur le jeu gelé `Test20` (Phase 15) ont montré de meilleurs résultats globaux pour le modèle de base `qwen2.5:3b`.
2. **Que se passe-t-il si Ollama est arrêté ?** `OllamaClient._inspect_model()` lève immédiatement `RuntimeError` (HTTP 500 côté API) ; aucun fallback silencieux vers un mock ni vers une API cloud n'est autorisé.
3. **Quelle est la dimension des vecteurs BGE-M3 et CLIP ?** `1024` pour BGE-M3 et `512` pour CLIP ViT-B/32.
4. **Comment les images sont-elles préparées avant envoi à un modèle vision ?** Redimensionnées selon `MAX_IMAGE_DIM=256` puis encodées en base64 par `OllamaClient._encode_image()`.
5. **Comment évitez-vous les téléchargements réseau à chaque démarrage Docker ?** Montage en lecture seule du cache hôte `.cache/huggingface` avec `HF_HUB_OFFLINE=1` et `TRANSFORMERS_OFFLINE=1`.
6. **Quel profil matériel est actif ?** `PROFILE=CPU_DEMO` (`OLLAMA_TIMEOUT_SECONDS=120.0`).
7. **Où est stocké le modèle fine-tuné GGUF ?** Dans `training/outputs/qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` et enregistré dans Ollama sous le tag `qwen2.5:3b-maintidoc-ft`.
8. **Comment Faster-Whisper tourne-t-il sans GPU ?** En quantification `INT8` sur CPU (`small`), sans persistance des fichiers audio.
9. **Comment `OllamaClient` sait-il si un modèle supporte la vision ?** Par inspection via `/api/show` dans `_inspect_model()`.
10. **Existe-t-il un appel à une API LLM externe dans le dépôt ?** Non, vérifié par audit statique (0 occurrence OpenAI/Anthropic/Gemini/Groq/Together).
