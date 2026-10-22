"""
coverage_verifier.py — proves the redesigned Boomi solution has not missed anything that
exists in the source flow(s).

Flow:
  1. /analyze saves the parsed IR:      source-ir.json   (MigrationPlan/ folder)
  2. `init` builds the list of every source item that must be accounted for (every step,
     mapping, connection, data contract and — for webMethods — every flow service) and writes
     a skeleton coverage.json with each item "unmapped".
  3. /migration-plan fills coverage.json: for each source item, WHERE it lives in the Boomi
     design (component + shape) or WHY it is intentionally merged / native / dropped.
  4. `check` verifies nothing is missing, unmapped, or unexplained. /migrate runs it again
     with --stage built (components must actually exist) and migration_validator includes it.

Dispositions:
  mapped       -> implemented as its own shape/step            (needs boomi_component)
  merged       -> redesigned: folded into another shape        (needs boomi_component + reason)
  native       -> handled natively by Boomi (e.g. retry, msg)  (needs boomi_component + reason)
  placeholder  -> stubbed, value/component unknown             (needs boomi_component + reason)
  dropped      -> intentionally not migrated                   (needs reason)

Every integration's main process must be named MAIN_<Name>.

Usage:
  python scripts/coverage_verifier.py init  --flow-name N [--ir-json file.json]
  python scripts/coverage_verifier.py check --flow-name N [--stage plan|built]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import boomi_common as common
import common_ir as ir_mod

MAIN_PREFIX = "MAIN_"
DISPOSITIONS = {"mapped", "merged", "native", "placeholder", "dropped"}
NEEDS_COMPONENT = {"mapped", "merged", "native", "placeholder"}
NEEDS_REASON = {"merged", "native", "placeholder", "dropped"}


def _plan_dir(flow_name: str) -> Path:
    return common.component_type_dir(flow_name, "plan")


def ir_path(flow_name: str) -> Path:
    return _plan_dir(flow_name) / "source-ir.json"


def coverage_path(flow_name: str) -> Path:
    return _plan_dir(flow_name) / "coverage.json"


def expected_items(ir: ir_mod.IntegrationIR) -> dict[str, str]:
    """Every source item that must be accounted for in the Boomi design: id -> label."""
    items: dict[str, str] = {}
    for svc in sorted((ir.consolidation or {}).get("service_to_component", {})):
        items[f"flow:{svc}"] = f"source flow service {svc}"
    for s in ir.steps:
        items[f"step:{s.id}"] = f"{s.type} @ {s.source_locator}"
    for i, m in enumerate(ir.mappings):
        items[f"map#{i}:{m.source}"] = f"mapping {m.source} -> {m.target}"
    for c in ir.connections:
        items[f"conn:{c.logical_name}"] = f"connection/call {c.logical_name} ({c.connector})"
    for c in ir.contracts:
        items[f"contract:{c.name}"] = f"data contract {c.name}"
    return items


def init_coverage(flow_name: str, ir: ir_mod.IntegrationIR | None = None, overwrite: bool = False) -> Path:
    if ir is None:
        ir = ir_mod.IntegrationIR.from_json(ir_path(flow_name))
    else:
        ir.to_json(ir_path(flow_name))
    path = coverage_path(flow_name)
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() and not overwrite else {}
    old_items = existing.get("items", {})
    cons = ir.consolidation or {}
    items = {}
    for k, label in expected_items(ir).items():
        entry = {"label": label, "disposition": "unmapped", "boomi_component": "", "boomi_shape": "", "reason": ""}
        if k.startswith("flow:"):
            entry["suggested_component"] = cons.get("service_to_component", {}).get(k[5:], "")
        entry.update({f: v for f, v in old_items.get(k, {}).items() if f != "label"})
        items[k] = entry
    data = {
        "flow_name": flow_name,
        "source_id": ir.source_id,
        "main_processes": existing.get("main_processes") or [i["process"] for i in cons.get("integrations", [])],
        "components": existing.get("components", []),
        "items": items,
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def check(flow_name: str, stage: str = "plan") -> tuple[bool, list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []
    stats = {"expected": 0, "covered": 0, "unmapped": 0, "missing": 0}

    ip, cp = ir_path(flow_name), coverage_path(flow_name)
    if not ip.exists():
        return False, [f"source IR not saved ({ip}) — /analyze must save it"], warnings, stats
    if not cp.exists():
        return False, [f"coverage matrix missing ({cp}) — run `coverage_verifier.py init`, then fill it in /migration-plan"], warnings, stats

    ir = ir_mod.IntegrationIR.from_json(ip)
    cov = json.loads(cp.read_text(encoding="utf-8"))
    expected = expected_items(ir)
    items = cov.get("items", {})
    components = set(cov.get("components", []))
    mains = cov.get("main_processes", [])
    stats["expected"] = len(expected)

    if not mains:
        errors.append("no main process declared (main_processes is empty)")
    for m in mains:
        if not m.startswith(MAIN_PREFIX):
            errors.append(f"main process '{m}' must be named {MAIN_PREFIX}<IntegrationName>")
        if m not in components:
            errors.append(f"main process '{m}' is not listed in components")
    ncons = len((ir.consolidation or {}).get("integrations", []))
    if ncons and len(mains) != ncons:
        warnings.append(f"{ncons} integration(s) detected in source but {len(mains)} main process(es) declared — confirm redesign")

    for k, label in expected.items():
        e = items.get(k)
        if e is None:
            stats["missing"] += 1
            errors.append(f"MISSED: {k} — {label} is not in the coverage matrix")
            continue
        d = e.get("disposition", "unmapped")
        if d not in DISPOSITIONS:
            stats["unmapped"] += 1
            errors.append(f"UNMAPPED: {k} — {label}")
            continue
        problem = False
        if d in NEEDS_COMPONENT:
            comp = e.get("boomi_component", "")
            if not comp:
                errors.append(f"{k}: disposition '{d}' needs boomi_component"); problem = True
            elif comp not in components:
                errors.append(f"{k}: boomi_component '{comp}' is not a declared component"); problem = True
        if d in NEEDS_REASON and not (e.get("reason") or "").strip():
            errors.append(f"{k}: disposition '{d}' needs a reason"); problem = True
        if not problem:
            stats["covered"] += 1
    for k in items:
        if k not in expected:
            warnings.append(f"{k}: in coverage matrix but not in source IR (stale?)")

    if stage == "built":
        import component_registry as registry
        reg = registry.load_registry(flow_name)
        for c in sorted(components):
            if c not in reg:
                errors.append(f"component '{c}' declared in plan but not generated (not in component registry)")
    return (not errors), errors, warnings, stats


def render(flow_name: str, stage: str = "plan") -> tuple[bool, str]:
    ok, errors, warnings, st = check(flow_name, stage)
    lines = [
        "Source Coverage Verification",
        "=" * 28,
        "",
        f"Status: {'PASSED' if ok else 'FAILED'}",
        f"  Source items expected: {st['expected']}",
        f"  Accounted for:         {st['covered']}",
        f"  Unmapped:              {st['unmapped']}",
        f"  Missed (not in matrix): {st['missing']}",
        "",
    ]
    if warnings:
        lines += ["Warnings:"] + [f"  - {w}" for w in warnings] + [""]
    if errors:
        lines += ["Errors:"] + [f"  - {e}" for e in errors] + [""]
    return ok, "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--flow-name", required=True)
    i.add_argument("--ir-json", type=Path, help="IR JSON from a parser's --json output (saved as source-ir.json)")
    i.add_argument("--overwrite", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--flow-name", required=True)
    c.add_argument("--stage", choices=["plan", "built"], default="plan")
    a = ap.parse_args()

    if a.cmd == "init":
        ir = None
        if a.ir_json:
            ir = ir_mod.IntegrationIR.from_dict(json.loads(a.ir_json.read_text(encoding="utf-8")))
        p = init_coverage(a.flow_name, ir, a.overwrite)
        print(f"Coverage matrix written: {p}")
        return 0
    ok, text = render(a.flow_name, a.stage)
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
