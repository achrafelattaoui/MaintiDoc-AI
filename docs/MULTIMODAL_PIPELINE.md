# Pipeline Multimodal

## Entrées supportées
- **Texte seul :** Recherche BGE-M3 + FTS + CLIP texte-image ; génération avec `qwen2.5:3b` (`CPU_DEMO`).
- **Image seule / Texte + Image :** Redimensionnement borné (`MAX_IMAGE_DIM=256`), recherche visuelle CLIP ViT-B/32 (`512-d`) sur `image_items`, analyse visuelle via `qwen2.5vl:3b` (timeout `10 s` dans `analyze_request`).

## Règles métier multimodales
- Une **photo de voyant sans code d'alarme explicite** déclenche une demande de clarification (`needs_clarification`) si le diagnostic visuel reste non concluant.
- Une **question descriptive sur un schéma ou diagramme** (`FIG-01`..`FIG-05`, architecture, workflow) est traitée directement sans blocage de clarification inutile.
- Les images uploadées sont validées par `app/core/uploads.py` (extension, taille max 5 Mo, magic bytes PNG/JPEG/WEBP, anti-path-traversal).
