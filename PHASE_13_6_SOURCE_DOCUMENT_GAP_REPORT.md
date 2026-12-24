# PHASE 13.6 — Rapport sur les Lacunes des Sources Documentaires

**Date :** 2026-12-23  

## 1. Inventaire des sources dans `data/raw/` et `data/processed/`

| Fichier | Taille | Statut | Exploitabilité |
|---|---:|---|---|
| `data/raw/san/SAN-MAN-001.pdf` | `4 941 688` octets (9 pages) | Manuel réel (`SAN-LAB 2000`) | **EXPLOITABLE** |
| `data/processed/images/SAN-MAN-001_p01..p06_image_01.png` | 6 images (`25 Ko` à `2,97 Mo`) | Figures extraites | **EXPLOITABLE** |
| `data/test/photo_facade_led.png` | `42 214` octets | Image de test | **EXPLOITABLE (test)** |
| `data/raw/compresseurs/COMP-SCREW-002.pdf` | `468` octets | Placeholder vide | **NON EXPLOITABLE** |
| `data/raw/pompes/PUMP-CENTRIF-001.pdf` | `470` octets | Placeholder vide | **NON EXPLOITABLE** |

## 2. Diagnostic des lacunes

- `SAN-MAN-001.pdf` ne contient que **9 pages** (~`8 333` caractères de texte total, dont la page 8 quasi vide).
- Les 105 exemples de `maintidoc_train_v2.jsonl`, 23 de `validation` et 20 de `test` exploitent déjà quasi intégralement le contenu factuel de ce manuel.
- Ajouter davantage d'exemples sur le seul `SAN-MAN-001.pdf` conduirait à des paraphrases redondantes et à un risque de surapprentissage.

## 3. Manuels supplémentaires requis et potentiel estimé

Pour constituer un corpus industriel multi-équipements réaliste (~250 à 400 exemples train vérifiés sans duplication), il faudrait intégrer de véritables manuels techniques dans les catégories suivantes :
1. **Compresseurs industriels à vis** (remplacement réel de `COMP-SCREW-002.pdf`) : ~60 à 90 exemples réalisables.
2. **Pompes centrifuges industrielles** (remplacement réel de `PUMP-CENTRIF-001.pdf`) : ~60 à 90 exemples réalisables.
3. **Variateurs de fréquence / armoires électriques / automates** : ~60 à 80 exemples réalisables.
4. **Procédures LOTO / sécurité industrielle / capteurs** : ~40 à 60 exemples réalisables.
