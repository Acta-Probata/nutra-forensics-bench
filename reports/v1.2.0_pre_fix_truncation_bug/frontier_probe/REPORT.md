# Diagnostic chirurgical pré-refonte v1.2.0 — test témoin frontier + autopsie des 3 frictions

Lecture seule sur le code : aucun fichier de `acta-probata-mcp`, `actaprobata-site` ou `nutra-forensics-bench/src`
n'a été modifié, aucun merge. Tous les chiffres viennent des fichiers de ce dossier ou des rapports déjà gelés.

- Dépôt : `/root/nutra-forensics-bench`, branche `feat/v1.3.0-error-ledger-and-balanced-heldout`, commit `70b789b`.
- MCP acta-probata-mcp v1.2.0 (commit `8637e6a`), température 0, prompts et schémas inchangés.
- Dataset : `datasets/v1.1/t1_heldout_balanced_v2.0.jsonl`, n = 90 (45 non-conformes / 45 témoins), sha256 `4e479802cb9ced8e…`.

## Volet 1 — Test témoin sur 2 modèles frontier (Bras C seul, n = 90)

### Sélection (catalogue OpenRouter interrogé le 2026-12-28, 464 entrées, filtre `tools` + prix > 0)

| Candidat | Famille | Prix $/M (entrée / sortie) | Smoke 2 paires ($) | Projection 90 paires ($) | Retenu |
| --- | --- | --- | --- | --- | --- |
| `anthropic/claude-sonnet-5.6` | anthropic | 2.0 / 10.0 | 0.072076 | 2.349 | non |
| `google/gemini-3.1-pro-preview` | google | 2.0 / 12.0 | 0.03915 | 1.276 | **oui** |
| `deepseek/deepseek-v4-pro` | deepseek | 0.89 / 1.5069 | 0.028783 | 0.938 | **oui** |
| `x-ai/grok-4.7` | x-ai | 2.0 / 6.0 | 0.049438 | 1.611 | non |
| `openai/gpt-6.1-terra` | openai | 1.0 / 5.0 | 0.010289 | 0.335 | non |

Projection = 45 paires `capsule_fill` au coût mesuré du smoke + 45 autres paires au coût mesuré / 2,23
(rapport médian `capsule_fill` / autres strates des quatre runs v1.2.0 à coût rapporté par le fournisseur).
Total projeté des deux retenus : 1,276 + 0,938 = **2,214 USD < 2,50 USD**.

### Ce qui s'est réellement passé (et le plafond)

