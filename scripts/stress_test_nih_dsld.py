#!/usr/bin/env python3
"""Stress-test evaluate_evidence_readiness on 500 real NIH DSLD labels (read-only, offline, 0 API)."""
from __future__ import annotations

import glob
import hashlib
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "/root/acta-probata-mcp/src")
import build_h2_corpus as B  # noqa: E402
from acta_probata_mcp import tools as T  # noqa: E402

CACHE = ROOT / "data" / "dsld_cache" / "label"


def render(record: dict) -> str | None:
    serving_list = record.get("servingSizes") or []
    if not serving_list:
        return None
    serving = serving_list[0]
    unit = str(serving.get("unit") or "capsule(s)")
    lo, hi = serving.get("minQuantity"), serving.get("maxQuantity")
    if lo is None:
        return None
    count = f"{int(lo)}" if lo == hi else f"{int(lo)} to {int(hi)}"
    lines = [f" Serving Size: {count} {unit.replace('(s)', 's')}".strip()]
    rows = record.get("ingredientRows") or []
    if not rows:
        return None
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        quantity = row.get("quantity")
        first = (quantity or [{}])[0] if isinstance(quantity, list) else {}
        qty, qunit = first.get("quantity"), first.get("unit")
        lines.append(f"{name} {qty:g} {qunit}" if isinstance(qty, (int, float)) else name)
        for nested in row.get("nestedRows") or []:
            nname = str(nested.get("name") or "").strip()
            if not nname:
                continue
            nq = nested.get("quantity")
            nfirst = (nq or [{}])[0] if isinstance(nq, list) else {}
            nqty, nunit = nfirst.get("quantity"), nfirst.get("unit")
            lines.append(f"  {nname} {nqty:g} {nunit}" if isinstance(nqty, (int, float)) else f"  {nname}")
    return "\n".join(lines)


def main() -> int:
    files = sorted(glob.glob(str(CACHE / "*.json")))
    labels = []
    for path in files:
        try:
            record = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            continue
        text = render(record)
        if text:
            labels.append((Path(path).stem, text))
        if len(labels) >= 500:
            break
    print("labels", len(labels), "of", len(files), "cached NIH DSLD records")
    latencies = []
    levels = Counter()
    causes = Counter()
    examples = {}
    exceptions = 0
    for ident, text in labels:
        started = time.perf_counter()
        try:
            result = T.evaluate_evidence_readiness(label_text=text)
        except Exception as exc:  # noqa: BLE001
            exceptions += 1
            print("CRASH", ident, type(exc).__name__, str(exc)[:80])
            continue
        latencies.append((time.perf_counter() - started) * 1000)
        level = result["evidence_level"]
        levels[level] += 1
        if level != "E0_ANOMALY_FLAGGED":
            continue
        audit = T.parse_and_audit_label_text(text)
        calc = audit.get("calculations") or {}
        reasons = []
        if audit.get("verdict_class") == "PROVEN_ARITHMETIC_ANOMALY":
            reasons.append("label_proven_arithmetic_anomaly")
        for item in calc.get("stoichiometry") or []:
            if str(item.get("status")) == "WARN":
                reasons.append("stoichiometry_ceiling_breach")
                break
        fill = calc.get("capsule_fill") or {}
        if fill.get("status") == "WARN":
            reasons.append("capsule_overfill")
        for flag in calc.get("eu_regulatory_flags") or []:
            if str(flag.get("status")) in ("CRITICAL", "PROBABLE"):
                reasons.append("eu_regulatory_flag:" + str(flag.get("code")))
        for reason in reasons or ["other_e0"]:
            causes[reason] += 1
            examples.setdefault(reason, []).append((hashlib.sha1(text.encode()).hexdigest()[:10], " | ".join(text.splitlines()[:3])[:110]))
    latencies.sort()

    def pct(p):
        if not latencies:
            return None
        index = min(len(latencies) - 1, int(round((p / 100) * (len(latencies) - 1))))
        return round(latencies[index], 2)

    print("exceptions", exceptions)
    print("latency ms p50", pct(50), "p95", pct(95), "p99", pct(99), "median", round(statistics.median(latencies), 2))
    print("levels", {k[:2]: v for k, v in sorted(levels.items())})
    print("top E0 causes:")
    for reason, count in causes.most_common(5):
        print(" ", count, reason)
    for reason, count in causes.most_common(3):
        print("examples for", reason)
        for ref, snippet in examples[reason][:3]:
            print("  ", ref, "|", snippet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
