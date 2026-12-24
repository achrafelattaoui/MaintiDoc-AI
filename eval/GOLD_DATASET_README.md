# Dataset Gold v2 — MaintiDoc (`eval/gold_v2.jsonl`)

## 1. Provenance des données

Toutes les questions, réponses attendues et références de pages ont été vérifiées directement sur le document source officiel du dépôt :
- **Document** : `SAN-MAN-001` (`legacy/Manuel_Maintenance_SAN_Projet_Integrateur.pdf`)
- **Révision de référence** : `1.1` (Octobre 2026, couverture page 1).
  - *Incohérence documentée* : l'annexe (page 9) mentionne `revision=1.0` dans ses conseils d'indexation.
- **Équipement cible** : `SAN-LAB-2000` (baie SAN fictive à 2 contrôleurs et 2 fabrics FC).
- **Images réelles associées** :
  - `data/processed/images/SAN-MAN-001_p02_image_01.png` (`FIG-01`)
  - `data/processed/images/SAN-MAN-001_p03_image_01.png` (`FIG-02`)
  - `data/processed/images/SAN-MAN-001_p04_image_01.png` (`FIG-03`)
  - `data/processed/images/SAN-MAN-001_p05_image_01.png` (`FIG-04`)
  - `data/processed/images/SAN-MAN-001_p06_image_01.png` (`FIG-05`)
  - `data/test/photo_facade_led.png` (photographie de test d'un voyant orange)
- Le dataset initial [gold.jsonl](file:///c:/Users/USER/Downloads/projet_MAINTiDOC/eval/gold.jsonl) (Q01–Q12) est conservé intact. Ses 12 questions sont mappées dans `gold_v2.jsonl` via `legacy_qid` (`Q001`–`Q012`).

---

## 2. Justification du nombre de scénarios (115 vs 150)

Le manuel `SAN-MAN-001` ne comporte que **9 pages** (dont la page 1 est la couverture, la page 8 est blanche et la page 9 est l'index) : soit **6 pages de contenu technique dense**, 5 schémas, 5 codes d'alarmes (`AL-00` à `AL-04`), 3 procédures (`DIAG-FC-01`, `DISC-02`, `PROC-SAN-01`) et 4 tickets historiques (`INC-104` à `INC-130`).

Conformément à la règle interdisant de fabriquer des données ou de multiplier artificiellement des variantes quasi-identiques, **115 scénarios distincts et non redondants** ont été construits et vérifiés.

---

## 3. Répartition des scénarios

### Par catégorie (`question_type`)
| Catégorie | Nombre | Description |
| :--- | :---: | :--- |
| `table_lookup` | 17 | Extraction exacte depuis les tableaux (p.2, p.3, p.4, `ALARM-TAB-01` p.5, p.6, p.7, p.9) |
| `factual` | 15 | Faits généraux, périmètre, règles préalables, limites du corpus |
| `unanswerable` | 15 | Informations absentes du manuel (RAID, firmware, IP, iSCSI, autres équipements) et opérations hors périmètre (`failover`, `LUN`, `zoning`) |
| `alarm_diagnosis` | 12 | Diagnostic des alarmes `AL-00` à `AL-04` et limites d'interprétation visuelle |
| `visual_diagram` | 11 | Questions nécessitant la lecture des schémas `FIG-01` à `FIG-05` |
| `maintenance_procedure` | 10 | Étapes des procédures `DIAG-FC-01`, `DISC-02`, `PROC-SAN-01` et escalade |
| `technical_code` | 10 | Identification des codes (`AL-*`, `DIAG-FC-01`, `DISC-02`, `PROC-SAN-01`, `INC-*`, `WWPN`, `B01`–`B06`) |
| `component` | 9 | Rôles et vérifications des composants (HBA, contrôleurs, enceinte, disques, supervision) |
| `multi_hop` | 9 | Synthèses croisant plusieurs pages (ex. alarme p.5 + procédure p.3/4 + historique p.7) |
| `ambiguous` | 7 | Questions incomplètes ou photos sans code d'alarme nécessitant une clarification |

### Par split (`train` / `val` / `test`)
- **`train`** : 72 scénarios (62,6 %)
- **`val`** : 23 scénarios (20,0 %)
- **`test`** : 20 scénarios (17,4 %) — *indépendant, non utilisé pour l'ajustement du reranker.*

### Par comportement et modalité
- **Comportements (`expected_behavior`)** : `answered` (93), `abstained` (15), `needs_clarification` (7).
- **Modalités (`modality`)** : `text` (101), `image` (8), `text_image` (6).

---

## 4. Schéma JSONL

```json
{
  "question_id": "Q005",
  "split": "test",
  "question": "Quel est le sens de AL-01 ?",
  "question_type": "alarm_diagnosis",
  "expected_answer": "AL-01 correspond à un voyant Orange...",
  "relevant_document": "SAN-MAN-001",
  "relevant_pages": [5],
  "relevant_evidence_ids": [],
  "relevant_chunk_ids": [],
  "expected_behavior": "answered",
  "modality": "text",
  "source_revision": "1.1",
  "annotation_status": "verified",
  "legacy_qid": "Q05"
}
```

---

## 5. Limites et scénarios nécessitant une validation humaine

1. **`relevant_evidence_ids` et `relevant_chunk_ids` vides (`[]`)** : L'instance PostgreSQL MaintiDoc n'étant pas active sur le port 5432 lors de la Phase 2, ces identifiants de chunks ne sont pas inventés et restent vides jusqu'à vérification en base indexée.
2. **Scénarios marqués `needs_human_review` (3 cas)** :
   - `Q082` : Croisement de la photo réelle `data/test/photo_facade_led.png` avec un code `AL-02` fourni dans la question.
   - `Q088` : Formulation volontairement vague (*« alerte sur un composant »*) pour tester le seuil de déclenchement de clarification.
   - `Q090` : Formulation ambiguë sur la latence d'un volume (*« Le volume est lent, faut-il escalader ? »*).

---

## 6. Validation automatique

```powershell
.venv\Scripts\python.exe eval\validate_gold.py --gold eval\gold_v2.jsonl --out eval\gold_v2_validation_report.json
```
