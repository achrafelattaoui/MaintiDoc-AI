# 18 — Index Central des Classes et Fonctions Clés

Cet index regroupe les classes et fonctions vérifiées directement dans les fichiers sources, avec leur emplacement exact (fichier et numéro de ligne).

## Authentification, Sécurité & Uploads (`app/core/`)
| Symbole | Fichier & Ligne | Rôle |
|---|---|---|
| `check_login_rate_limit` | `app/core/auth.py` (L42) | Vérifie si l'utilisateur/IP dépasse la limite d'échecs |
| `record_failed_login` | `app/core/auth.py` (L50) | Enregistre une tentative de connexion échouée |
| `clear_failed_logins` | `app/core/auth.py` (L58) | Réinitialise le compteur après succès |
| `AuthenticatedUser` | `app/core/auth.py` (L63) | Modèle représentant l'utilisateur connecté et ses `access_groups` |
| `hash_password` / `verify_password` | `app/core/auth.py` (L75, L84) | Hachage et vérification sécurisée des mots de passe |
| `load_user_directory` / `sync_users_to_db` | `app/core/auth.py` (L131, L175) | Chargement et synchronisation des comptes en base |
| `authenticate_user` | `app/core/auth.py` (L184) | Validation identifiant (email/username) + mot de passe |
| `create_session_token` / `verify_session_token` | `app/core/auth.py` (L237, L274) | Génération et validation JWT avec vérification en base (`jti`) |
| `revoke_session` | `app/core/auth.py` (L330) | Révocation de session au logout |
| `set_auth_cookies` / `clear_auth_cookies` | `app/core/auth.py` (L340, L368) | Pose et suppression des cookies `HttpOnly` et CSRF |
| `get_current_user` | `app/core/auth.py` (L374) | Dépendance FastAPI extrayant l'utilisateur authentifié |
| `PostgresAuthStore` | `app/core/auth_store.py` (L39) | Store PostgreSQL (`ensure_tables_ready@L52`, `seed_accounts@L72`, `get_user_by_identifier@L105`, `record_session@L123`, `validate_session@L160`, `revoke_session@L186`) |
| `_resolve_role_and_groups` | `app/core/auth_store.py` (L20) | Associe rôle utilisateur et `access_groups` RBAC |
| `pseudonymize_user_id` / `redact_sensitive_text` | `app/core/audit.py` (L47, L59) | Pseudonymisation et masquage des logs d'audit |
| `log_audit_event` / `enforce_audit_retention` | `app/core/audit.py` (L85, L117) | Écriture et purge des événements d'audit |
| `UserQuotaLimiter` | `app/core/audit.py` (L149) | Limitation de quota par utilisateur |
| `validate_uploaded_file` / `_has_valid_magic_bytes` | `app/core/uploads.py` (L44, L32) | Contrôle d'intégrité binaire des fichiers uploadés |

## Audio ASR (`app/audio/asr.py`)
| Symbole | Fichier & Ligne | Rôle |
|---|---|---|
| `TranscriptionResult` | `app/audio/asr.py` (L43) | Structure résultat (texte, langue, durée, confiance) |
| `ASREngine` | `app/audio/asr.py` (L60) | Interface abstraite du moteur de transcription |
| `validate_audio_upload` / `_has_valid_audio_magic_bytes` | `app/audio/asr.py` (L86, L72) | Validation format, taille et magic bytes audio |
| `FasterWhisperEngine` | `app/audio/asr.py` (L133) | Implémentation locale CPU `INT8` (`_get_model@L141`, `transcribe_file@L162`) |
| `transcribe_audio_bytes` | `app/audio/asr.py` (L204) | Transcription directe d'un flux mémoire |

## Ingestion Documentaire (`app/rag/ingest.py`)
| Symbole | Fichier & Ligne | Rôle |
|---|---|---|
| `clean_table_cell` | `app/rag/ingest.py` (L27) | Nettoyage des cellules de tableaux PDF |
| `compute_ingest_config_hash` / `compute_sha256` | `app/rag/ingest.py` (L41, L50) | Empreintes de reproductibilité et déduplication |
| `DocumentExtractor` | `app/rag/ingest.py` (L55) | Extracteur PDF (`extract_document@L63`, `_detect_figure_id@L315`, `_attempt_ocr@L322`) |

## Serveur MCP & Sécurité HITL (`mcp_server/`)
| Symbole | Fichier & Ligne | Rôle |
|---|---|---|
| `get_approval_secret` | `mcp_server/security.py` (L23) | Récupération contrôlée du secret HMAC |
| `compute_content_hash` / `compute_idempotency_key` | `mcp_server/security.py` (L50, L56) | Intégrité des paramètres et prévention de doublons |
| `generate_approval_token` / `verify_approval_token` | `mcp_server/security.py` (L68, L105) | Signature et vérification cryptographique HITL |
| `hash_token_identifier` | `mcp_server/security.py` (L176) | Hachage des identifiants de jetons pour stockage |
| `McpServer` | `mcp_server/server.py` (L83) | Serveur MCP (`handle_request@L89`, `execute_tool@L178`, `_get_equipment_history@L262`, `_get_open_tickets@L301`, `_create_ticket@L337`) |
| `run_stdio_server` | `mcp_server/server.py` (L465) | Boucle JSON-RPC sur entrée/sortie standard |

## Bot Telegram (`telegram_bot/`)
| Symbole | Fichier & Ligne | Rôle |
|---|---|---|
| `BotConfig` (`from_env`) | `telegram_bot/config.py` (L16, L29) | Chargement et validation de configuration |
| `parse_allowed_user_ids` / `is_authorized` | `telegram_bot/access_control.py` (L9, L19) | Liste blanche numérique Default Deny |
| `UserRateLimiter` | `telegram_bot/access_control.py` (L28) | Limitation de débit par utilisateur (`allow@L36`, `reset_user@L48`) |
| `MaintiDocBotHandlers` | `telegram_bot/handlers.py` (L45) | Commandes `/start`, `/help`, `/id`, `/status`, `/reset` et messages texte |
| `MaintiDocApiClient` | `telegram_bot/api_client.py` (L26) | Client HTTP FastAPI (`_ensure_auth@L55`, `check_health@L76`, `ask@L88`) |
| `format_citations` / `format_rag_response` / `split_message` | `telegram_bot/message_formatter.py` (L10, L36, L55) | Formatage des réponses et découpage <= 4096 caractères |

## Scripts & Fine-Tuning (`scripts/`, `training/`)
| Symbole | Fichier & Ligne | Rôle |
|---|---|---|
| `build_agent` / `handle_human_approval` / `display_agent_output` | `scripts/ask.py` (L23, L71, L138) | Exécution CLI de l'agent avec approbation HITL |
| `validate_corpus` | `scripts/check_corpus.py` (L38) | Audit d'intégrité des PDF du corpus |
| `ingest_document` / `load_legacy_precomputed_embeddings` | `scripts/ingest_corpus.py` (L68, L24) | Pipeline CLI d'ingestion documentaire |
| `LegacyRetriever` / `run_comparison` | `scripts/compare_with_legacy.py` (L73, L183) | Comparaison RAG hybride vs legacy |
| `QLoRATrainingConfig` / `validate_datasets` / `validate_environment_and_datasets` / `run_training` | `training/train_qlora_qwen25_v2.py` (L17, L39, L52, L71) | Configuration, vérifications CUDA et entraînement QLoRA v2 |