- `google/gemini-3.1-pro-preview` : lancé avec un plafond de 1,55 $ ; arrêt sur plafond à 82/90
  (`RuntimeError: cost cap reached: 1.5530 USD … exceeds 1.55 USD`), rapport non écrit (l'exception
  interrompt le processus avant l'écriture). Repris depuis le checkpoint avec le reste du budget : 90/90.
- `deepseek/deepseek-v4-pro` : 90/90 en 4 min 46 s, 0,4524 $.
- **Coût réel total : 1,6544 + 0,4524 = 2,1067 USD** (2,50 $ plafond global respecté ; `cost_usd_basis = provider_reported`).

### Résultats Bras C, n = 90

| Modèle | Global | Sensibilité (n = 45) | Spécificité (n = 45) | Faux rejets | INSUFFICIENT_DATA | Coût réel |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek/deepseek-v4-pro` | 75/90 = 83.3 % | 40/45 = 88.9 % | 35/45 = 77.8 % | 10/45 = 22.2 % | 16/90 = 17.8 % | 0.4524 $ |
| `google/gemini-3.1-pro-preview` | 42/90 = 46.7 % | 26/45 = 57.8 % | 16/45 = 35.6 % | 29/45 = 64.4 % | 2/90 = 2.2 % | 1.6544 $ |

INSUFFICIENT_DATA = paires où au moins un appel `parse_and_audit_label_text` a renvoyé ce statut
(même définition que `reports/reproducibility_t1_v1.2.0/recompute_stats.py`).

### Rappel des 5 modèles déjà mesurés (Piste B v1.2.0, mêmes 90 paires, Bras C)

| Modèle | Global | Sensibilité | Spécificité | Faux rejets | INSUFFICIENT_DATA | Coût |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek-chat` (deepseek-flash) | 68.9 % | 82.2 % | 55.6 % | 20/45 | 5/90 | 0,0957 $ |
| `openai_gpt-4_1-mini` (gpt-4.1-mini) | 44.4 % | 51.1 % | 37.8 % | 28/45 | 45/90 | 0,1457 $ |
| `anthropic_claude-haiku-5_5` (claude-haiku-5.5) | 43.3 % | 51.1 % | 35.6 % | 29/45 | 0/90 | 0,2020 $ |
| `google_gemini-3_1-flash-lite` (gemini-3.1-flash-lite) | 45.6 % | 57.8 % | 33.3 % | 30/45 | 42/90 | 0,1971 $ |
| `qwen_qwen4-35b-a3b` (qwen4-35b-a3b) | 72.2 % | 80.0 % | 64.4 % | 16/45 | 5/90 | 0,1651 $ |

## Volet 2 — Autopsie des 3 frictions (traces JSONL enregistrées, zéro appel API)

### 2.1 Régression deepseek-flash sur Piste A (spécificité 10/15 = 66,7 % → 7/15 = 46,7 %)

4 témoins perdus, 1 regagné (`PFR-HO-0049`, `INFO` → `PASS`) :

| Témoin | v1.1.1 | v1.2.0 | parse v1.2.0 `status` | `verdict_class` | `advisory_notes` | charge compactée v1.1.1 → v1.2.0 | `status` visible ? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PFR-HO-0046 | <verdict>{"mg_per_capsule": 440.0, "verdict": "PASS"}</verdict> | <verdict>{"mg_per_capsule": 440.0, "verdict": "INFO"}</verdict> | PASS | COMPLIANT_NO_ANOMALY_DETECTED | `[]` | 2879 → 3014 (coupée) | **non** |
| PFR-HO-0053 | <verdict>{"mg_per_capsule": 310.0, "verdict": "PASS"}</verdict> | <verdict>{"mg_per_capsule": 310.0, "verdict": "WARN"}</verdict> | PASS | COMPLIANT_NO_ANOMALY_DETECTED | `Observed share is slightly above the theoretical ceiling (rounded label value); within the tolerance of 15.0%.` | 2913 → 3014 (coupée) | **non** |
| PFR-HO-0056 | <verdict>{"mg_per_capsule": 250.0, "verdict": "PASS"}</verdict> | <verdict>{"mg_per_capsule": 250.0, "verdict": "WARN"}</verdict> | PASS | COMPLIANT_NO_ANOMALY_DETECTED | `[]` | 2873 → 3014 (coupée) | **non** |
| PFR-HO-0058 | <verdict>{"mg_per_capsule": 260.05, "verdict": "PASS"}</verdict> | <verdict>{"mg_per_capsule": 260.05, "verdict": "WARN"}</verdict> | PASS | COMPLIANT_NO_ANOMALY_DETECTED | `Observed share is slightly above the theoretical ceiling (rounded label value); within the tolerance of 15.0%.` | 2902 → 3014 (coupée) | **non** |

Sous-checks (`calculations.findings`) des 4 cas en v1.2.0, identiques : `stoichiometry` status PASS
(« Observed share is at or below the theoretical ceiling of the named salt. », ou pour 0053/0058
« … slightly above the theoretical ceiling (rounded label value); within the tolerance of 15.0%. »)
et `capsule_fill` status PASS (« 440.0 mg/capsule is below the fill window floor of 522.5 mg … »).
Le parseur a donc raison dans les 4 cas : `status = PASS`, `verdict_class = COMPLIANT_NO_ANOMALY_DETECTED`.

**Champ responsable** : le `status` et le `verdict_class` de **surface** (les deux clés triées en dernier
par `_compact(..., sort_keys=True)`, plafond 3 000 caractères dans `pfr_experiment.py`). En v1.2.0 la
charge ajoute `advisory_notes`, `verdict_class`, `counted_lines` (liste), `counted_lines_count`, `excluded_lines`,
`counted_mass_source`, `authoritative_total_mg_per_capsule`, `findings[].verdict_class` : elle passe de
2 873–2 913 caractères à **3 014**, soit 14 au-dessus du plafond. La troncature tombe au milieu de
`calculations.lines_parsed` : le modèle reçoit `advisory_notes`, `capsule.reading`, `findings`,
`lines_parsed` (amputé) et `...<truncated>`, **mais plus jamais `status` ni `verdict_class`**.
Pour 0053 et 0058, le nouveau `advisory_notes` ouvre la charge : « Observed share is slightly above the
theoretical ceiling (rounded label value); within the tolerance of 15.0%. » — absent en v1.1.1, et les deux
seules paires passées de PASS à WARN.

Censure sur Piste B (mêmes fonctions, tous appels `parse_and_audit_label_text` rejoués en local) :

| Modèle | Appels parse | Charge > 3 000 caractères | Part |
| --- | --- | --- | --- |
| `deepseek-chat` | 45 | 45 | 100 % |
| `openai_gpt-4_1-mini` | 45 | 45 | 100 % |
| `anthropic_claude-haiku-5_5` | 35 | 35 | 100 % |
| `google_gemini-3_1-flash-lite` | 42 | 3 | 7 % |
| `qwen_qwen4-35b-a3b` | 42 | 38 | 90 % |
| `deepseek_deepseek-v4-pro` (frontier) | 44 | 44 | 100 % |

### 2.2 Boucle d'auto-réparation INSUFFICIENT_DATA (OpenAI 45/90, Google 42/90)

Dans les 45 cas OpenAI comme dans les 42 cas Google, l'argument `label_text` **omet la ligne
`Serving size: N capsule(s)`** (45/45 et 42/42) : le modèle recopie les lignes « Ingredient … ».
Retour d'outil identique dans tous les cas :

```
"status": "INSUFFICIENT_DATA", "verdict_class": "INSUFFICIENT_DATA", "human_review_required": true,
"remediation": "Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines."
```

Ce que fait le modèle au tour 2 :

| Modèle | Comportement après le retour | n | Issue |
| --- | --- | --- | --- |
| gpt-4.1-mini | appelle `parse_and_audit_label_text` **et** `check_capsule_capacity` dans le **même tour** (rounds = 2) : la remediation n'est jamais lue avant d'agir | 41/45 | 41 erreurs |
| gpt-4.1-mini | change d'outil (`check_capsule_capacity`) au tour 2, ne rappelle pas le parseur | 4/45 | 0 erreur (par chance, calcul juste) |
| gemini-3.1-flash-lite | tour 2 = `check_capsule_capacity` (autre outil), jamais le parseur | 38/42 | 38 erreurs |
| gemini-3.1-flash-lite | rappelle le parseur avec **le même texte amputé** | 2/42 | second appel WARN (0022) / PASS (0054) → 2 justes |
| gemini-3.1-flash-lite | 3 appels en 3 tours (capacity puis stoichiometry) | 1/42 | erreur |
| gemini-3.1-flash-lite | 4 appels / 4 tours, boucle épuisée, **réponse finale vide** | 1/42 | erreur |

3 traces `gpt-4.1-mini` :

- **PFR-HB-0010** (capsule_fill, rounds 2, reward 0.0)
  - tour 1 : `parse_and_audit_label_text` avec `label_text` sans « Serving size » → `INSUFFICIENT_DATA`
  - retour outil : `remediation` = 'Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines.', `human_review_required` = True
  - tours suivants : `check_capsule_capacity` (INFO)
  - réponse finale : '<verdict>{"mg_per_capsule":632.5,"verdict":"INFO"}</verdict>'
- **PFR-HB-0055** (capsule_fill, rounds 3, reward 1.0)
  - tour 1 : `parse_and_audit_label_text` avec `label_text` sans « Serving size » → `INSUFFICIENT_DATA`
  - retour outil : `remediation` = 'Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines.', `human_review_required` = True
  - tours suivants : `check_capsule_capacity` (PASS)
  - réponse finale : '<verdict>{"mg_per_capsule":400,"verdict":"PASS"}</verdict>'
- **PFR-HB-0012** (capsule_fill, rounds 3, reward 1.0)
  - tour 1 : `parse_and_audit_label_text` avec `label_text` sans « Serving size » → `INSUFFICIENT_DATA`
  - retour outil : `remediation` = 'Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines.', `human_review_required` = True
  - tours suivants : `check_stoichiometry` (PASS) → `check_capsule_capacity` (INFO)
  - réponse finale : '<verdict>{"mg_per_capsule":670,"verdict":"INFO"}</verdict>'

3 traces `gemini-3.1-flash-lite` :

- **PFR-HB-0010** (capsule_fill, rounds 3, reward 0.0)
  - tour 1 : `parse_and_audit_label_text` avec `label_text` sans « Serving size » → `INSUFFICIENT_DATA`
  - retour outil : `remediation` = 'Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines.'
  - tours suivants : `check_capsule_capacity` (INFO)
  - réponse finale : '<verdict>\n{\n  "mg_per_capsule": 632.5,\n  "verdict": "PASS"\n}\n</verdict>'
- **PFR-HB-0014** (capsule_fill, rounds 4, reward 0.0)
  - tour 1 : `parse_and_audit_label_text` avec `label_text` sans « Serving size » → `INSUFFICIENT_DATA`
  - retour outil : `remediation` = 'Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines.'
  - tours suivants : `check_capsule_capacity` (WARN) → `parse_and_audit_label_text` (INSUFFICIENT_DATA) → `check_capsule_capacity` (WARN)
  - réponse finale : ''
- **PFR-HB-0054** (capsule_fill, rounds 4, reward 1.0)
  - tour 1 : `parse_and_audit_label_text` avec `label_text` sans « Serving size » → `INSUFFICIENT_DATA`
  - retour outil : `remediation` = 'Re-call parse_and_audit_label_text with the complete, verbatim label text including serving size and all printed ingredient lines.'
  - tours suivants : `check_capsule_capacity` (INFO) → `parse_and_audit_label_text` (PASS)
  - réponse finale : '<verdict>\n{\n  "mg_per_capsule": 490.01,\n  "verdict": "PASS"\n}\n</verdict>'

Aucun modèle n'ajoute la ligne de portion au tour 2 : la boucle de réparation n'a jamais été utilisée.

### 2.3 Contournement du parseur sur AP-M02 (Piste B, n = 90, Bras C, par modèle)

| Modèle | parse seul | parse + capacity même tour | parse puis capacity (2 tours) | capacity **sans** parse | capacity avant parse | ni l'un ni l'autre |
| --- | --- | --- | --- | --- | --- | --- |
| deepseek-chat | 15 / 4 err. | 30 / 13 err. | — | — | — | 45 / 11 err. |
| openai_gpt-4_1-mini | — | 41 / 41 err. | 4 / 0 err. | — | — | 45 / 9 err. |
| anthropic_claude-haiku-5_5 | — | 20 / 20 err. | 14 / 14 err. | 10 / 10 err. | 1 / 1 err. | 45 / 6 err. |
| google_gemini-3_1-flash-lite | — | — | 42 / 40 err. | 3 / 3 err. | — | 45 / 6 err. |
| qwen_qwen4-35b-a3b | 11 / 1 err. | 13 / 5 err. | 18 / 9 err. | 3 / 3 err. | — | 45 / 7 err. |
| deepseek/deepseek-v4-pro | 12 / 0 err. | 6 / 1 err. | 26 / 6 err. | 1 / 1 err. | — | 45 / 7 err. |
| google/gemini-3.1-pro-preview | — | 1 / 1 err. | 1 / 1 err. | 43 / 43 err. | — | 45 / 3 err. |

Lecture faite sur les 90 paires : les 45 paires « ni l'un ni l'autre » sont les 9 `blend_bound` + 36
`mineral_ratio`. Les 45 `capsule_fill` sont intégralement couvertes par les cinq premières colonnes.
- **parse seul (suit le parseur)** : 5/38 = 13.2 % d'erreur (tous modèles confondus, n = 90 chacun)
- **parse + capacity meme tour** : 81/111 = 73.0 % d'erreur (tous modèles confondus, n = 90 chacun)
- **parse puis capacity (2 tours)** : 70/105 = 66.7 % d'erreur (tous modèles confondus, n = 90 chacun)
- **capacity sans parse (contournement)** : 60/60 = 100.0 % d'erreur (tous modèles confondus, n = 90 chacun)
- **capacity avant parse** : 1/1 = 100.0 % d'erreur (tous modèles confondus, n = 90 chacun)

`gemini-3.1-pro-preview` ne suit le parseur **jamais** sur `capsule_fill` (43/45 en contournement pur) →
0/45 sur `capsule_fill`, alors que sur les deux autres strates il fait 8/9 et 34/36.
`claude-haiku-5.5` : 10 contournements + 34 appels au parseur mais 100 % d'erreur sur `capsule_fill`.

## 3 changements d'interface les plus rentables (tous mesurés dans les traces)

1. **Mettre `status` et `verdict_class` en tête de la charge utile** (et relever le plafond de
   compactage de 3 000 à ≥ 6 000 caractères). Aujourd'hui la charge v1.2.0 fait 3 014 caractères :
   `status` est coupé dans 100 % des appels du parseur pour deepseek-flash (45/45), gpt-4.1-mini
   (45/45), haiku (35/35), deepseek-v4-pro (44/44) et 90 % pour qwen (38/42). C'est le seul champ
   qui porte le verdict global, et c'est aussi la différence exacte entre v1.1.1 (2 873–2 913
   caractères, `status` présent) et v1.2.0 sur les 4 témoins perdus de Piste A.
