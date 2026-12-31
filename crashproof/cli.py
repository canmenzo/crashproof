"""Command line: crashproof targets | pass NAME | bench | compare | run | check-set"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

from crashproof.bench import bench, compare
from crashproof.fix import read_fix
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
    one.add_argument("--fix", nargs=2, metavar=("CLONE", "COMMIT"), help="ask only: is this fix complete, is its bug elsewhere")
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
        target = load_target(args.name)
        fix = read_fix(target, Path(args.fix[0]), args.fix[1]) if args.fix else None
        name, out = next_pass([target.name], RESULTS / f"fix-{args.fix[1][:7]}" if args.fix else RESULTS / "passes")
        done = run_pass(target, out, cfg, start=fix)
        proof = json.loads((out / "proof.json").read_text(encoding="utf-8"))
        proven = sum(c["proven"] for c in proof["claims"])
        counts = f"{len(proof['findings'])} crashes, {len(proof['minor'])} minor warnings"
        print(f"{name}: {len(proof['claims'])} claims, {proven} proven, {counts},")
        refused = proof["refused"]
        rest = "" if refused["complete"] else ", NOT all: see build32_log in proof.json, or the time was up"
        print(f"memory requests refused one by one: {refused['tried']}{rest}")
        for crash in refused["crashes"]:
            print(f"crash when memory runs out: {crash['signature']}, asked for at {crash['request']}")
        if fix:
            checked = json.loads((out / "fix.json").read_text(encoding="utf-8"))
            print(checked["verdict"])
            for lead in (proof["claims"][i] for i in checked["leads"]):
                crash = f" Its input crashes elsewhere: {lead['signature']}." if lead["crashed"] else ""
                print(f"lead, not proven: {lead['file']}:{lead['line']} {lead['function']}: {lead['why']}{crash}")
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
