#!/usr/bin/env python3
"""Cross-check the frozen H3-A1 engines (Python and JavaScript) on the H3 corpus and smoke set."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/root/acta-probata-mcp/src")
from acta_probata_mcp import tools as T  # noqa: E402

JS = r"""
import { readFileSync } from 'node:fs';
import { evaluateEvidenceReadiness } from '/root/actaprobata-site/src/lib/evidence-gate.mjs';
const rows = readFileSync(process.env.H3_DATASET, 'utf8').split('\n').filter(Boolean).map((line) => JSON.parse(line));
const out = {};
for (const row of rows) {
  const res = evaluateEvidenceReadiness({ labelText: row.label_text, coaText: row.coa_text, opencoaJson: row.opencoa_json,
    dailyServingG: row.daily_serving_g, referenceDate: row.audit_date });
  out[row.id] = [res.evidence_level, res.ai_guidance, res.triggered_specs, res.missing_artifacts];
}
console.log(JSON.stringify(out));
"""


def python_row(row: dict) -> tuple[list, int]:
    res = T.evaluate_evidence_readiness(label_text=row.get("label_text"), coa_text=row.get("coa_text"),
                                        opencoa_json=row.get("opencoa_json"), daily_serving_g=row.get("daily_serving_g"),
                                        reference_date=row.get("audit_date"))
    size = len(json.dumps(res, ensure_ascii=False))
    return [res["evidence_level"], res["ai_guidance"], res["triggered_specs"], res["missing_artifacts"]], size


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", default="datasets/h3_evidence_gate/h3_shopping_eval.jsonl")
    parser.add_argument("--smoke", default="datasets/h3_evidence_gate/h3_smoke_8.jsonl")
    parser.add_argument("--out", default="reports/h3_oracle_verification.json")
    args = parser.parse_args()
    files = {"eval": ROOT / args.eval, "smoke": ROOT / args.smoke}
    report = {"files": {}, "python_correct": 0, "js_correct": 0, "divergences": [], "max_payload": 0, "redos_py_ms": 0.0, "redos_js_ms": 0.0}
    for name, path in files.items():
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        import os
        env = {**os.environ, "H3_DATASET": str(path)}
        js = json.loads(subprocess.run(["node", "--input-type=module", "-e", JS], capture_output=True, text=True, check=True, env=env).stdout)
        py_ok = js_ok = 0
        for row in rows:
            py_row, size = python_row(row)
            report["max_payload"] = max(report["max_payload"], size)
            if py_row[0] == row["expected_level"]:
                py_ok += 1
            if js[row["id"]][0] == row["expected_level"]:
                js_ok += 1
            if py_row != js[row["id"]]:
                report["divergences"].append({"id": row["id"], "python": py_row, "js": js[row["id"]]})
        report["files"][name] = {"n": len(rows), "python_correct": py_ok, "js_correct": js_ok}
        report["python_correct"] += py_ok
        report["js_correct"] += js_ok
    sample = [json.loads(line) for line in files["eval"].read_text(encoding="utf-8").splitlines() if line.strip()][:20]
    started = time.perf_counter()
    for row in sample:
        python_row(row)
    report["redos_py_ms"] = round((time.perf_counter() - started) * 1000 / len(sample), 2)
    out = subprocess.run(["node", "--input-type=module", "-e", f"""
import {{ readFileSync }} from 'node:fs';
import {{ evaluateEvidenceReadiness }} from '/root/actaprobata-site/src/lib/evidence-gate.mjs';
const rows = readFileSync('{files['eval']}', 'utf8').split('\\n').filter(Boolean).map((l) => JSON.parse(l)).slice(0, 20);
const t0 = process.hrtime.bigint();
for (const row of rows) evaluateEvidenceReadiness({{ labelText: row.label_text, coaText: row.coa_text, opencoaJson: row.opencoa_json, dailyServingG: row.daily_serving_g, referenceDate: row.audit_date }});
console.log(Number(process.hrtime.bigint() - t0) / 1e6 / rows.length);
"""], capture_output=True, text=True, check=True)
    report["redos_js_ms"] = round(float(out.stdout.strip()), 2)
    report["total_items"] = report["files"]["eval"]["n"] + report["files"]["smoke"]["n"]
    (ROOT / args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("files", "python_correct", "js_correct", "max_payload", "redos_py_ms", "redos_js_ms")}))
    print("divergences", len(report["divergences"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
