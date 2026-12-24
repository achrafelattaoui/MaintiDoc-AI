# 11 — Transcription Audio (Speech-to-Text Faster-Whisper)

## A. Objectif de cette partie
Permettre aux techniciens de poser des questions vocalement (enregistrement microphone direct ou import d'un fichier audio), d'obtenir une transcription locale modifiable, puis d'injecter cette question dans le pipeline RAG existant sans dépendre d'aucune API cloud de transcription.

## B. Fonctionnement détaillé
1. **Capture ou Import côté Frontend** (`app/static/audio.js`) :
   - Enregistrement via l'API navigateur `MediaRecorder` ou sélection d'un fichier audio.
   - Envoi en `multipart/form-data` vers l'endpoint FastAPI de transcription (avec protection CSRF et JWT).
2. **Validation stricte de l'upload** (`app/audio/asr.py`) :
   - `validate_audio_upload@L86` vérifie la taille, l'extension et les *magic bytes* via `_has_valid_audio_magic_bytes@L72`.
3. **Inférence locale Faster-Whisper** (`FasterWhisperEngine@L133`) :
   - Modèle `small` quantifié `INT8` sur CPU (chargé paresseusement via `_get_model@L141` et réutilisé via `get_asr_engine` dans `app/main.py`).
   - `transcribe_file@L162` et `transcribe_audio_bytes@L204` retournent un `TranscriptionResult@L43` incluant le texte, la langue détectée, la durée et un score de confiance (`_confidence_from_prob@L123`).
4. **Contrôle humain avant RAG** : le texte transcrit est affiché dans le champ de saisie du chat afin que l'utilisateur puisse le relire/corriger avant l'envoi au RAG.

## C. Étapes d'exécution
1. L'utilisateur clique sur le bouton micro ou importe un fichier audio dans `index.html`.
2. `app/static/audio.js` envoie le flux binaire à FastAPI.
3. FastAPI valide l'authentification/CSRF puis appelle `validate_audio_upload@L86`.
4. `FasterWhisperEngine` transcrit localement l'audio en texte et renvoie le JSON (`TranscriptionResult`).
5. `audio.js` remplit la zone de question ; l'utilisateur valide (ou corrige) et lance la requête RAG standard (`POST /api/ask`).

## D. Dossiers et fichiers impliqués
| Fichier | Rôle |
|---|---|
| `app/audio/asr.py` | Validation audio, abstraction `ASREngine`, implémentation `FasterWhisperEngine` |
| `app/static/audio.js` | Capture micro (`MediaRecorder`), upload audio, affichage/édition de transcription |
| `app/main.py` | Initialisation paresseuse (`get_asr_engine`) et route de transcription |
| `app/templates/index.html` | Boutons micro / import audio et zone de retour transcription |

## E. Classes et fonctions importantes
- `app/audio/asr.py` : `AudioValidationError@L35`, `ASREngineError@L39`, `TranscriptionResult@L43`, `ASREngine@L60`, `_has_valid_audio_magic_bytes@L72`, `validate_audio_upload@L86`, `_confidence_from_prob@L123`, `FasterWhisperEngine@L133` (`_get_model@L141`, `transcribe_file@L162`), `transcribe_audio_bytes@L204`.

## F. Relations entre fichiers et communications
- `app/static/audio.js` dialogue avec `app/main.py` (endpoint audio) puis passe la main au flux texte standard de `app/static/app.js`.
- `FasterWhisperEngine` s'exécute 100 % localement dans le processus FastAPI (ou conteneur Docker `api`) en utilisant le cache Hugging Face monté en lecture seule en mode offline.

## G. Technologies utilisées
- **Faster-Whisper** (`small`, quantification `INT8` sur CPU via CTranslate2).
- **Web Audio / MediaRecorder API** côté navigateur.
- **Validation binaire par magic bytes**.

## H. Tests qui valident cette partie
- Tests unitaires ASR (validation magic bytes, erreurs, transcription mockée) dans `tests/` (inclus dans les `203 passed` de `pytest -m "not integration"`).
- Validation navigateur antérieure documentée (captures `phase12_mobile_audio.png`, `phase12_desktop_transcription.png`, `phase12_desktop_rag_from_audio.png`).

## I. Questions probables du professeur (Soutenance)
1. **Pourquoi avoir choisi Faster-Whisper plutôt que Whisper standard ou une API comme Whisper OpenAI ?**
   Faster-Whisper (basé sur CTranslate2) est beaucoup plus rapide et léger en RAM grâce à la quantification `INT8` sur CPU, tout en garantissant une exécution 100 % locale sans fuite de données.
2. **Pourquoi l'audio n'est-il pas envoyé directement au LLM sans étape d'édition ?**
   Pour permettre au technicien de vérifier et corriger d'éventuelles erreurs de transcription sur des codes industriels (ex. `AL-01`) avant d'interroger le RAG.
3. **Comment sécurisez-vous l'upload de fichiers audio ?**
   `validate_audio_upload` contrôle les *magic bytes* réels (`_has_valid_audio_magic_bytes`), la taille maximale et le format avant tout décodage.
4. **Le modèle Whisper est-il rechargé à chaque requête ?**
   Non, `get_asr_engine` dans `app/main.py` et `_get_model` conservent l'instance chargée en mémoire.
5. **Comment est calculé l'indicateur de confiance de la transcription ?**
   À partir des probabilités logarithmiques moyennes retournées par Faster-Whisper via `_confidence_from_prob`.
6. **Que se passe-t-il si le fichier envoyé est un faux `.wav` contenant un script ?**
   `_has_valid_audio_magic_bytes` rejette le fichier immédiatement avec `AudioValidationError` avant qu'il ne touche le moteur ASR.
7. **La fonctionnalité audio fonctionne-t-elle hors ligne (sans Internet) ?**
   Oui, une fois le modèle `small` présent dans le cache local (`HF_HUB_OFFLINE=1` dans Docker), aucune connexion Internet n'est requise.
8. **Comment l'audio s'intègre-t-il au RBAC existant ?**
   L'endpoint de transcription exige une session authentifiée + jeton CSRF, et la question finale passe par `/api/ask` soumis au RBAC.
9. **Quelle abstraction permettrait de changer de moteur ASR sans casser l'API ?**
   La classe de base `ASREngine` (`app/audio/asr.py@L60`) sépare le contrat métier de l'implémentation `FasterWhisperEngine`.
10. **Quels formats audio sont supportés côté client ?**
    Les flux enregistrés par `MediaRecorder` (WebM/Opus selon navigateur) et les fichiers audio standards validés par `validate_audio_upload`.
