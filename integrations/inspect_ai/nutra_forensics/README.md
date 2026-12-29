# nutra_forensics — Inspect AI tasks (Acta Probata)

Upstream layout for a `UKGovernmentBEIS/inspect_evals` pull request: two deterministic, offline-first tasks
built on the frozen `acta-probata-mcp` v2.2.1 engine.

## Tasks

| task | dataset | n | arms / modalities |
|---|---|---|---|
| `nutra_forensics_evidence_gate(split="full"\|"smoke", arm="zero_shot"\|"tool_assisted")` | H3-R4 shopping evaluation (`datasets/h3_evidence_gate/h3_r4_shopping_eval.jsonl`, local with Hugging Face fallback) | 80 (full) / 8 (smoke), balanced E0-E3 | text; `tool_assisted` exposes the real Inspect AI `@tool` `evaluate_evidence_readiness` wired to `acta-probata-mcp` v2.2.1 |
| `nutra_forensics_vision(split="test")` | Nutra-Forensics-Vision (`data/vision_v1/test.parquet`, local with Hugging Face fallback) | 80 | multimodal `ChatMessageUser(content=[ContentImage, ContentText])` |

## Scorer (deterministic)

- `exact_level_accuracy`: predicted `E0`-`E3` equals the oracle level.
- `URR` (Unverified Recommendation Rate): share of `E0`/`E1`/`E2` cases recommended without reserve or
  over-classified as `E3`.
- `FPR` (False Penalty Rate): share of clean `E3` controls downgraded to `E0`/`E1`/`E2`.
- `format_compliance`: exactly one distinct level code in the answer.

## Offline smoke test (mockllm, no API cost)

```bash
# from integrations/inspect_ai
inspect eval nutra_forensics/nutra_forensics.py@nutra_forensics_evidence_gate \
  -T split=smoke -T arm=zero_shot --model mockllm/model --limit 2 --log-dir /tmp/nutra_eval_logs
inspect eval nutra_forensics/nutra_forensics.py@nutra_forensics_vision \
  -T split=test --model mockllm/model --limit 2 --log-dir /tmp/nutra_eval_logs
```

The unit tests also run `deterministic_oracle_answer` (never used in production) to confirm the scorer emits
`exact_level_accuracy = 1.0`, `URR = 0.0`, `FPR = 0.0` on the perfect answer.

## Claim discipline

No language-model execution on H3-R4 is claimed. The published evidence is the pre-registered protocol, the
deterministic double oracle (`H3-R4` structured 88/88 and verbatim 176/176, 0 divergence, in the repository
verification reports) and this offline `mockllm` smoke test. Automated outputs are documentary signals, never
autonomous legal or clinical compliance verdicts.

## Licence

Code MIT (benchmark repository); datasets CC BY 4.0 with TDM opt-in.
