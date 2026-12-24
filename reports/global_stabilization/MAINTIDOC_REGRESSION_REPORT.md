# MaintiDoc AI — Rapport de Non-Régression

- **Périmètre vérifié après les dernières corrections (`app/static/feedback.js`, `app/static/sources.js`, `ruff --fix`) :**
  - **203/203** tests automatisés (`pytest -m "not integration"`) réussis sans aucune régression sur : RAG hybride, LangGraph, citations/vérification (seuil `0,25`), MCP Server (`test_mcp_security.py`), Faster-Whisper ASR, JWT/CSRF/RBAC, Telegram Bot (`test_telegram_bot.py`) et WhatsApp durable (`test_whatsapp_bot.py`).
  - **Modèle par défaut préservé :** `OLLAMA_MODEL=qwen2.5:3b` (modèle expérimental `qwen2.5:3b-maintidoc-ft` conservé intact sans activation par défaut).
  - **Services Docker actifs :** `maintidoc-api` (`healthy`), `maintidoc-telegram-bot` (`healthy`), `maintidoc-postgres` (`Up`).
  - **Aucune régression détectée.**
