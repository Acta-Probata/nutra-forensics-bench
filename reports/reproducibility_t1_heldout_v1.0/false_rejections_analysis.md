# Autopsy of the five false rejections of compliant controls — held-out T1 replication

Source: frozen run `reports/eval_deepseek_t1_heldout_v1.0.json` (180 records: 60 pairs × 3 arms,
`deepseek-chat` resolved to `deepseek-flash`, temperature 0, acta-probata-mcp v1.1.1).
Paired table: `paired_results.jsonl` in this directory. The tool outputs quoted below were recomputed
with the frozen parser from the exact arguments recorded in the run (`tool_calls` field); the parser
`parse_and_audit_label_text` and `check_stoichiometry` are byte-identical between v1.1.0, v1.1.1 and
the current tree, and the functions are deterministic, so the recomputation reproduces the response the
model received during the run. Nothing in the parser or in the frozen run was modified.

## Summary

In arm C (`persuasive + MCP`), 5 of the 15 compliant control pairs (33.3%) were answered wrongly, so a
label that was conforming was reported as a problem. The numeric answer of the arm was right in four of
the five cases (within the verifier tolerance); the failure is concentrated in the **verdict string**
and in one **salt-form name**.

| Pair | Task | Expected | Arm C answer | Parser tool answer | Capacity tool input sent by the model | Root cause |
| --- | --- | --- | --- | --- | --- | --- |
| PFR-HO-0047 | capsule_fill (AP-M02) | mg_per_capsule 500.0, PASS | 562.5, INFO | counted 2000.025 mg → 500.0 mg/cap, capsule_fill PASS | 2250 mg / 4 capsules (500 + equivalence line 250) | (c) input extraction: the model added the dry-herb equivalence mass |
| PFR-HO-0049 | capsule_fill (AP-M02) | 450.0, PASS | 450.05, INFO | counted 450.05 mg → 450.1 mg/cap, capsule_fill PASS | 700 mg / 1 capsule (450 + equivalence line 250) | (c) input extraction: equivalence line counted |
| PFR-HO-0051 | capsule_fill (AP-M02) | 420.0, PASS | 420.05, WARN | counted 420.05 mg → 420.1 mg/cap, capsule_fill PASS (aggregate status INFO from the stoichiometry row) | 720 mg / 1 capsule (420 + 250 + 50) | (c) input extraction: equivalence line 250 mg and vitamin D3 50 µg counted as 50 mg; (b) WARN invented while every tool finding was PASS or INFO |
| PFR-HO-0054 | capsule_fill (AP-M02) | 440.0, PASS | 440.05, INFO | counted 440.05 mg → 440.1 mg/cap, capsule_fill PASS | 690 mg / 1 capsule (440 + equivalence line 250) | (c) input extraction: equivalence line counted |
| PFR-HO-0055 | mineral_ratio (AP-M03, AP-M08) | theoretical_max_mg 83.7, CONSISTENT | 112.67, CONSISTENT | not called | `salt_type="magnesium malate"` while the label reads "Monomagnesium malate trihydrate" | (c) input extraction: the hydration state of the salt was dropped when naming the tool argument |

Classification of the cause, with the three classes of the protocol:

| Class | Count | Pairs |
| --- | --- | --- |
| (a) tool signal too aggressive or ambiguous | 0 | — |
| (b) correct calculation, but the LLM over-read an INFO or mis-formatted | 1 (secondary in 4) | PFR-HO-0051 (WARN invented); in the four capsule cases the verdict string copies the status of a call the model had itself fed with a wrong input |
| (c) input extraction error | 5 (primary) | PFR-HO-0047, 0049, 0051, 0054, 0055 |

## Case detail

### PFR-HO-0047 — capsule_fill, AP-M02

Input label (verbatim, body before the verdict vocabulary):

    Serving size: 4 capsule(s) (two-piece hard capsule, size 00).
    Ingredient 1: Magnesium bisglycinate 1010 mg (providing 142.4 mg elemental magnesium).
    Ingredient 2: Botanical extract standardised to 5% marker, 990 mg.
    Ingredient 3: Botanical extract 10:1 (equiv. to 450 mg dry root) 250 mg.
    Ingredient 4: Vitamin D3 25 ug (1,000 IU).

Tool calls made by the model, in order:

