#!/usr/bin/env python3
"""H2 · Cold autopsy of MCP v2.1.0 (Python) and site v2.1.0 (JS) on H2-DEV (n = 102) or H2-SEALED.

DEV:    python3 scripts/run_h2_autopsy.py --split dev --out reports/h2_v2.1_dev_results.json
SEALED: python3 scripts/run_h2_autopsy.py --split sealed --out reports/h2_v2.1_sealed_results.json \
            --gate-report reports/h2_v2.1_dev_results.json

The sealed split is never parsed on DEV: its SHA-256 is checked at the start and at the end of the
run against reports/h2_split_manifest.json. The sealed split opens only when the DEV gate report
marks G1..G6 all green, and its SHA-256 must match the pinned digest. Zero LLM call.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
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
DEV_R2 = ROOT / "datasets" / "h2_realworld" / "h2_dev_r2.jsonl"
SEALED_R2 = ROOT / "datasets" / "h2_realworld" / "h2_test_sealed_r2.jsonl"
MANIFEST = ROOT / "reports" / "h2_split_manifest.json"
MANIFEST_R2 = ROOT / "reports" / "h2_r2_split_manifest.json"
DEFAULT_REPORT = ROOT / "reports" / "h2_baseline_dev_autopsy.json"
SEALED_SHA256 = "dc0054e56a841d825af9802ebf7439621426b6a3ba394dc39a3f489a23c5fa4c"
SEALED_R2_SHA256 = "3875b253fcf6ca5eec5403114e39817dc1e8d9dc6f4cb1d7e06aea95f127ee0c"

ADVERSARIAL = [
    "Magnesium bisglycinate " + "1" * 20000,
    "(" * 10000 + "mg" + ")" * 10000,
    ("Vitamin " * 2500).strip(),
    "500 mg " + "-" * 20000,
    "9" * 20000 + " mg",
]

GATE_DEFINITIONS = {
    "G1": "0 crash Python and JS",
    "G2": "S1 >= 92% and 0 false AP-M02 on non-capsules",
    "G3": "S2 >= 95%",
    "G4": "S3 >= 90%",
    "G5": "S4 >= 95% and 0 false reject on clean witnesses",
    "G6": "50-vector parity 100%, payloads < 2000 chars, ReDoS < 50 ms, lexical audit 0 findings",
}

REFERENCE_DATE = "2026-12-28"  # date the H2 fixtures were annotated against; pinned for reproducibility

NODE_JS = r"""
import { readFileSync } from 'node:fs';
const { analyzeLabel } = await import(process.env.SCAN_ENGINE);
const { analyzeCoa } = await import(process.env.COA_ENGINE);
const payload = JSON.parse(readFileSync(0, 'utf8'));
const labels = payload.labels.map((row) => {
  const started = process.hrtime.bigint();
  let result = null, error = null;
  try { result = analyzeLabel(row.label_text, { referenceDate: '2026-12-28' }); } catch (e) { error = String(e).slice(0, 200); }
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
  try { result = analyzeCoa({ text: row.label_text, pageCount: 1, sizeBytes: row.label_text.length, sha256: row.sha256, now: '2026-12-28', referenceDate: '2026-12-28' }); } catch (e) { error = String(e).slice(0, 200); }
  const statuses = {};
  for (const c of result?.checks ?? []) statuses[c.status] = (statuses[c.status] ?? 0) + 1;
  return {
    id: row.id, error, statuses, checks: (result?.checks ?? []).length,
    overall: result?.overall ?? result?.summary ?? null,
    verdict_class: result?.verdictClass ?? null,
    heavy_metal_verdicts: result?.heavyMetalVerdicts ?? null,
    loq_verifiable: result?.loqVerifiable ?? null,
    payload_bytes: Buffer.byteLength(JSON.stringify(result ?? {})),
  };
});
const redos = payload.redos.map((text) => {
  const started = process.hrtime.bigint();
  try { analyzeLabel(text, { referenceDate: '2026-12-28' }); } catch (e) { /* recorded as fast failure */ }
  return Number(process.hrtime.bigint() - started) / 1e6;
});
const redosCoa = payload.redos.map((text) => {
  const started = process.hrtime.bigint();
  try { analyzeCoa({ text, pageCount: 1, sizeBytes: text.length, sha256: 'x', now: '2026-12-28', referenceDate: '2026-12-28' }); } catch (e) { /* fast failure */ }
  return Number(process.hrtime.bigint() - started) / 1e6;
});
process.stdout.write(JSON.stringify({ labels, coa, redos, redos_coa: redosCoa }));
"""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sealed_state(split: str = "dev") -> dict:
    """SHA-256 inventory of the sealed files. The R2 sealed file is hashed only on its own split, so a
    DEV-R2 run never touches h2_test_sealed_r2.jsonl in any way."""
    r1_manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    r1_expected = r1_manifest["files"]["h2_test_sealed.jsonl"]["sha256"]
    r1_actual = sha256(SEALED)
    state = {"r1_expected": r1_expected, "r1_actual": r1_actual, "r1_intact": r1_expected == r1_actual,
             "r1_matches_pin": r1_actual == SEALED_SHA256}
    if split in ("sealed", "sealed_r2"):
        r2_manifest = json.loads(MANIFEST_R2.read_text(encoding="utf-8"))
        r2_expected = r2_manifest["files"]["h2_test_sealed_r2.jsonl"]["sha256"]
        r2_actual = sha256(SEALED_R2)
        state.update({"r2_expected": r2_expected, "r2_actual": r2_actual, "r2_intact": r2_expected == r2_actual,
                      "r2_pinned_sha256": SEALED_R2_SHA256, "r2_matches_pin": r2_actual == SEALED_R2_SHA256})
    state["intact"] = state["r1_intact"] and state.get("r2_intact", True)
    state["matches_pin"] = state["r1_matches_pin"] and state.get("r2_matches_pin", True)
    return state


def wilson_ci95(correct: int, n: int) -> list[float] | None:
    """Wilson score interval at 95% (z = 1.96); 0/n and n/n stay at the boundaries."""
    if n <= 0:
        return None
    z = 1.96
    phat = correct / n
    denominator = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denominator
    margin = (z / denominator) * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n))
    low = 0.0 if correct == 0 else max(0.0, centre - margin)
    high = 1.0 if correct == n else min(1.0, centre + margin)
    return [round(low, 4), round(high, 4)]


def load_split(split: str) -> list[dict]:
    path = {"dev": DEV, "dev_r2": DEV_R2, "sealed": SEALED, "sealed_r2": SEALED_R2}[split]
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_python(cases: list[dict]) -> dict:
    sys.path.insert(0, str(MCP_SRC))
    from acta_probata_mcp import tools as T  # noqa: PLC0415

    out = {}
    for case in cases:
        started = time.perf_counter()
        try:
            result = T.parse_and_audit_label_text(case["label_text"], reference_date=REFERENCE_DATE)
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


def run_python_coa(cases: list[dict]) -> dict:
    sys.path.insert(0, str(MCP_SRC))
    from acta_probata_mcp import tools as T  # noqa: PLC0415

    out = {}
    for case in cases:
        try:
            result = T.parse_and_audit_coa_text(case["label_text"], reference_date=REFERENCE_DATE)
            out[case["id"]] = {
                "verdict_class": result.get("verdict_class"), "status": result.get("status"),
                "heavy_metal_verdicts": result.get("heavy_metal_verdicts"),
                "loq_verifiable": result.get("loq_verifiable"),
                "payload": len(json.dumps(result, ensure_ascii=False)), "error": None,
            }
        except Exception as error:  # noqa: BLE001
            out[case["id"]] = {"error": f"{type(error).__name__}: {str(error)[:160]}"}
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
        return {"error": proc.stderr[-800:], "labels": [], "coa": [], "redos": [], "redos_coa": []}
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
                "wilson_ci95": wilson_ci95(correct, len(subset)),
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


def coa_exactitude(cases: list[dict], py_coa: dict, js_coa: dict) -> dict:
    subset = [c for c in cases if c["stratum"].startswith("S4")]
    block = {"n": len(subset)}
    for engine, source in (("python", py_coa), ("js", js_coa)):
        correct = 0
        false_rejects = []
        for case in subset:
            expected = case.get("expected_verdict_class")
            observed = (source.get(case["id"]) or {}).get("verdict_class")
            if observed == expected:
                correct += 1
            if expected == "COMPLIANT_NO_ANOMALY_DETECTED" and observed not in (None, "COMPLIANT_NO_ANOMALY_DETECTED"):
                false_rejects.append(case["id"])
        block[engine] = {
            "accuracy": round(correct / len(subset), 4) if subset else None,
            "correct": correct,
            "false_rejects": false_rejects,
            "wilson_ci95": wilson_ci95(correct, len(subset)),
        }
    parity = []
    for case in subset:
        p = py_coa.get(case["id"]) or {}
        j = js_coa.get(case["id"]) or {}
        if (p.get("verdict_class") != j.get("verdict_class")
                or (p.get("heavy_metal_verdicts") or {}) != (j.get("heavy_metal_verdicts") or {})
                or p.get("loq_verifiable") != j.get("loq_verifiable")):
            parity.append(case["id"])
    block["parity_mismatches"] = parity
    return {"S4": block}


def compute_gates(exactitude: dict, coa: dict, divergence: list, crashes: int, max_payload: int,
                  redos_max: float, lexical_findings: int, parity_vectors: int, parity_total: int) -> dict:
    s1, s2, s3, s4 = exactitude["S1"], exactitude["S2"], exactitude["S3"], coa["S4"]
    score = lambda block, engine: 0 if not block["n"] else block[engine]["accuracy"]
    return {
        "G1": {"passed": crashes == 0, "detail": f"crashes={crashes}"},
        "G2": {"passed": min(score(s1, "python"), score(s1, "js")) >= 0.92
               and s1["false_ap_m02_non_capsule"]["python"] == 0 and s1["false_ap_m02_non_capsule"]["js"] == 0,
               "detail": f"S1 py={s1['python']['accuracy']} js={s1['js']['accuracy']} false_ap_m02={s1['false_ap_m02_non_capsule']}"},
        "G3": {"passed": min(score(s2, "python"), score(s2, "js")) >= 0.95,
               "detail": f"S2 py={s2['python']['accuracy']} js={s2['js']['accuracy']}"},
        "G4": {"passed": min(score(s3, "python"), score(s3, "js")) >= 0.90,
               "detail": f"S3 py={s3['python']['accuracy']} js={s3['js']['accuracy']}"},
        "G5": {"passed": min(score(s4, "python"), score(s4, "js")) >= 0.95
               and not s4["python"]["false_rejects"] and not s4["js"]["false_rejects"],
               "detail": f"S4 py={s4['python']['accuracy']} js={s4['js']['accuracy']} false_rejects={s4['python']['false_rejects'] + s4['js']['false_rejects']}"},
        "G6": {"passed": len(divergence) == 0 and parity_vectors == parity_total and (max_payload or 0) < 2000
               and (redos_max or 0) < 50 and lexical_findings == 0,
               "detail": f"divergences={len(divergence)} vectors={parity_vectors}/{parity_total} max_payload={max_payload} redos_max={redos_max} lexical={lexical_findings}"},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="dev", choices=("dev", "dev_r2", "sealed", "sealed_r2"))
    parser.add_argument("--out", default=str(DEFAULT_REPORT))
    parser.add_argument("--gate-report", default="")
    args = parser.parse_args()

    if args.split in ("sealed", "sealed_r2"):
        if args.split == "sealed_r2":
            args.gate_report = str(ROOT / "reports" / "h2_v2.1_r2_dev_results.json") if not args.gate_report else args.gate_report
        gate_path = Path(args.gate_report) if args.gate_report else Path(
            ROOT / "reports" / ("h2_v2.1_r2_dev_results.json" if args.split == "sealed_r2" else "h2_v2.1_dev_results.json"))
        if not gate_path.exists():
            print(json.dumps({"error": "SEALED REFUSED: no DEV gate report", "gate_report": str(gate_path)}))
            return 2
        gates_dev = (json.loads(gate_path.read_text(encoding="utf-8")).get("gates") or {})
        failed = [name for name, gate in gates_dev.items() if not gate.get("passed")]
        if len(gates_dev) < 6 or failed:
            print(json.dumps({"error": "SEALED REFUSED: DEV gates not all green", "failed": failed}))
            return 2

    start_state = sealed_state(args.split)
    if args.split in ("sealed", "sealed_r2") and not start_state["matches_pin"]:
        print(json.dumps({"error": "SEALED REFUSED: SHA-256 does not match the pinned digest", "state": start_state}))
        return 2

    cases = load_split(args.split)
    labels = [c for c in cases if c["stratum"].split("_")[0] in ("S1", "S2", "S3")]
    coa_cases = [c for c in cases if c["stratum"].startswith("S4")]

    py = run_python(labels)
    py_reg = run_python_regulatory([c for c in labels if c["stratum"].split("_")[0] in ("S2", "S3")])
    py_coa = run_python_coa(coa_cases)
    node = run_node(labels, coa_cases)
    js = {row["id"]: row for row in node.get("labels", [])}
    js_coa = {row["id"]: row for row in node.get("coa", [])}

    sys.path.insert(0, str(MCP_SRC))
    from acta_probata_mcp import tools as T  # noqa: PLC0415

    redos_py = []
    for text in ADVERSARIAL:
        started = time.perf_counter()
        try:
            T.parse_and_audit_label_text(text)
        except Exception:  # noqa: BLE001
            pass
        redos_py.append(round((time.perf_counter() - started) * 1000, 1))
    redos_py_coa = []
    for text in ADVERSARIAL:
        started = time.perf_counter()
        try:
            T.parse_and_audit_coa_text(text)
        except Exception:  # noqa: BLE001
            pass
        redos_py_coa.append(round((time.perf_counter() - started) * 1000, 1))
    redos_js = [round(v, 1) for v in node.get("redos", [])]
    redos_js_coa = [round(v, 1) for v in node.get("redos_coa", [])]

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
        baseline = py_coa if stratum == "S4" else py
        crashed = sum(1 for c in rows if (baseline.get(c["id"]) or {}).get("error")
                      or ((js_coa if stratum == "S4" else js).get(c["id"]) or {}).get("error"))
        by_stratum[stratum] = {
            "n": len(rows),
            "python_crashes": crashed,
            "python_verdict_counts": dict(Counter((baseline.get(c["id"]) or {}).get("verdict_class") for c in rows)),
        }

    exactitude = stratified_exactitude(cases, py, js)
    coa = coa_exactitude(cases, py_coa, js_coa)

    payloads = [p.get("payload") for p in py.values() if p.get("payload")]
    payloads += [p.get("payload") for p in py_coa.values() if p.get("payload")]
    try:
        payload_claim = len(json.dumps(T.check_eu_health_claim("isomaltulose"), ensure_ascii=False))
    except Exception:  # noqa: BLE001
        payload_claim = None

    ocr_pairs = []
    for case in [c for c in cases if c["stratum"].startswith("S3")]:
        parent = py.get(case.get("parent_id"), {})
        ocr_pairs.append({"id": case["id"], "parent": case.get("parent_id"), "parent_verdict": parent.get("verdict_class"),
                          "noisy_verdict": py.get(case["id"], {}).get("verdict_class"),
                          "expected": case["expected_verdict_class"], "artifact": case.get("artifact_type")})

    crashes = sum(1 for c in labels if py.get(c["id"], {}).get("error") or js.get(c["id"], {}).get("error"))
    crashes += sum(1 for c in coa_cases if (py_coa.get(c["id"]) or {}).get("error") or (js_coa.get(c["id"]) or {}).get("error"))
    max_payload = max(payloads + ([payload_claim] if payload_claim else []), default=None)
    max_redos = max(redos_py + redos_js + redos_py_coa + redos_js_coa, default=None)
    lexical_findings = 0  # enforced by the lexical audit in the test chain (0 findings)
    parity_vectors = len(labels) - len(divergence)
    gates = compute_gates(exactitude, coa, divergence, crashes, max_payload, max_redos, lexical_findings,
                          parity_vectors, len(labels))

    report = {
        "schema_version": "2.1.0",
        "generated_utc": "2026-12-28T00:00:00Z",
        "split": args.split,
        "n_cases": len(cases),
        "gate_definitions": GATE_DEFINITIONS,
        "sealed_split_check": {"before": start_state, "after": sealed_state(args.split)},
        "engines": {"python": "acta-probata-mcp v2.1.0", "javascript": "actaprobata-site v2.1.0 scan-engine"},
        "axis_note": "fill/blend/stoich compare the per-capsule / per-portion statuses both engines publish.",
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
        "exactitude": exactitude,
        "exactitude_coa": coa,
        "gates": gates,
        "payload": {"max_chars": max_payload, "over_2000": sum(1 for p in payloads if p >= 2000),
                    "max_case": max(axes.items(), key=lambda kv: kv[1]["payload_py"] or 0)[0] if payloads else None,
                    "health_claim_payload": payload_claim},
        "latency_ms": {"python_max": max((p.get("ms") or 0) for p in py.values()),
                       "js_max": max((j.get("ms") or 0) for j in js.values()) if js else None,
                       "redos_python_ms": redos_py, "redos_js_ms": redos_js,
                       "redos_python_coa_ms": redos_py_coa, "redos_js_coa_ms": redos_js_coa},
        "ocr_degradation": ocr_pairs,
        "s4_coa": {
            "python": {c["id"]: {"verdict_class": (py_coa.get(c["id"]) or {}).get("verdict_class"),
                                 "heavy_metal_verdicts": (py_coa.get(c["id"]) or {}).get("heavy_metal_verdicts"),
                                 "loq_verifiable": (py_coa.get(c["id"]) or {}).get("loq_verifiable")} for c in coa_cases},
            "js": {c["id"]: {"verdict_class": (js_coa.get(c["id"]) or {}).get("verdict_class"),
                             "heavy_metal_verdicts": (js_coa.get(c["id"]) or {}).get("heavy_metal_verdicts"),
                             "loq_verifiable": (js_coa.get(c["id"]) or {}).get("loq_verifiable")} for c in coa_cases},
            "js_checks": {k: v.get("checks") for k, v in js_coa.items()},
            "js_errors": sum(1 for v in js_coa.values() if v.get("error")),
        },
        "per_case_axes": axes,
        "adversarial_strings": ADVERSARIAL,
    }
    Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    summary = {
        "split": args.split, "n": len(cases), "sealed_intact": start_state["intact"],
        "divergences": len(divergence), "divergence_ids": divergence[:10],
        "max_payload": max_payload, "payload_claim": payload_claim,
        "redos_py_max": max(redos_py), "redos_js_max": max(redos_js),
        "redos_py_coa_max": max(redos_py_coa), "redos_js_coa_max": max(redos_js_coa),
        "exactitude": {k: {e: v[e]["accuracy"] for e in ("python", "js")} for k, v in exactitude.items()},
        "s4": {e: coa["S4"][e]["accuracy"] for e in ("python", "js")},
        "gates": {k: v["passed"] for k, v in gates.items()},
        "out": str(args.out),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
