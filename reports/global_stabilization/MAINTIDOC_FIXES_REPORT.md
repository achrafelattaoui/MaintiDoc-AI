# MaintiDoc AI — Rapport des Corrections Appliquées

1. **Frontend (`app/static/feedback.js` et `app/static/sources.js`) :**
   - Ajout explicite de `credentials: "same-origin"` sur `_submit`, `removeFeedback`, `openDashboard` ([feedback.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/feedback.js#L116-L185)) et `openEvidence` ([sources.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/sources.js#L187-L195)).
   - Déclenchement automatique de `window.MaintiDocAuth.openLoginModal()` sur réponse `HTTP 401` (session expirée ou révoquée).
2. **Qualité & Lint Python (`ruff check --fix`) :**
   - Correction automatique ciblée de **22 anomalies** (`I001` tri des imports, `UP017` `datetime.UTC`, `UP035`, `UP012`) sans modification de logique métier ni des contrats API.
3. **Préservation :**
   - Aucun changement de `.env`, PostgreSQL, Ollama (`qwen2.5:3b` maintenu par défaut), Telegram, MCP, WhatsApp ou des datasets/rapports historiques.
