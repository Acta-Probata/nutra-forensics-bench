#!/usr/bin/env python3
"""H2-A2 · Cold autopsy of MCP v2.0.0 (Python) and site v2.0.0 (JS) on H2-DEV only (n = 102).

The sealed split is never parsed: its SHA-256 is checked at the start and at the end of the run
against reports/h2_split_manifest.json. No engine file is modified. Zero LLM call.

  python3 scripts/run_h2_autopsy.py --split dev
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP_SRC = ROOT.parent / "acta-probata-mcp" / "src"
SITE = ROOT.parent / "actaprobata-site"
DEV = ROOT / "datasets" / "h2_realworld" / "h2_dev.jsonl"
SEALED = ROOT / "datasets" / "h2_realworld" / "h2_test_sealed.jsonl"
MANIFEST = ROOT / "reports" / "h2_split_manifest.json"
REPORT = ROOT / "reports" / "h2_baseline_dev_autopsy.json"

ADVERSARIAL = [
    "Magnesium bisglycinate " + "1" * 20000,
    "(" * 10000 + "mg" + ")" * 10000,
    ("Vitamin " * 2500).strip(),
    "500 mg " + "-" * 20000,
    "9" * 20000 + " mg",
]

NODE_JS = r"""
import { readFileSync } from 'node:fs';
const { analyzeLabel } = await import(process.env.SCAN_ENGINE);
const { analyzeCoa } = await import(process.env.COA_ENGINE);
const payload = JSON.parse(readFileSync(0, 'utf8'));
const labels = payload.labels.map((row) => {
  const started = process.hrtime.bigint();
  let result = null, error = null;
  try { result = analyzeLabel(row.label_text); } catch (e) { error = String(e).slice(0, 200); }
  const ms = Number(process.hrtime.bigint() - started) / 1e6;
  const engines = {};
  for (const e of result?.engines ?? []) engines[e.id] = { status: e.status, findings: (e.findings ?? []).length };
  return {
    id: row.id, error, ms,
    overall: result?.overall ?? null,
    engines,
    meta: {
      total_active_mg: result?.meta?.totalActiveMassMg ?? null,
      mg_per_capsule: result?.meta?.mgPerCapsule ?? null,
      serving_count: result?.meta?.servingCount ?? null,
      serving_unit: result?.meta?.servingUnit ?? null,
      eu_elevated: (result?.meta?.euRegulatoryFlags ?? []).some((flag) => flag.status === 'PROBABLE'),
    },
    payload_bytes: Buffer.byteLength(JSON.stringify(result ?? {})),
  };
});
const coa = payload.coa.map((row) => {
  let result = null, error = null;
  try { result = analyzeCoa({ text: row.label_text, pageCount: 1, sizeBytes: row.label_text.length, sha256: row.sha256, now: '2026-12-28' }); } catch (e) { error = String(e).slice(0, 200); }
  const statuses = {};
  for (const c of result?.checks ?? []) statuses[c.status] = (statuses[c.status] ?? 0) + 1;
  return { id: row.id, error, statuses, checks: (result?.checks ?? []).length, overall: result?.overall ?? result?.summary ?? null };
});
const redos = payload.redos.map((text) => {
  const started = process.hrtime.bigint();
  try { analyzeLabel(text); } catch (e) { /* recorded as fast failure */ }
  return Number(process.hrtime.bigint() - started) / 1e6;
});
process.stdout.write(JSON.stringify({ labels, coa, redos }));
"""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sealed_state() -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected = manifest["files"]["h2_test_sealed.jsonl"]["sha256"]
    actual = sha256(SEALED)
    return {"expected": expected, "actual": actual, "intact": expected == actual}


def load_dev() -> list[dict]:
    return [json.loads(line) for line in DEV.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_python(cases: list[dict]) -> dict:
    sys.path.insert(0, str(MCP_SRC))
    from acta_probata_mcp import tools as T  # noqa: PLC0415

    out = {}
    for case in cases:
        started = time.perf_counter()
        try:
            result = T.parse_and_audit_label_text(case["label_text"])
            ms = (time.perf_counter() - started) * 1000
            calc = result.get("calculations", {})
            fill = (calc.get("capsule_fill") or {}).get("status")
            stoich = [s.get("status") for s in (calc.get("stoichiometry") or [])]
            out[case["id"]] = {
                "status": result.get("status"), "verdict_class": result.get("verdict_class"),
                "fill": fill, "blend": bool(calc.get("proprietary_blend")),
                "stoich": stoich, "counted_total_mg": result.get("authoritative_total_mg_per_capsule"),
                "payload": len(json.dumps(result, ensure_ascii=False)), "ms": round(ms, 2), "error": None,
                "capsules_per_serving": calc.get("capsules_per_serving"),
            }
        except Exception as error:  # noqa: BLE001
            out[case["id"]] = {"error": f"{type(error).__name__}: {str(error)[:160]}", "ms": round((time.perf_counter() - started) * 1000, 2)}
    return out


def run_python_regulatory(cases: list[dict]) -> dict:
    sys.path.insert(0, str(MCP_SRC))
    from acta_probata_mcp import tools as T  # noqa: PLC0415

    markers = ("monacolin", "nmn", "nicotinamide", "urolithin", "coenzym", "egcg", "green tea", "spermidine", "citicoline")
    out = {}
    for case in cases:
        text = case["label_text"].lower()
        if any(marker in text for marker in markers):
            try:
                out[case["id"]] = T.check_eu_regulatory_status(case["label_text"], None).get("status")
            except Exception as error:  # noqa: BLE001
                out[case["id"]] = f"ERROR: {type(error).__name__}"
    return out


def run_node(cases: list[dict], coa_cases: list[dict]) -> dict:
    payload = {
        "labels": [{"id": c["id"], "label_text": c["label_text"]} for c in cases],
        "coa": [{"id": c["id"], "label_text": c["label_text"], "sha256": hashlib.sha256(c["id"].encode()).hexdigest()} for c in coa_cases],
        "redos": ADVERSARIAL,
    }
    env = {"SCAN_ENGINE": str(SITE / "src" / "lib" / "scan-engine.mjs"), "COA_ENGINE": str(SITE / "src" / "lib" / "coa-check.mjs"),
           "PATH": "/usr/local/bin:/usr/bin:/bin"}
    proc = subprocess.run(["node", "--input-type=module", "-e", NODE_JS], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, timeout=600)
    if proc.returncode != 0:
        return {"error": proc.stderr[-800:], "labels": [], "coa": [], "redos": []}
    return json.loads(proc.stdout)


def js_verdict_class(row: dict) -> str | None:
    """Map the JS engine statuses onto the Python verdict classes (documented, no guessing).

    Python raises PROVEN_ARITHMETIC_ANOMALY on a stoichiometry breach and PROBABLE_ANOMALY on a
    fill-window breach (assumed density) or an elevating EU regulatory flag; blend and fill INFO
    are advisory and never raise the class.
    """
    engines = (row or {}).get("engines") or {}
    if not engines:
        return None
    fill = (engines.get("fill") or {}).get("status")
    stoich = (engines.get("stoichiometry") or {}).get("status")
    if "syntax" in engines or fill == "MISSING":
        return "INSUFFICIENT_DATA"
    if stoich == "WARN":
        return "PROVEN_ARITHMETIC_ANOMALY"
    if fill == "WARN" or (row.get("meta") or {}).get("eu_elevated"):
        return "PROBABLE_ANOMALY"
    return "COMPLIANT_NO_ANOMALY_DETECTED"


def abstention_is_justified(case: dict) -> bool:
    """INSUFFICIENT_DATA only counts as right when the ground truth itself is ambiguous/incomplete."""
    return (
        case.get("serving_size_ambiguous") is True
        or case.get("declared_total_mg_ambiguous") is True
        or case.get("ground_truth_confidence") == "ambiguous_abstention_expected"
        or (case.get("expected_counted_mg_per_unit") is None and case.get("declared_total_mg_per_serving") is None)
    )


def stratified_exactitude(cases: list[dict], py: dict, js: dict) -> dict:
    out = {}
    for stratum in ("S1", "S2", "S3"):
        subset = [c for c in cases if c["stratum"].startswith(stratum)]
        block = {"n": len(subset)}
        for engine in ("python", "js"):
            correct = justified = insufficient = 0
            for case in subset:
                expected = case.get("expected_verdict_class")
                if engine == "python":
                    observed = py.get(case["id"], {}).get("verdict_class")
                else:
                    observed = js_verdict_class(js.get(case["id"]) or {})
                if observed == expected:
                    correct += 1
                elif observed == "INSUFFICIENT_DATA" and abstention_is_justified(case):
                    correct += 1
                    justified += 1
                if observed == "INSUFFICIENT_DATA":
                    insufficient += 1
            block[engine] = {
                "accuracy": round(correct / len(subset), 4) if subset else None,
                "correct": correct,
                "insufficient_data": insufficient,
                "insufficient_data_justified": justified,
            }
        block["false_ap_m02_non_capsule"] = {
            "python": sum(
                1 for c in subset
                if c.get("dosage_form_canonical") != "hard_capsule"
                and (py.get(c["id"], {}).get("fill") == "WARN")
            ),
            "js": sum(
                1 for c in subset
                if c.get("dosage_form_canonical") != "hard_capsule"
                and ((js.get(c["id"]) or {}).get("engines") or {}).get("fill", {}).get("status") == "WARN"
            ),
        }
        out[stratum] = block
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="dev")
    args = parser.parse_args()
    assert args.split == "dev", "the sealed split is never opened by this script"

    start_state = sealed_state()
    cases = load_dev()
    labels = [c for c in cases if c["stratum"].split("_")[0] in ("S1", "S2", "S3")]
    coa_cases = [c for c in cases if c["stratum"].startswith("S4")]

    py = run_python(labels)
    py_reg = run_python_regulatory([c for c in labels if c["stratum"].split("_")[0] in ("S2", "S3")])
    node = run_node(labels, coa_cases)
    js = {row["id"]: row for row in node.get("labels", [])}
    js_coa = {row["id"]: row for row in node.get("coa", [])}

    redos_py = []
    sys.path.insert(0, str(MCP_SRC))
    from acta_probata_mcp import tools as T  # noqa: PLC0415
    for text in ADVERSARIAL:
        started = time.perf_counter()
        try:
            T.parse_and_audit_label_text(text)
        except Exception:  # noqa: BLE001
            pass
        redos_py.append(round((time.perf_counter() - started) * 1000, 1))
    redos_js = [round(v, 1) for v in node.get("redos", [])]

    axes = {}
    divergence = []
    for case in labels:
        cid = case["id"]
        p = py.get(cid, {})
        j = js.get(cid, {})
        p_fill = p.get("fill")
        j_fill = (j.get("engines") or {}).get("fill", {}).get("status")
        if j_fill in ("MISSING", "", None):
            j_fill = None
        p_stoich = (p.get("stoich") or [None])[0]
        j_stoich = (j.get("engines") or {}).get("stoichiometry", {}).get("status")
        if j_stoich in ("MISSING", "", None):
            j_stoich = None
        p_blend = p.get("blend")
        j_blend = "blend" in (j.get("engines") or {}) and (j.get("engines") or {})["blend"]["status"] in ("INFO", "WARN")
        p_counted = p.get("counted_total_mg")
        j_total = (j.get("meta") or {}).get("mg_per_capsule")
        within = None
        if p_counted is not None and j_total is not None and p_counted > 0:
            within = abs(p_counted - j_total) / p_counted <= 0.01
        axes[cid] = {
            "fill_py": p_fill, "fill_js": j_fill, "blend_py": p_blend, "blend_js": j_blend,
            "stoich_py": p_stoich, "stoich_js": j_stoich, "counted_py": p_counted, "counted_js": j_total,
            "counted_within_1pct": within, "verdict_py": p.get("verdict_class"), "verdict_js": j.get("overall"),
            "payload_py": p.get("payload"), "ms_py": p.get("ms"), "ms_js": round(j.get("ms", 0), 2),
            "regulatory_py": py_reg.get(cid),
        }
        if (p_fill or None) != (j_fill or None) or (p_stoich or None) != (j_stoich or None) or bool(p_blend) != bool(j_blend) or within is False:
            divergence.append(cid)

    by_stratum = {}
    for stratum in ("S1", "S2", "S3", "S4"):
        rows = [c for c in cases if c["stratum"].startswith(stratum)]
        crashed = sum(1 for c in rows if py.get(c["id"], {}).get("error") or js.get(c["id"], {}).get("error"))
        by_stratum[stratum] = {
            "n": len(rows),
            "python_crashes": crashed,
            "python_verdict_counts": dict(Counter(py.get(c["id"], {}).get("verdict_class") for c in rows)) if stratum != "S4" else {"NO_RAW_COA_TEXT_PARSER": len(rows)},
        }

    payloads = [p.get("payload") for p in py.values() if p.get("payload")]
    ocr_pairs = []
    for case in [c for c in cases if c["stratum"].startswith("S3")]:
        parent = py.get(case.get("parent_id"), {})
        ocr_pairs.append({"id": case["id"], "parent": case.get("parent_id"), "parent_verdict": parent.get("verdict_class"),
                          "noisy_verdict": py.get(case["id"], {}).get("verdict_class"),
                          "expected": case["expected_verdict_class"], "artifact": case.get("artifact_type")})

    report = {
        "schema_version": "1.0.0",
        "generated_utc": "2026-12-28T00:00:00Z",
        "split": "dev",
        "n_cases": len(cases),
        "sealed_split_check": {"before": start_state, "after": sealed_state()},
        "engines": {"python": "acta-probata-mcp v2.0.0", "javascript": "actaprobata-site v2.0.0 scan-engine"},
        "axes_summary": {
            "fill_status_counts_py": dict(Counter(a["fill_py"] for a in axes.values())),
            "fill_status_counts_js": dict(Counter(a["fill_js"] for a in axes.values())),
            "stoich_status_counts_py": dict(Counter(a["stoich_py"] for a in axes.values())),
            "stoich_status_counts_js": dict(Counter(a["stoich_js"] for a in axes.values())),
            "counted_within_1pct": dict(Counter(a["counted_within_1pct"] for a in axes.values())),
            "divergences": len(divergence),
            "divergence_ids": divergence[:40],
        },
        "by_stratum": by_stratum,
        "exactitude": stratified_exactitude(cases, py, js),
        "payload": {"max_chars": max(payloads) if payloads else None, "over_2000": sum(1 for p in payloads if p > 2000),
                    "max_case": max(axes.items(), key=lambda kv: kv[1]["payload_py"] or 0)[0] if payloads else None},
        "latency_ms": {"python_max": max((p.get("ms") or 0) for p in py.values()),
                       "js_max": max((j.get("ms") or 0) for j in js.values()) if js else None,
                       "redos_python_ms": redos_py, "redos_js_ms": redos_js},
        "ocr_degradation": ocr_pairs,
        "s4_coa": {"python": "0/12 NO_RAW_COA_TEXT_PARSER", "js_checks": {k: v.get("checks") for k, v in js_coa.items()},
                   "js_errors": sum(1 for v in js_coa.values() if v.get("error"))},
        "per_case_axes": axes,
        "adversarial_strings": ADVERSARIAL,
    }
    REPORT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"n": len(cases), "sealed_intact": start_state["intact"], "divergences": len(divergence),
                      "divergence_ids": divergence, "max_payload": report["payload"]["max_chars"],
                      "redos_py": redos_py, "redos_js": redos_js, "exactitude": report["exactitude"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
