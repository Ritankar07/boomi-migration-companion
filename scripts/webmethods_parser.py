"""
webmethods_parser.py — parses an IBM webMethods Integration Server package into a
common_ir.IntegrationIR, per `references/migration-mapping/celigo-webmethods-iib-mapping.md`
sections 3.1-3.4.

A webMethods package (see `webmethods-source/README.md`) is a directory containing:
  manifest.v3                  — package identity, dependencies, startup/shutdown services
  ns/<namespace>/node.ndf       — element metadata (per folder/service/document type)
  ns/<namespace>/node.idf       — signature (inputs/outputs) for services
  ns/<namespace>/flow.xml       — FLOW service steps (MAP, INVOKE, BRANCH, LOOP, REPEAT,
                                  SEQUENCE, EXIT) and pipeline
  ns/<namespace>/java.frag      — marks a Java service; code lives under code/source
  code/source, code/classes, code/jars, lib/ — custom Java service implementation
  config/, resources/           — package config, global variables (sanitized)

This is a best-effort structural parser: webMethods' actual manifest/ndf/flow.xml formats
vary by version and by whether a package was exported via VCS checkout or Designer export.
Per the mapping document's "Important Implementation Note", validate against a real export
from the actual tenant/version before relying on this for production migrations — this
parser degrades gracefully (flags what it can't parse) rather than guessing.

Usage:
    python scripts/webmethods_parser.py path/to/PackageName --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from lxml import etree

import common_ir as ir_mod

# flow.xml step element -> (IR step type, Boomi target pattern, dimension, tier) per mapping
# doc section 3.4. Tier here is a starting default; specific content (e.g. a Java service's
# own complexity) can push it to amber/red the same way the IIB adapter does.
FLOW_STEP_MAP = {
    "MAP": ("map", "Boomi Map / Set Properties", "transformation", "green"),
    "INVOKE": ("invoke", "Process Call or connector operation", "orchestration", "green"),
    "BRANCH": ("decision", "Decision or Route", "orchestration", "amber"),
    "LOOP": ("loop", "Document flow, Map looping, Flow Control or process loop", "orchestration", "amber"),
    "REPEAT": ("loop", "Flow Control retry loop", "transactions", "amber"),
    "SEQUENCE": ("sequence", "Try/Catch and controlled process paths", "transactions", "amber"),
    "EXIT": ("exit", "Try/Catch and controlled process paths", "transactions", "amber"),
}


def _parse_manifest(package_dir: Path) -> dict:
    manifest_path = package_dir / "manifest.v3"
    result = {"name": package_dir.name, "dependencies": [], "startup": [], "shutdown": [], "found": False}
    if not manifest_path.exists():
        return result
    result["found"] = True
    text = manifest_path.read_text(encoding="utf-8", errors="replace")
    # manifest.v3 is a Java properties-style file; requires= lists dependencies.
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("requires="):
            result["dependencies"] = [d.strip() for d in line.split("=", 1)[1].split(",") if d.strip()]
        elif line.startswith("startup="):
            result["startup"] = [s.strip() for s in line.split("=", 1)[1].split(",") if s.strip()]
        elif line.startswith("shutdown="):
            result["shutdown"] = [s.strip() for s in line.split("=", 1)[1].split(",") if s.strip()]
    return result


def _find_flow_files(package_dir: Path) -> list[Path]:
    ns_dir = package_dir / "ns"
    if not ns_dir.exists():
        return []
    return sorted(ns_dir.rglob("flow.xml"))


def _find_java_frags(package_dir: Path) -> list[Path]:
    ns_dir = package_dir / "ns"
    if not ns_dir.exists():
        return []
    return sorted(ns_dir.rglob("java.frag"))


def _find_node_ndfs(package_dir: Path) -> list[Path]:
    ns_dir = package_dir / "ns"
    if not ns_dir.exists():
        return []
    return sorted(ns_dir.rglob("node.ndf"))


def _service_name_from_ns_path(flow_path: Path, package_dir: Path) -> str:
    """webMethods canonical service names are the ns/ path with '.' separators, e.g.
    ns/com/example/orders/flow.xml -> com.example.orders."""
    try:
        rel = flow_path.relative_to(package_dir / "ns")
    except ValueError:
        return flow_path.stem
    parts = rel.parts[:-1]  # drop 'flow.xml'
    return ".".join(parts) if parts else flow_path.stem


def _parse_flow_xml(flow_path: Path) -> list[dict]:
    """Parse a flow.xml's top-level step sequence. webMethods flow.xml uses elements named
    after the step type (MAP, INVOKE, BRANCH, SEQUENCE, LOOP, REPEAT, EXIT) at arbitrary
    nesting; we walk the whole tree in document order and record each recognized step with
    its nesting depth, since BRANCH/SEQUENCE/LOOP are containers for further steps."""
    steps = []
    try:
        tree = etree.parse(str(flow_path))
    except etree.XMLSyntaxError as e:
        return [{"type": "PARSE_ERROR", "detail": str(e)}]

    root = tree.getroot()
    for el in root.iter():
        tag = etree.QName(el).localname.upper()
        if tag in FLOW_STEP_MAP:
            name = el.get("NAME") or el.get("name") or el.get("SERVICE") or tag
            steps.append({"type": tag, "name": name, "attrs": dict(el.attrib)})
    return steps


def _normalize_service_ref(ref: str) -> str:
    """webMethods INVOKE SERVICE refs look like 'com.example.orders:standardHandler';
    canonical names here are the ns path with '.' separators, so ':' becomes '.'."""
    return ref.strip().replace(":", ".").replace("/", ".")


def _boomi_name(service: str, shared: bool = False) -> str:
    """Integration main processes are MAIN_<name>; common subprocesses are Common_<name>."""
    base = re.sub(r"[^A-Za-z0-9_]", "_", service)
    return f"Common_{base}" if shared else f"MAIN_{base}"


def build_consolidation(services: dict[str, list[dict]], startup: list[str],
                        entry_override: list[str] | None = None) -> dict:
    """Plan the Boomi shape of a package: ONE process per integration entry point, with
    single-use callee flows inlined ("as is") and flows used by 2+ integrations promoted to
    common subprocesses. `services` maps canonical service name -> parsed flow steps.
    Pure analysis: no guessing -- recursion and unresolved invokes are flagged."""
    names = set(services)
    calls: dict[str, list[str]] = {n: [] for n in names}
    external: dict[str, set[str]] = {}
    for n, steps in services.items():
        for st in steps:
            if st.get("type") != "INVOKE":
                continue
            ref = st.get("attrs", {}).get("SERVICE") or st.get("name", "")
            target = _normalize_service_ref(ref)
            if target in names:
                if target not in calls[n]:
                    calls[n].append(target)
            else:
                external.setdefault(ref, set()).add(n)

    callers: dict[str, set[str]] = {n: set() for n in names}
    for n, cs in calls.items():
        for c in cs:
            callers[c].add(n)

    def reach(start: str) -> set[str]:
        seen, stack = set(), list(calls[start])
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            stack.extend(calls[x])
        return seen

    reach_cache = {n: reach(n) for n in names}
    cyclic = sorted(n for n in names if n in reach_cache[n])

    startup_norm = {_normalize_service_ref(x) for x in startup}
    if entry_override:
        entries = sorted(e for e in (_normalize_service_ref(x) for x in entry_override) if e in names)
    else:
        # Roots: nothing in the package calls them. Startup services are always entries.
        entries = sorted(n for n in names if not callers[n] or n in startup_norm)
    # A cycle with no outside caller has no root -- surface it rather than drop it.
    covered = set(entries)
    for e in entries:
        covered |= reach_cache[e]
    orphan_cycles = sorted(n for n in names if n not in covered)

    used_by: dict[str, set[str]] = {n: set() for n in names}
    for e in entries:
        for r in reach_cache[e]:
            if r != e:
                used_by[r].add(e)

    entry_set = set(entries)
    shared = {n for n in names if n not in entry_set and n not in orphan_cycles and (len(used_by[n]) >= 2 or n in cyclic)}
    # A shared flow whose only caller is another shared flow rides inside that flow's subprocess.
    folded_into: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        for n in sorted(shared):
            if n in folded_into or n in cyclic:
                continue
            cs = callers[n]
            if len(cs) == 1:
                (only,) = tuple(cs)
                if only in shared:
                    folded_into[n] = only
                    changed = True
    sub_roots = sorted(n for n in shared if n not in folded_into)

    def owner_component(svc: str, entry: str | None = None) -> str:
        while svc in folded_into:
            svc = folded_into[svc]
        return svc

    def component_for(svc: str) -> str:
        if svc in entry_set:
            return _boomi_name(svc)
        if svc in shared:
            return _boomi_name(owner_component(svc), shared=True)
        return ""  # inlined into its integration

    def direct_shared_calls(members: set[str], own: str) -> list[str]:
        out = []
        for m in sorted(members):
            for c in calls[m]:
                comp = component_for(c) if c in shared else ""
                if comp and comp != own and comp not in out:
                    out.append(comp)
        return out

    integrations = []
    for e in entries:
        inlined = sorted(r for r in reach_cache[e] if r not in shared and r not in entry_set)
        # entry points reachable from another entry stay their own process; note, don't inline
        integrations.append({
            "process": _boomi_name(e),
            "entry_service": e,
            "kind": "startup" if e in startup_norm else "integration",
            "inlined_services": inlined,
            "calls_shared": direct_shared_calls({e, *inlined}, _boomi_name(e)),
            "source_flow_count": 1 + len(inlined),
        })

    shared_out = []
    for r in sub_roots:
        members = {r} | {k for k, v in folded_into.items() if owner_component(k) == r}
        shared_out.append({
            "process": _boomi_name(r, shared=True),
            "service": r,
            "folded_services": sorted(members - {r}),
            "used_by": sorted(_boomi_name(u) for u in used_by[r]),
            "calls_shared": direct_shared_calls(members, _boomi_name(r, shared=True)),
            "recursive": r in cyclic,
        })

    # Build order: shared subprocesses first (dependencies), then integrations.
    order, done = [], set()
    pending = {x["process"]: x for x in shared_out}
    while pending:
        progressed = False
        for nm, x in sorted(pending.items()):
            if all(d in done or d not in pending for d in x["calls_shared"]):
                order.append(nm); done.add(nm); del pending[nm]; progressed = True
                break
        if not progressed:  # shared-to-shared cycle: keep deterministic, flagged below
            nm = sorted(pending)[0]
            order.append(nm); done.add(nm); del pending[nm]
    order += [i["process"] for i in integrations]

    service_map = {}
    for n in sorted(names):
        if n in entry_set:
            service_map[n] = _boomi_name(n)
        elif n in shared:
            service_map[n] = component_for(n)
        else:
            owners = sorted(_boomi_name(e) for e in entries if n in reach_cache[e])
            service_map[n] = owners[0] if len(owners) == 1 else "(orphan)"

    return {
        "rule": "one Boomi process per integration entry point; shared flows -> common subprocesses",
        "entry_points": entries,
        "integrations": integrations,
        "shared_subprocesses": shared_out,
        "service_to_component": service_map,
        "generation_order": order,
        "recursive_services": cyclic,
        "unreachable_cycles": orphan_cycles,
        "external_invokes": {k: sorted(v) for k, v in sorted(external.items())},
    }


def parse_package(package_dir: Path, entry_points: list[str] | None = None) -> ir_mod.IntegrationIR:
    if not package_dir.exists():
        raise FileNotFoundError(f"Package directory not found: {package_dir}")

    manifest = _parse_manifest(package_dir)
    ir = ir_mod.IntegrationIR(
        source_platform="webmethods",
        source_id=package_dir.name,
        business_name=package_dir.name,
    )

    if not manifest["found"]:
        ir.unresolved_questions.append(
            "manifest.v3 not found — package dependency/startup/shutdown info unavailable; "
            "confirm this is a complete package export, not a partial file selection."
        )
        ir_mod.score_dimension(ir, "artifacts", "red", "manifest.v3 missing")

    flow_files = _find_flow_files(package_dir)
    java_frags = _find_java_frags(package_dir)
    node_ndfs = _find_node_ndfs(package_dir)

    if not flow_files and not java_frags:
        ir.unresolved_questions.append(
            "No flow.xml or java.frag found under ns/ — nothing to migrate, or this isn't "
            "a webMethods package directory (expected ns/<namespace>/... layout)."
        )

    worst_orchestration = "green"
    worst_transactions = "green"

    service_steps: dict[str, list[dict]] = {}
    for flow_path in flow_files:
        service_name = _service_name_from_ns_path(flow_path, package_dir)
        service_steps[service_name] = [x for x in _parse_flow_xml(flow_path) if x["type"] != "PARSE_ERROR"]
    consolidation = build_consolidation(service_steps, manifest["startup"], entry_points) if service_steps else {}
    ir.consolidation = consolidation
    svc_map = consolidation.get("service_to_component", {})

    for flow_path in flow_files:
        service_name = _service_name_from_ns_path(flow_path, package_dir)
        steps = _parse_flow_xml(flow_path)

        for i, step in enumerate(steps):
            if step["type"] == "PARSE_ERROR":
                ir.unresolved_questions.append(f"{flow_path}: XML parse error — {step['detail']}")
                continue
            step_type, boomi_target, dimension, tier = FLOW_STEP_MAP[step["type"]]
            step_id = f"{service_name}#{i}:{step['type']}"
            ir.steps.append(
                ir_mod.Step(
                    id=step_id,
                    type=step_type,
                    config={"webmethods_step": step["type"], "boomi_target": boomi_target, "raw": step.get("attrs", {}),
                            "source_service": service_name, "boomi_component": svc_map.get(service_name, "")},
                    source_locator=f"{flow_path}#{step.get('name', step['type'])}",
                )
            )
            ir_mod.merge_traceability(ir, source_ref=str(flow_path), ir_ref=step_id)

            if step["type"] == "MAP":
                ir.mappings.append(ir_mod.Mapping(source=f"{service_name}.pipeline", target="(pending /migration-plan)"))
            if step["type"] == "INVOKE":
                invoked = step.get("attrs", {}).get("SERVICE") or step.get("name", "unknown")
                target = _normalize_service_ref(invoked)
                if target in service_steps:
                    # In-package flow: inlined or a common subprocess call -- not a connector.
                    ir.steps[-1].config["calls_service"] = target
                    ir.steps[-1].config["calls_component"] = svc_map.get(target, "")
                else:
                    ir.connections.append(ir_mod.ConnectorOperation(logical_name=invoked, connector="external-service-or-adapter"))
            if dimension == "orchestration" and ir_mod.TIER_RANK[tier] > ir_mod.TIER_RANK[worst_orchestration]:
                worst_orchestration = tier
            if dimension == "transactions" and ir_mod.TIER_RANK[tier] > ir_mod.TIER_RANK[worst_transactions]:
                worst_transactions = tier

    if flow_files:
        ir_mod.score_dimension(ir, "orchestration", worst_orchestration, f"{len(flow_files)} FLOW service(s) parsed")
        ir_mod.score_dimension(ir, "transactions", worst_transactions, "SEQUENCE/EXIT/REPEAT retry semantics present" if worst_transactions != "green" else "no complex retry/exit semantics detected")

    if java_frags:
        for jf in java_frags:
            service_name = _service_name_from_ns_path(jf, package_dir)
            ir.unresolved_questions.append(
                f"Java service '{service_name}' ({jf}) requires manual algorithm review — "
                f"port the core algorithm, not the webMethods pipeline APIs, per mapping doc guidance."
            )
        ir_mod.score_dimension(ir, "transformation", "amber", f"{len(java_frags)} Java service(s) require manual review")
    else:
        ir_mod.score_dimension(ir, "transformation", "green", "no Java services found")

    if consolidation:
        for svc in [x for x in consolidation["recursive_services"] if x not in consolidation["unreachable_cycles"]]:
            ir.unresolved_questions.append(
                f"Flow '{svc}' is recursive (calls itself directly or via a cycle). It is planned as a "
                f"standalone common subprocess; confirm the recursion bound before building."
            )
        for svc in consolidation["unreachable_cycles"]:
            ir.unresolved_questions.append(
                f"Flow '{svc}' is not reachable from any integration entry point (orphan or call cycle). "
                f"Planned as a placeholder subprocess; confirm the real entry (re-run with --entry)."
            )
        for ext, callers_ in consolidation["external_invokes"].items():
            ir.unresolved_questions.append(
                f"INVOKE of '{ext}' (from {', '.join(callers_)}) is not in this package -- built-in/WmPublic "
                f"service or another package. Will be created as a placeholder (connector/subprocess stub or <PLACEHOLDER_*>) via placeholder_registry; replace once the real service is known."
            )
        n_shared = len(consolidation["shared_subprocesses"])
        if consolidation["recursive_services"] or consolidation["unreachable_cycles"]:
            ir_mod.score_dimension(ir, "artifacts", "amber", "recursive flow(s) need manual review")
        elif n_shared:
            ir_mod.score_dimension(ir, "artifacts", "green", f"{n_shared} common subprocess(es) to build once")

    # Document types / schemas contribute to data contracts (best-effort: look for
    # node.ndf files whose sibling node.idf declares a document-type-like structure).
    for ndf in node_ndfs:
        ir.contracts.append(ir_mod.DataContract(name=_service_name_from_ns_path(ndf, package_dir), format="unknown"))

    ir.complexity.rollup()
    return ir


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--entry", action="append", default=None,
                        help="Override auto-detected integration entry service (repeatable)")
    args = parser.parse_args()

    try:
        ir = parse_package(args.package_dir, args.entry)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(ir.to_dict(), indent=2))
    else:
        print(f"Package: {ir.source_id}  [{ir.complexity.tier.upper()}]")
        print(f"  Steps: {len(ir.steps)}  Mappings: {len(ir.mappings)}  Connections: {len(ir.connections)}  Contracts: {len(ir.contracts)}")
        for dim, v in ir.complexity.dimensions.items():
            print(f"  {dim}: {v['tier']} — {v['reason']}")
        c = ir.consolidation
        if c:
            print(f"  Consolidation: {len(c['integrations'])} integration process(es), "
                  f"{len(c['shared_subprocesses'])} common subprocess(es)")
            for i in c["integrations"]:
                print(f"    PROCESS {i['process']} <- {i['source_flow_count']} source flow(s); "
                      f"calls: {', '.join(i['calls_shared']) or '-'}")
            for sp in c["shared_subprocesses"]:
                print(f"    SUBPROCESS {sp['process']} used by {', '.join(sp['used_by'])}")
        for q in ir.unresolved_questions:
            print(f"  ! {q}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
