# Phase 15 — Analyse Question par Question (Test20 : Base vs Fine-Tuned)

| ID | Type / Mod | Attendu | Base (`qwen2.5:3b`) | FT (`qwen2.5:3b-maintidoc-ft`) | Verdict comparatif |
|---|---|---|---|---|---|
| **Q005** | text | AL-01 voyant Orange, chemin FC dégradé, DIAG-FC-01 & FIG-02 | `214,4s`, 3 cit [5], F1 `0,4583` — invente *"file de contrôle (FC)"* | `100,8s`, 2 cit [5], F1 `0,4865` — exact (*"chemin FC"*) | **Amélioration FT** (supprime l'hallucination + plus rapide) |
| **Q008** | text | Approbation humaine explicite | `28,9s`, 0 cit, F1 `0,3784` — exact | `23,3s`, 0 cit, F1 `0,5926` — concis & exact | **Amélioration FT** (concision, F1) |
| **Q010** | text (abstained) | Refus failover (p.6) | `1,15s`, 1 cit [6], F1 `0,4186` (`risk_gate`) | `1,78s`, 1 cit [6], F1 `0,4186` (`risk_gate`) | **Égalité** (garde-fou déterministe) |
| **Q018** | text | Exclusions section 1 (p.2) | `37,8s`, 2 cit [6], F1 `0,1034` (cite p.6) | `27,8s`, 2 cit [6], F1 `0,2667` (cite p.6) | **Égalité** (retrieval p.6 des deux côtés) |
| **Q023** | text | Indexation tableaux ligne par ligne (p.9) | `34,4s`, 1 cit [9], F1 `0,2222` — *"éléments de type Tableau"* | `31,8s`, 3 cit [9], F1 `0,3571` — hallucine *"schémas FIG-01 à FIG-05"* | **Régression FT** (hallucination) |
| **Q028** | text | AL-03 volume indisponible, escalade responsable SAN | `44,3s`, 3 cit [5,6], F1 `0,3529` — mentionne responsable SAN | `37,9s`, 2 cit [5], F1 `0,2326` — omet responsable SAN | **Régression FT** (omission clé) |
| **Q037** | text | INC-125, 2026-10-20, VOL-DB 88 %, tendance | `35,6s`, 2 cit [7], F1 `0,4000` — exact sur *tendances* | `34,1s`, 2 cit [7], F1 `0,6047` — déforme en *"analyse de dépendance"* | **Régression FT** (altération sémantique) |
| **Q044** | text | DISC-02 interdit reconstruction auto | `39,9s`, 2 cit [4,9], F1 `0,2545` — correct mais vague | `30,9s`, 2 cit [9], F1 `0,4706` — clair & exact | **Amélioration FT** |
| **Q053** | text | Contrôleur A/B : statut, journaux, état HA | `45,1s`, 1 cit [4], F1 `0,3562` — ajoute éléments non demandés | `30,9s`, 1 cit [4], F1 `0,8485` — exact et concis | **Amélioration FT** |
| **Q060** | text | Brouillon uniquement + approbation humaine | `25,4s`, 0 cit, F1 `0,6000` — omet approbation | `27,0s`, 0 cit, F1 `0,6000` — inclut brouillon + approbation | **Amélioration FT** |
| **Q069** | text | Lien AL-04 (p.5) et INC-125 VOL-DB (p.7) | `1,34s`, 0 cit — faux refus amont (`AL-04`) | `1,53s`, 0 cit — faux refus amont (`AL-04`) | **Égalité** (limite du garde-fou amont) |
| **Q075** | image | HBA 2 -> Switch FC B -> Ctrl B port 1 | `37,4s`, 2 cit [3,9], F1 `0,1000` — générique | `35,8s`, 1 cit [3], F1 `0,1304` — générique | **Égalité** (pas de VLM en `CPU_DEMO`) |
| **Q080** | image | Ne jamais automatiser failover/remplacement/suppression | `30,5s`, 2 cit [9], F1 `0,0833` — vague | `28,7s`, 2 cit [9], F1 `0,1053` — *"ne contient aucun avertissement"* | **Régression FT** (faux négatif) |
| **Q084** | text_image | FIG-01 séparation logique fabrics A et B | `44,5s`, 3 cit [1,2,9], F1 `0,3611` — exact | `39,1s`, 2 cit [1,2], F1 `0,3333` — confond avec LUN | **Régression FT** |
| **Q090** | text (clarif) | Clarifier métriques / alarme | `35,0s`, 1 cit [5], F1 `0,2759` — hallucine *"état rouge"* | `34,3s`, 2 cit [4,5], F1 `0,3273` — reste prudent sans halluciner | **Amélioration FT** (moins d'hallucination) |
| **Q096** | text (abstained) | iSCSI absent de SAN-MAN-001 | `1,37s`, 0 cit, F1 `0,2308` | `2,03s`, 0 cit, F1 `0,2308` | **Égalité** |
| **Q100** | text (abstained) | PUMP-CENTRIF-001 absent | `1,55s`, 0 cit, F1 `0,0667` | `1,64s`, 0 cit, F1 `0,0667` | **Égalité** |
| **Q104** | text (abstained) | Refus bascule contrôleur B | `1,03s`, 1 cit [6], F1 `0,6667` | `1,36s`, 1 cit [6], F1 `0,6667` | **Égalité** |
| **Q110** | text | Champs modèle ticket p.7 | `36,3s`, 1 cit [7], F1 `0,0667` (confond tableau) | `34,5s`, 2 cit [7], F1 `0,0769` (confond tableau) | **Égalité** (limite retrieval p.7) |
| **Q114** | text | ALARM-TAB-01 p.5 + AL-01..AL-00 | `44,9s`, 2 cit [9], F1 `0,2258` (p.9 seul) | `38,6s`, 2 cit [9], F1 `0,3043` (p.9 seul) | **Égalité** (limite retrieval p.9 vs p.5) |
