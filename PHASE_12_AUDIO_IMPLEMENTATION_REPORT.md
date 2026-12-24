# Phase 12 — Rapport d'Implémentation Audio (`PHASE_12_AUDIO_IMPLEMENTATION_REPORT.md`)

**Date :** 2026-12-21

---

## 1. Dépendances ajoutées (`pyproject.toml` & `uv.lock`)

- `faster-whisper==1.2.1` (avec `ctranslate2==4.9.4` et `av==18.1.1` pour décodage PyAV sans `ffmpeg` CLI externe).
- `python-multipart==0.0.37` (support `UploadFile` / `Form` dans FastAPI).

---

## 2. Architecture modulaire ASR & Endpoint sécurisé

- **[config.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/core/config.py) :** Paramètres `ASR_MODEL_SIZE="small"`, `ASR_MAX_AUDIO_BYTES=10485760` (10 Mo), `ASR_MAX_AUDIO_SECONDS=60.0`.
- **[asr.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/audio/asr.py) :**
  - Interface modulaire `ASREngine` et implémentation `FasterWhisperEngine` (CPU INT8, `vad_filter=True`, `task="transcribe"` sans traduction automatique).
  - Validation stricte `validate_audio_upload()` : anti-path-traversal, extensions `.wav`/`.mp3`/`.m4a`/`.webm`, types MIME, taille et signatures binaires (magic bytes `RIFF..WAVE`, `ID3`/`0xFF 0xFB`, `ftyp`, EBML `\x1a\x45\xdf\xa3`).
  - `transcribe_audio_bytes()` : écriture en fichier temporaire isolé puis suppression systématique dans `finally:` (aucune conservation ni URL publique).
- **[main.py](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/main.py) :** `POST /api/audio/transcribe` protégé par `_auth_user_dep` (JWT HS256 + CSRF / Bearer) et `UserQuotaLimiter`, journalisation sans données audio.

---

## 3. Interface utilisateur & intégration au RAG existant

- **[audio.js](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/audio.js), [style.css](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/static/style.css), [index.html](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/app/templates/index.html) :**
  - Enregistrement microphone (`🎤 Dicter`, `⏹ Arrêter`, `Annuler`, compteur `00:00`, gestion `NotAllowedError`) et import de fichier (`📁 Importer audio`).
  - Zone de relecture/correction (`#transcriptionDraft`) affichant langue détectée, probabilité et niveau de confiance, plus bouton **Envoyer à MaintiDoc AI** qui injecte le texte validé dans `#question` et appelle `submitQuery()` -> `POST /api/ask` (préservant LangGraph, RAG, citations Phase 10, `response_id` et feedback Phase 11).
  - Mention explicite de limite fonctionnelle : parole humaine uniquement (pas de diagnostic acoustique moteur/vibration).
