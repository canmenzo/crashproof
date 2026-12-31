"""Command line: crashproof targets | pass NAME | bench | compare | run | check-set"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace

from crashproof.bench import bench, compare
from crashproof.ledger import RESULTS
from crashproof.loop import next_pass, run
from crashproof.pipeline import load_config, run_pass
from crashproof.scope import ScopeError, all_targets, load_target
from crashproof.setcheck import check_set


def main() -> None:
    parser = argparse.ArgumentParser(prog="crashproof", description="No finding without a crash.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("targets", help="list targets and whether the scope gate lets them in")
    one = sub.add_parser("pass", help="scan, prove, patch, verify and report one target")
    one.add_argument("name")
    b = sub.add_parser("bench", help="run the training targets of one level and score them against the answer key")
    b.add_argument("--level", type=int, default=1, choices=[1, 2])
    b.add_argument("--run", default="1", help="a label, so that the same model can be run twice")
    b.add_argument("--scan-model")
    b.add_argument("--patch-model")
    b.add_argument("--scan-only", action="store_true", help="stop after the proof stage, patch nothing")
    b.add_argument("--parallel", type=int, default=4, help="targets worked on at once, so model calls at once")
    b.add_argument("--fresh", action="store_true", help="throw away this run's earlier results first")
    t = sub.add_parser("compare", help="one table over finished bench runs, for example L2-sonnet-run1 L2-sonnet-run2")
    t.add_argument("labels", nargs="+")
    sub.add_parser("run", help="the unattended loop, stop it with a file named STOP")
    c = sub.add_parser("check-set", help="replay and fuzz every training target against the answer key, no model")
    c.add_argument("--level", type=int)
    c.add_argument("--buggy-seconds", type=int, default=30)
    c.add_argument("--clean-seconds", type=int, default=120)
    args = parser.parse_args()
    cfg = load_config()

    if args.command == "targets":
        for name in all_targets():
            try:
                target = load_target(name)
                print(f"{name}: allowed ({target.kind}, {target.source})")
            except ScopeError as err:
                print(f"refused: {err}")
    elif args.command == "pass":
        name, out = next_pass([load_target(args.name).name], RESULTS / "passes")
        done = run_pass(load_target(name), out, cfg)
        proof = json.loads((out / "proof.json").read_text(encoding="utf-8"))
        proven = sum(c["proven"] for c in proof["claims"])
        print(f"{name}: {len(proof['claims'])} claims, {proven} proven, {len(proof['findings'])} crashes,")
        print(f"{done['total_seconds']}s, drafts in {out}")
    elif args.command == "bench":
        cfg = replace(cfg, scan_model=args.scan_model or cfg.scan_model, patch_model=args.patch_model or cfg.patch_model)
        cfg = replace(cfg, max_patches=0) if args.scan_only else cfg
        print(bench(cfg, args.level, args.run, args.parallel, args.fresh))
    elif args.command == "compare":
        print(compare(args.labels))
    elif args.command == "check-set":
        print(check_set(args.level, args.buggy_seconds, args.clean_seconds))
    else:
        run(cfg)
