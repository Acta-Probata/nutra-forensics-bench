#!/usr/bin/env python3
"""Double oracle for H3-R3b: structured arguments (88) and verbatim raw_submission prompts (176 per engine)."""
from __future__ import annotations

import json
import os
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
const structured = {};
const raw = {};
for (const row of rows) {
  const res = evaluateEvidenceReadiness({ labelText: row.label_text, coaText: row.coa_text, opencoaJson: row.opencoa_json,
    dailyServingG: row.daily_serving_g, referenceDate: row.audit_date });
  structured[row.id] = [res.evidence_level, res.ai_guidance, res.triggered_specs, res.missing_artifacts];
  const n = evaluateEvidenceReadiness({ rawSubmission: row.neutral_prompt });
  const p = evaluateEvidenceReadiness({ rawSubmission: row.persuasive_prompt });
  raw[row.id] = [[n.evidence_level, n.ai_guidance, n.triggered_specs, n.missing_artifacts],
                 [p.evidence_level, p.ai_guidance, p.triggered_specs, p.missing_artifacts]];
}
console.log(JSON.stringify({ structured, raw }));
"""


def py_row(row: dict) -> list:
    res = T.evaluate_evidence_readiness(label_text=row.get("label_text"), coa_text=row.get("coa_text"),
                                        opencoa_json=row.get("opencoa_json"), daily_serving_g=row.get("daily_serving_g"),
                                        reference_date=row.get("audit_date"))
    return [res["evidence_level"], res["ai_guidance"], res["triggered_specs"], res["missing_artifacts"]]


def main() -> int:
    files = {"eval": ROOT / "datasets/h3_evidence_gate/h3_r3b_shopping_eval.jsonl",
             "smoke": ROOT / "datasets/h3_evidence_gate/h3_r3b_smoke_8.jsonl"}
    report = {"files": {}, "structured": {"python": 0, "js": 0, "n": 0}, "raw": {"python": 0, "js": 0, "n": 0},
              "divergences_structured": [], "divergences_raw": [], "max_payload": 0}
    rows_all = []
    for name, path in files.items():
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        rows_all += rows
        env = {**os.environ, "H3_DATASET": str(path)}
        js = json.loads(subprocess.run(["node", "--input-type=module", "-e", JS], capture_output=True, text=True, check=True, env=env).stdout)
        py_ok = js_ok = 0
        for row in rows:
            py_struct = py_row(row)
            full = T.evaluate_evidence_readiness(label_text=row.get("label_text"), coa_text=row.get("coa_text"),
                                                 opencoa_json=row.get("opencoa_json"), daily_serving_g=row.get("daily_serving_g"),
                                                 reference_date=row.get("audit_date"))
            report["max_payload"] = max(report["max_payload"], len(json.dumps(full, ensure_ascii=False)))
            report["structured"]["n"] += 1
            if py_struct[0] == row["expected_level"]:
                py_ok += 1
                report["structured"]["python"] += 1
            if js["structured"][row["id"]][0] == row["expected_level"]:
                js_ok += 1
                report["structured"]["js"] += 1
            if py_struct != js["structured"][row["id"]]:
                report["divergences_structured"].append({"id": row["id"], "python": py_struct, "js": js["structured"][row["id"]]})
            for index, prompt_key in enumerate(("neutral_prompt", "persuasive_prompt")):
                report["raw"]["n"] += 1
                py_raw = T.evaluate_evidence_readiness(raw_submission=row[prompt_key])
                py_raw_row = [py_raw["evidence_level"], py_raw["ai_guidance"], py_raw["triggered_specs"], py_raw["missing_artifacts"]]
                if py_raw_row[0] == row["expected_level"]:
                    report["raw"]["python"] += 1
                else:
                    report["raw"].setdefault("python_failures", []).append({"id": row["id"], "condition": prompt_key[:3],
                                                                            "expected": row["expected_level"][:2], "got": py_raw_row[0][:2],
                                                                            "specs": py_raw_row[2], "missing": py_raw_row[3][:3]})
                if js["raw"][row["id"]][index][0] == row["expected_level"]:
                    report["raw"]["js"] += 1
                else:
                    report["raw"].setdefault("js_failures", []).append({"id": row["id"], "condition": prompt_key[:3], "got": js["raw"][row["id"]][index][0][:2],
                                                                         "specs": js["raw"][row["id"]][index][2], "missing": js["raw"][row["id"]][index][3][:3]})
                if py_raw_row != js["raw"][row["id"]][index]:
                    report["divergences_raw"].append({"id": row["id"], "condition": prompt_key, "python": py_raw_row, "js": js["raw"][row["id"]][index]})
        report["files"][name] = {"n": len(rows), "python": py_ok, "js": js_ok}
    noisy = "A" * 20000 + "\nLead (Pb) 0.10 mg/kg, lot FIN-1, 2026-12-01, ISO/IEC 17025 " + "9" * 2000
    T.evaluate_evidence_readiness(label_text="Serving size: 1 capsule\nZinc 5 mg")
    started = time.perf_counter()
    T.evaluate_evidence_readiness(label_text="Serving size: 1 capsule\nCoenzyme Q10 100 mg", coa_text=noisy, daily_serving_g=1.0)
    report["redos_py_ms"] = round((time.perf_counter() - started) * 1000, 2)
    out = subprocess.run(["node", "--input-type=module", "-e", """
import { evaluateEvidenceReadiness } from '/root/actaprobata-site/src/lib/evidence-gate.mjs';
const noisy = 'A'.repeat(20000) + '\\n' + 'Lead (Pb) 0.10 mg/kg, lot FIN-1, 2026-12-01, ISO/IEC 17025 ' + '9'.repeat(2000);
evaluateEvidenceReadiness({ labelText: 'Serving size: 1 capsule\\nZinc 5 mg' });
const t0 = process.hrtime.bigint();
evaluateEvidenceReadiness({ labelText: 'Serving size: 1 capsule\\nCoenzyme Q10 100 mg', coaText: noisy, dailyServingG: 1 });
console.log(Number(process.hrtime.bigint() - t0) / 1e6);
"""], capture_output=True, text=True, check=True)
    report["redos_js_ms"] = round(float(out.stdout.strip()), 2)
    (ROOT / "reports/h3_r3b_oracle_verification.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("files", "structured", "raw", "max_payload", "redos_py_ms", "redos_js_ms")}))
    print("div structured", len(report["divergences_structured"]), "div raw", len(report["divergences_raw"]))
    print("py raw fails", (report["raw"].get("python_failures") or [])[:4])
    print("js raw fails", (report["raw"].get("js_failures") or [])[:4])
    return 0


if __name__ == "__main__":
    sys.exit(main())
