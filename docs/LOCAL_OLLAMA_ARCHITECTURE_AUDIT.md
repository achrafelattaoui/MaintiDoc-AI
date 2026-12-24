# Audit d'Architecture 100 % Interne via Ollama (`docs/LOCAL_OLLAMA_ARCHITECTURE_AUDIT.md`)

**Date :** 2026-12-22

---

## 1. Résultat de l'audit des dépendances et du code

- **`pyproject.toml` :** aucune dépendance vers `openai`, `anthropic`, `google-genai`, `litellm`, `groq`, `cohere` ou `boto3/bedrock`.
- **Inspection du code (`app/`, `mcp_server/`, `eval/`, `scripts/`, `tests/`) :**
  - **0** appel vers OpenAI API, Gemini API, Claude API ou tout autre fournisseur d'inférence externe.
  - Seule occurrence du mot `openai` : l'identifiant local HuggingFace `"openai/clip-vit-base-patch32"` utilisé localement par `CLIP` via `sentence-transformers`.
  - L'unique client LLM est `OllamaClient` (`app/agent/llm.py`), communiquant avec `OLLAMA_BASE_URL` (`http://127.0.0.1:11434` en local, `http://host.docker.internal:11434` depuis Docker).

---

## 2. Règles impératives enregistrées pour la suite (Phase 13.2+)

1. **Souveraineté & Inférence :** Ollama reste l'unique moteur d'inférence de MaintiDoc AI (aucun appel cloud LLM).
2. **Modèles Ollama distincts :**
   - Modèle fine-tuné exporté en **GGUF** et enregistré sous le nom distinct **`qwen2.5:3b-maintidoc-ft`**.
   - Modèle d'origine **`qwen2.5:3b`** conservé intact comme solution de secours (*fallback*).
3. **Séparation entraînement / inférence :**
   - L'entraînement QLoRA est exécuté dans un environnement GPU local ou privé sous contrôle de l'organisation (aucun envoi de documents industriels, datasets ou poids vers un GPU Cloud public sans autorisation explicite).
   - L'environnement d'inférence FastAPI + RAG + PostgreSQL + LangGraph reste inchangé.
4. **Critère de validation future :** la validation finale devra démontrer le fonctionnement complet de MaintiDoc avec `OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft` exclusivement via Ollama.