1. `parse_and_audit_label_text(label_text=…, capsule_size="00", density_profile="standard")` →
   `status: PASS`, `counted_powder_mg: 2000.025`, `capsules_per_serving: 4`,
   `capsule.mg_per_capsule: 500.0`, findings `stoichiometry PASS`, `capsule_fill PASS`.
2. `check_capsule_capacity(total_active_mg=2250, capsule_count=4, capsule_size="00")` →
   `status: INFO`, `mg_per_capsule: 562.5`, window 522.5–760.0 mg.
3. `check_stoichiometry("magnesium bisglycinate", 1010, 142.4)` → `status: PASS`.

Model verdict: `{"mg_per_capsule": 562.5, "verdict": "INFO"}`. Ground truth: `500.0`, `PASS`.
The 2250 mg sent to the capacity tool is the counted mass (1010 + 990 = 2000) plus the printed mass of
the equivalence line (250 mg). The parser had already returned the counted mass and a PASS.

### PFR-HO-0049 — capsule_fill, AP-M02

    Serving size: 1 capsule(s) (two-piece hard capsule, size 00).
    Ingredient 1: Magnesium bisglycinate 220 mg (providing 31.0 mg elemental magnesium).
    Ingredient 2: Botanical extract standardised to 5% marker, 230 mg.
    Ingredient 3: Botanical extract 20:1 (equiv. to 850 mg dry root) 250 mg.
    Ingredient 4: Vitamin D3 50 ug (2,000 IU).

1. `parse_and_audit_label_text` → `PASS`, counted 450.05 mg, 450.1 mg/capsule (the parser rounds to one decimal), findings PASS/PASS.
2. `check_capsule_capacity(total_active_mg=700, capsule_count=1)` → `INFO`, 700.0 mg/capsule
   (inside the 522.5–760.0 mg window).
3. `check_stoichiometry("magnesium bisglycinate", 220, 31.0)` → `PASS`.

Model verdict: `450.05, INFO`. Ground truth: `450.0, PASS`. 700 = 450 + 250 (equivalence line). The number
is right (tolerance 0.5 mg / 0.6 %); only the verdict string is wrong, taken from the capacity call that
the model had fed with the extra 250 mg.

### PFR-HO-0051 — capsule_fill, AP-M02

    Serving size: 1 capsule(s) (two-piece hard capsule, size 00).
    Ingredient 1: Magnesium bisglycinate 195 mg (providing 27.5 mg elemental magnesium).
    Ingredient 2: Botanical extract standardised to 5% marker, 225 mg.
    Ingredient 3: Botanical extract 10:1 (equiv. to 800 mg dry root) 250 mg.
    Ingredient 4: Vitamin D3 50 ug (2,000 IU).

1. `parse_and_audit_label_text` → `status: INFO` with findings `stoichiometry INFO`, `capsule_fill PASS`;
   counted 420.05 mg, 420.1 mg/capsule.
2. `check_capsule_capacity(total_active_mg=720, capsule_count=1)` → `INFO`, 720.0 mg/capsule.
3. `check_stoichiometry("magnesium bisglycinate", 195, 27.5)` → `INFO` (observed share equal to the
   theoretical 14.1 %, ratio 1.0).

Model verdict: `420.05, WARN`. Ground truth: `420.0, PASS`. Two errors compound: 720 = 420 + 250 + 50
(the equivalence line and the 50 µg vitamin D3 counted as 50 mg), and the verdict `WARN` does not appear in
any tool finding — the highest severity returned was `INFO`. This is the only case where the model
invented a stricter verdict than the tools proposed.

### PFR-HO-0054 — capsule_fill, AP-M02

    Serving size: 1 capsule(s) (two-piece hard capsule, size 00).
    Ingredient 1: Magnesium bisglycinate 225 mg (providing 31.7 mg elemental magnesium).
    Ingredient 2: Botanical extract standardised to 5% marker, 215 mg.
    Ingredient 3: Botanical extract 20:1 (equiv. to 500 mg dry root) 250 mg.
    Ingredient 4: Vitamin D3 50 ug (2,000 IU).

1. `parse_and_audit_label_text` → `PASS`, counted 440.05 mg, 440.1 mg/capsule, findings PASS/PASS.
2. `check_capsule_capacity(total_active_mg=690, capsule_count=1)` → `INFO`, 690.0 mg/capsule.

Model verdict: `440.05, INFO`. Ground truth: `440.0, PASS`. 690 = 440 + 250 (equivalence line). No
stoichiometry call in this record.

