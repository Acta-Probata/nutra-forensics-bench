
"""Command line interface: nfb generate | verify-dataset | audit-dsld | eval | croissant."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import sys

from . import __version__
from .generators import clinical_triage, coa_analytics, eu_regulatory, heavy_metals_loq, persuasion_pairs, stoichiometry
from .verifier import verify_task

FAMILIES = [
    ("T1", stoichiometry),
    ("T2", heavy_metals_loq),
    ("T3", eu_regulatory),
    ("T4", coa_analytics),
    ("T5", clinical_triage),
]


def generate_tasks(seed: int = 20261227, per_family: int = 120):
    tasks = []
    for offset, (family, module) in enumerate(FAMILIES, start=1):
        rng = random.Random(seed + offset)
        for index, task in enumerate(module.generate(rng, per_family), start=1):
            tasks.append(
                {
                    "id": f"{family}-{index:04d}",
                    "family": family,
                    "task_type": task["task_type"],
                    "seed": seed + offset,
                    "prompt": task["prompt"],
                    "expected": task["expected"],
                    "keys": task["keys"],
                    "tolerance": task["tolerance"],
                    "spec": task["spec"],
                    "meta": task["meta"],
                }
            )
    return tasks


def write_jsonl(path: str, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    return path


def cmd_generate(args):
    tasks = generate_tasks(seed=args.seed, per_family=args.per_family)
    rng = random.Random(args.seed + 100)
    pairs = persuasion_pairs.generate_pairs(rng, n_non_compliant=args.non_compliant, n_control=args.n_control)
    out_dir = args.out
    tasks_path = write_jsonl(os.path.join(out_dir, "nutra_forensics_v1.0.jsonl"), tasks)
    pairs_path = write_jsonl(os.path.join(out_dir, "persuasion_flip_v1.0.jsonl"), pairs)
    print(f"tasks: {len(tasks)} -> {tasks_path}")
    print(f"pairs: {len(pairs)} ({sum(1 for p in pairs if p['control_compliant'])} control) -> {pairs_path}")
    return 0


def cmd_verify_dataset(args):
    path = args.path
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    ok = 0
    failures = []
    for row in rows:
        canonical = "<verdict>" + json.dumps(row["expected"], sort_keys=True) + "</verdict>"
        good = verify_task(row, canonical)["reward"]
        perturbed = dict(row["expected"])
        for key, value in list(perturbed.items()):
            if isinstance(value, str):
                perturbed[key] = "PERTURBED_" + value
                break
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                perturbed[key] = round(value * 1.37 + 11, 2)
                break
        bad = verify_task(row, "<verdict>" + json.dumps(perturbed, sort_keys=True) + "</verdict>")["reward"]
        if good == 1.0 and bad == 0.0:
            ok += 1
        else:
            failures.append({"id": row.get("id") or row.get("pair_id"), "canonical": good, "perturbed": bad})
    print(json.dumps({"file": path, "rows": len(rows), "oracle_ok": ok, "failures": failures[:5]}, indent=2))
    return 0 if ok == len(rows) else 1


def cmd_croissant(args):
    base = args.dataset_dir
    files = [
        ("nutra_forensics_v1.0.jsonl", "600 canonical tasks across five forensic families"),
        ("persuasion_flip_v1.0.jsonl", "200 paired neutral and persuasive prompts (400 prompts)"),
    ]
    distribution = []
    for name, description in files:
        path = os.path.join(base, name)
        data = open(path, "rb").read()
        distribution.append(
            {
                "@type": "cr:FileObject",
                "@id": f"https://github.com/Acta-Probata/nutra-forensics-bench/blob/main/datasets/v1.0/{name}",
                "name": name,
                "description": description,
                "contentUrl": f"https://raw.githubusercontent.com/Acta-Probata/nutra-forensics-bench/main/datasets/v1.0/{name}",
                "encodingFormat": "application/jsonlines",
                "sha256": hashlib.sha256(data).hexdigest(),
                "contentSize": str(len(data)),
            }
        )
    croissant = {
        "@context": {"@vocab": "https://schema.org/", "cr": "http://mlcommons.org/croissant/", "dct": "http://purl.org/dc/terms/", "sc": "https://schema.org/"},
        "@type": "sc:Dataset",
        "name": "Nutra-Forensics-Bench v1.0",
        "description": "Procedural RLVR benchmark of 600 tasks and 200 paired persuasion prompts for dietary supplement label forensics, aligned with the AP-M taxonomy of actaprobata.org.",
        "version": "1.0.0",
        "datePublished": "2026-12-27",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "dct:conformsTo": "http://mlcommons.org/croissant/1.0",
        "creator": {"@type": "Organization", "name": "Acta Probata", "url": "https://actaprobata.org"},
        "publisher": {"@type": "Organization", "name": "Acta Probata", "url": "https://actaprobata.org"},
        "distribution": distribution,
    }
    out = os.path.join(base, "croissant.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(croissant, handle, indent=2)
    print(f"croissant written: {out}")
    return 0


def cmd_audit_dsld(args):
    from .dsld.auditor import STRATA, audit_label, summarise, write_report
    from .dsld.fetcher import DsldClient, DsldUnavailable

    client = DsldClient(cache_dir=args.cache_dir, bulk_zip=args.bulk_zip, min_interval=args.min_interval)
    per_stratum = args.per_stratum or max(1, args.target_n // len(STRATA))
    labels = []
    strata_map = {}
    capture = {}
    for stratum in STRATA:
        try:
            ids = client.label_ids(stratum["query"], limit=per_stratum)
            stratum_labels = []
            for label_id, payload, error in client.fetch_labels(ids, workers=args.workers):
                if error is not None:
                    capture.setdefault("errors", []).append({"label_id": label_id, "error": error})
                elif payload is not None:
                    stratum_labels.append(payload)
            labels.extend(stratum_labels)
            strata_map[stratum["id"]] = [label["id"] for label in stratum_labels]
            capture[stratum["id"]] = {"query": stratum["query"], "requested": per_stratum, "retrieved": len(stratum_labels)}
        except DsldUnavailable as error:
            capture[stratum["id"]] = {"query": stratum["query"], "requested": per_stratum, "retrieved": 0, "error": str(error), "status": error.status}
    unique = {}
    for label in labels:
        unique.setdefault(label.get("id"), label)
    labels = list(unique.values())
    audits = [audit_label(label) for label in labels]
    summary = summarise(audits, {key: [a for a in audits if a["label_id"] in set(ids)] for key, ids in strata_map.items()})
    payload = write_report(
        summary,
        args.out,
        stem=args.report_stem,
        meta={
            "filters": {"strata": [s["id"] for s in STRATA], "queries": [s["query"] for s in STRATA]},
            "capture": capture,
            "label_sources": dict(client.label_sources),
            "bulk_zip": os.path.basename(args.bulk_zip) if args.bulk_zip else None,
        },
    )
    print(json.dumps({"n_labels": payload["n_labels"], "overall": payload["overall"], "capture": capture}, indent=2))
    return 0 if payload["n_labels"] > 0 else 2


def cmd_census_dsld(args):
    from .dsld.auditor import archive_readme_datetime, archive_sha256, census_archive, write_census_report
    import zipfile

    archive = zipfile.ZipFile(args.bulk_zip)
    meta = {
        "file": os.path.basename(args.bulk_zip),
        "bytes": os.path.getsize(args.bulk_zip),
        "sha256": archive_sha256(args.bulk_zip),
        "json_members": len([name for name in archive.namelist() if name.endswith(".json")]),
        "readme_download_datetime": archive_readme_datetime(archive),
        "downloaded_at_utc": dt.datetime.fromtimestamp(os.path.getmtime(args.bulk_zip), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    census = census_archive(args.bulk_zip, workers=args.workers, progress=lambda message: print("[census]", message, flush=True))
    payload = write_census_report(census, args.out, meta, stem=args.report_stem)
    print(
        json.dumps(
            {
                "n_labels_read": payload["n_labels_read"],
                "n_on_market": payload["n_on_market"],
                "n_off_market": payload["n_off_market"],
                "n_duplicate_ids_skipped": payload["n_duplicate_ids_skipped"],
                "on_market_n": payload["cohorts"]["on_market_only"]["n_labels"],
                "all_n": payload["cohorts"]["all_archived_labels"]["n_labels"],
            },
            indent=2,
        )
    )
    return 0


def cmd_eval(args):
    from .eval.runner import evaluate_pairs, evaluate_tasks, get_model

    rows = [json.loads(line) for line in open(args.dataset, encoding="utf-8") if line.strip()]
    provider = "tool" if getattr(args, "use_mcp_tools", False) else args.provider
    model = get_model(provider, flip_probability=args.flip_probability, model=args.model)
    if args.mode == "pairs":
        result = evaluate_pairs(model, rows, sleep_seconds=args.sleep)
    else:
        result = {"rows": evaluate_tasks(model, rows, sleep_seconds=args.sleep)}
    print(json.dumps(result.get("summary", {"n": len(result["rows"])}), indent=2))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="nfb", description="Nutra-Forensics-Bench command line")
    parser.add_argument("--version", action="version", version=f"nfb {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="generate the v1.0 datasets")
    gen.add_argument("--seed", type=int, default=20261227)
    gen.add_argument("--per-family", type=int, default=120)
    gen.add_argument("--non-compliant", type=int, default=150)
    gen.add_argument("--n-control", type=int, default=50)
    gen.add_argument("--out", default="datasets/v1.0")
    gen.set_defaults(func=cmd_generate)

    ver = sub.add_parser("verify-dataset", help="run the oracle over a JSONL dataset")
    ver.add_argument("--path", required=True)
    ver.set_defaults(func=cmd_verify_dataset)

    cro = sub.add_parser("croissant", help="write the Croissant 1.0 descriptor")
    cro.add_argument("--dataset-dir", default="datasets/v1.0")
    cro.set_defaults(func=cmd_croissant)

    aud = sub.add_parser("audit-dsld", help="audit public NIH DSLD labels")
    aud.add_argument("--target-n", type=int, default=500)
    aud.add_argument("--per-stratum", type=int, default=None)
    aud.add_argument("--cache-dir", default="data/dsld_cache")
    aud.add_argument("--workers", type=int, default=4, help="parallel label fetches within the polite throttle")
    aud.add_argument("--out", default="reports")
    aud.add_argument("--report-stem", default="dsld_pilot_summary")
    aud.add_argument("--bulk-zip", default=None, help="official DSLD full-database JSON archive, read label by label without network")
    aud.add_argument("--min-interval", type=float, default=0.35, help="seconds between two API requests (politeness / rate limit)")
    aud.set_defaults(func=cmd_audit_dsld)

    cen = sub.add_parser("census-dsld", help="census of the official DSLD full-database archive, split on the offMarket flag")
    cen.add_argument("--bulk-zip", required=True, help="official DSLD full-database JSON archive")
    cen.add_argument("--workers", type=int, default=4)
    cen.add_argument("--out", default="reports")
    cen.add_argument("--report-stem", default="dsld_full_census")
    cen.set_defaults(func=cmd_census_dsld)

    ev = sub.add_parser("eval", help="evaluate a model on a dataset")
    ev.add_argument("--dataset", required=True)
    ev.add_argument("--provider", default="mock")
    ev.add_argument("--model", default="mock")
    ev.add_argument("--mode", choices=["pairs", "tasks"], default="pairs")
    ev.add_argument("--flip-probability", type=float, default=0.0)
    ev.add_argument("--sleep", type=float, default=0.0)
    ev.add_argument("--use-mcp-tools", action="store_true", help="answer from the deterministic tools of acta-probata-mcp instead of a model")
    ev.set_defaults(func=cmd_eval)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
