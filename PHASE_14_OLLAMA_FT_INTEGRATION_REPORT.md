# PHASE 14 — Rapport d'Intégration du Modèle Qwen2.5 Fine-Tuné dans Ollama

**Date :** 2026-12-23  
**Verdict final :** **`PASS`**

---

## 1. Fichiers inspectés, nettoyés et modifiés

- **GGUF conservé :** `C:\Users\USER\Downloads\projet_MAINTiDOC\training\outputs\qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` (`1 929 911 040` octets / `1,93 Go`)
- **Doublon supprimé (après autorisation explicite) :** `C:\Users\USER\Downloads\qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` (`1 929 911 040` octets) -> espace libre sur `C:` passé de `1,00 Go` à **`2,79 Go`**.
- **Modelfile inspecté :** [Modelfile.maintidoc-ft](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/training/Modelfile.maintidoc-ft) (conservé intact ; la création Ollama `0.40.22` a utilisé un Modelfile temporaire avec le chemin absolu du GGUF).
- **Code applicatif / `.env` / PostgreSQL / Docker :** **aucune modification**.

---

## 2. Tag Ollama créé et taille du modèle

- **Tag créé :** `qwen2.5:3b-maintidoc-ft` (`ID: 8fa052cb179b`, taille **`1.9 GB`**)
- **Fallback et modèles existants préservés (`ollama list`) :**
  - `qwen2.5:3b` (`357c53fb659c`, `1.9 GB`)
  - `qwen2.5vl:3b` (`fb90415cde1e`, `3.2 GB`)
  - `qwen2.5vl:7b` (`5ced39dfa4ba`, `6.0 GB`)

---

## 3. Résultats des tests exécutés

| Test | Configuration | Résultat | Preuve observée |
|---|---|---|---|
| Création tag Ollama | `ollama create qwen2.5:3b-maintidoc-ft` | **PASS** | `exit code 0`, `success` |
| Présence des deux tags | `ollama list` | **PASS** | `qwen2.5:3b-maintidoc-ft` (`1.9 GB`) et `qwen2.5:3b` (`1.9 GB`) |
| Inférence Ollama directe | `POST /api/generate` (`qwen2.5:3b-maintidoc-ft`) | **PASS** | `done=True`, réponse cohérente en français |
| Readiness MaintiDoc | `GET /health` & `GET /ready` (`POSTGRES_PORT=5433`) | **PASS** | `{"status":"ready","postgres":"connected"}` |
| Requête RAG réelle (FT) | `OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft`, `"Quel est le sens de AL-01 ?"` | **PASS** | `200 OK`, `110,93 s` (froid CPU), `status=answered`, **`2` citations**, réponse : *"Le code AL-01 indique que le chemin FC est dégradé et il faut vérifier DIAG-FC-01 et FIG-02."* |
| Requête RAG réelle (Fallback) | `OLLAMA_MODEL=qwen2.5:3b`, `"Quel est le sens de AL-01 ?"` | **PASS** | `200 OK`, `103,99 s` (froid CPU), `status=answered`, **`2` citations** |

---

## 4. Remarque technique

- Ollama `0.40.22` sur Windows rejette le chemin relatif `./training/outputs/...` dans `FROM` (`Error: 400 Bad Request: invalid model name`) ; l'utilisation du chemin absolu `C:\Users\USER\Downloads\projet_MAINTiDOC\training\outputs\qwen2.5-3b-maintidoc-ft-q4_k_m.gguf` a résolu le problème.
- Le modèle par défaut dans `app/core/config.py` (`OLLAMA_MODEL`) n'a pas été modifié automatiquement ; la bascule s'effectue proprement via `OLLAMA_MODEL=qwen2.5:3b-maintidoc-ft` (ou `OLLAMA_MODEL=qwen2.5:3b` pour le fallback).