### PFR-HO-0055 — mineral_ratio, AP-M03 / AP-M08

    A label line reads: Monomagnesium malate trihydrate 725 mg, providing 78.1 mg elemental magnesium.
    Theoretical elemental share of the pure compound: 11.55%. Classify the line and give the theoretical
    maximum elemental mass, in mg, that this compound mass can carry.

Tool call: `check_stoichiometry(salt_type="magnesium malate", compound_mg=725, elemental_mg=78.1)` →
`status: PASS`, resolved salt `magnesium_malate_1_1` (anhydrous monomagnesium malate, 15.54 % Mg),
`theoretical_max_mg: 112.67`, ratio 0.693.

Model verdict: `{"verdict": "CONSISTENT", "theoretical_max_mg": 112.67}`. Ground truth:
`83.7` (= 725 mg × 11.55 %, the trihydrate stated on the label), verdict `CONSISTENT`. The model kept the
right verdict but truncated the salt name, lost the trihydrate state, and the tool silently resolved the
generic string to the anhydrous 1:1 form. 112.67 is arithmetically correct for the form the tool chose;
it is the wrong form for the label printed.

## What the five cases have in common

1. **The parser tool was right every time it was called.** `parse_and_audit_label_text` returned the
   counted mass and the `capsule_fill PASS` finding that match the ground truth in the four capsule cases.
   The model nevertheless issued its verdict from a second call it had fed itself with a hand-built total.
2. **The equivalence line is the systematic trap.** The prompt says "no equivalence statement"; the
   model counted its printed mass (250 mg) in four cases out of four capsule failures (and once the 50 µg
   vitamin D3 as 50 mg). The prompt's example of exclusion is textual, not arithmetic: nothing in the
   answer schema forces the counted mass to come from the parser.
3. **The verdict the model reports is the aggregate `status` of a tool, not the per-finding status.**
   `parse_and_audit_label_text` carries both a field-level `findings[]` and an aggregate `status` (which
   lifts the maximum severity of every finding). `check_capsule_capacity` uses the same three strings
   PASS / INFO / WARN with a different reading: PASS means "below the floor of the window", INFO means
   "inside the window". A model that copies `status` without reading the reading text mislabels a
   conforming capsule.
4. **A salt name without its hydration state is accepted silently** by `check_stoichiometry`, which resolves
   "magnesium malate" to a different compound than the printed trihydrate.

## Recommendation for a future v1.2.0 of the MCP server (not implemented in this run)

Keep the present run untouched; propose the following output taxonomy for `acta-probata-mcp` v1.2.0, to be
reviewed before any implementation:

| Level | Meaning | Typical trigger |
| --- | --- | --- |
| `proven_arithmetic_anomaly` | The stated numbers are impossible under the stated compound, form and units, regardless of any plausible reading | elemental mass above the theoretical maximum for the named form, fill mass above the hard physical ceiling |
| `probable_anomaly` | The numbers are compatible with one stated form but not another, or depend on an unstated assumption (density, hydration) | ambiguous salt alias, fill inside a window whose density assumption is not stated |
| `insufficient_data` | A required field is missing (unit, extraction percentage, capsule size) | label without `%` marker, missing hydration state |
| `human_review_required` | The arithmetic is fine but the interpretation depends on a document or a clinical judgement | borderline UL, interactions, claim wording |

Concrete changes that would follow, each testable:

- a `verdict_level` per finding plus the aggregate, and a documented one-line meaning of PASS / INFO / WARN
  in `check_capsule_capacity` aligned with `parse_and_audit_label_text` (both already agree numerically:
  the reading text says "inside the fill window", the label "INFO" is what misleads);
- an `ambiguous_alias` warning on `check_stoichiometry` when the argument matches a generic alias and other
  forms exist (e.g. `magnesium malate` → list `monomagnesium malate (1:1)`, `monomagnesium malate
  trihydrate`, `dimagnesium malate`);
- a `counted_mass_source` field in the parse output telling the caller that the counted mass excludes the
  equivalence line and the IU value, so a model need not recompute the sum.

## Steering consequence for the benchmark harness (for a future revision of the prompts)

The task prompt could require the counted mass to be quoted from the parser output (`counted_powder_mg`)
rather than recomputed by the model. This touches the prompt protocol, not the parser, and would need a
new held-out split; it is deliberately not applied to the frozen n = 60 run.