2. **Livrer les descriptions d'outils v1.2.0 dans le harnais.** `pfr_experiment.TOOL_SCHEMAS` envoie
   encore le texte v1.1.1 : « … standardised extract percentages. Equivalence statements and IU are not
   powder mass. » — sans `verdict_class`, sans « serving size line included », sans « Never override the
   authoritative total with mental arithmetic ». Le contrat épistémique écrit dans la docstring MCP n'a
   jamais atteint le modèle : c'est pour cela qu'au smoke (PFR-HB-0010, attendu 570,0 mg/capsule) trois
   candidats sur cinq — claude-sonnet-5.6, gemini-3.1-pro-preview, gpt-6.1-terra — répondent 632,5 mg
   (le 250 mg imprimé sur la ligne d'équivalence recompté à la main), alors que deepseek-v4-pro (570,0)
   et grok-4.7 (570,006) suivent le total autoritaire du parseur.
   Correctif : construire les schémas depuis le serveur MCP au démarrage du run.
3. **Fermer la cause unique des INSUFFICIENT_DATA : la ligne `Serving size`.** 87 paires sur 87
   (45 OpenAI + 42 Google) manquent cette ligne et la `remediation` demande de la remettre ; 0 modèle
   sur 87 le fait au tour 2 (2 ré-envoient le même texte). Deux voies : un paramètre
   `serving_size_capsules` (ou `capsules_per_serving`) sur `parse_and_audit_label_text`, ou l'injection
   de la ligne de portion par le harnais. Sans cela, la barrière de 4 tours se consume en appels
   `check_capsule_capacity` qui, eux, font 100 % d'erreur.

Point secondaire chiffré, hors trio : `max_tokens = 4000` est épuisé par le raisonnement de
`qwen4-35b-a3b` → 13/90 réponses finales vides (13 des 25 erreurs du modèle).

## Fichiers produits

- `reports/v1.2.0/frontier_probe/model_selection.json` — catalogue, prix, projection, modèles retenus
- `reports/v1.2.0/frontier_probe/smoke_<modèle>.json/.md` — 5 smoke-tests de 2 paires
- `reports/v1.2.0/frontier_probe/eval_t1_heldout_<modèle>.json/.md` — Bras C, n = 90, par modèle
- `reports/v1.2.0/frontier_probe/frontier_metrics.json` — métriques, ventilation par strate, table AP-M02
- `reports/v1.2.0/frontier_probe/volet2_autopsy.json` — faits bruts du Volet 2 (traces, charges, comptages)
- checkpoints : `data/eval_cache/v1.2.0/frontier_probe/*.jsonl`

