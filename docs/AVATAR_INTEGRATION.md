# Intégration de l'Avatar `MaintiDoc AI`

## Fichiers
- **Asset vectoriel :** `app/static/maintidoc-avatar.svg` (robot minimaliste tenant un document technique, fond transparent, palette `#1f4e79`, `#4a90d9`, `#ffffff`).
- **Composant JS :** `app/static/avatar.js` (`MaintiDocAvatar.create`, `MaintiDocAvatar.setState`, montage automatique sur `[data-maintidoc-avatar]` et repli SVG inline `FALLBACK_SVG` en cas d'erreur de chargement).
- **Styles :** `app/static/style.css` (tailles `sm` 32 px, `md` 42 px / 36 px mobile, `lg` 52 px / 44 px mobile, et `@media (prefers-reduced-motion: reduce)`).
- **Intégration UI :** `app/templates/index.html` (header, états `idle`, `thinking`, `responding`, `error`, et bulle utilisateur sans avatar).
