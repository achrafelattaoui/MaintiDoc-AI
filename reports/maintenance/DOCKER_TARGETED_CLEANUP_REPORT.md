# Rapport — Nettoyage Docker Ciblé

**Date :** 2026-12-24  
**Verdict :** `PASS`

---

## 1. Vérifications Préalables et Suppressions Effectuées

| Image | ID exact vérifié | Conteneurs associés | Action | Espace Docker libéré (unique) |
|---|---|---:|---|---:|
| `maintidoc-ai:phase13.5` | `sha256:b8a01fe71317208d439ff87b0f4d9974e0abe658ffd1618799f247a414cd83eb` | `0` | `docker image rm` (**Supprimée**) | **`~2,35 Go`** |
| `maintidoc-telegram-bot:phase18` | `sha256:d3cffcf2c46cb829d2d50fba9498fa0a7024cee89194c2bb980fed502c6e43d4` | `0` | `docker image rm` (**Supprimée**) | **`~81 Ko`** |

- Aucun nettoyage global exécuté (`docker system prune` / `volume prune` non utilisés).
- Aucune compaction lancée (`wsl --shutdown`, `diskpart`, `Optimize-VHD` non exécutés).

---

## 2. État Après Suppression

| Métrique | Avant | Après |
|---|---:|---:|
| **Images Docker restantes** | `32` | **`30`** (`47,89 Go`, dont `18,45 Go` récupérables) |
| **Conteneurs protégés** | Intacts | **Intacts** (FraudLens + MaintiDoc actifs + `maintidoc-api-phase12-2d*`) |
| **Volumes FraudLens + MaintiDoc** | `14` | **`14` intacts** |
| **`docker_data.vhdx`** | `85,27 Go` | `85,27 Go` (non compacté, comme demandé) |
| **Espace libre Windows `C:`** | `2,25 Go` (`2 416 447 488` o) | **`2,25 Go`** (`2 416 185 344` o) |

*(Comme prévu, la suppression d'images libère l'espace à l'intérieur de `docker_data.vhdx` sans réduire sa taille physique sur `C:` tant qu'une compaction à froid n'est pas autorisée.)*

---

## 3. Vérifications FraudLens et MaintiDoc AI

- **FraudLens :** `13` conteneurs actifs (`Up 7 hours`) et `2` arrêtés (`fraudlens-cloudflared`, `fraudlens-airflow-init`) intacts ; `7` volumes `fraudlens_*` intacts.
- **MaintiDoc AI :** `maintidoc-api` (`healthy`), `maintidoc-telegram-bot` (`healthy`), `maintidoc-postgres` (`Up`), `maintidoc-ai:phase12.2` + `maintidoc-api-phase12-2d*` et `7` volumes `maintidoc_*` intacts.
- **Incidents :** aucun.
