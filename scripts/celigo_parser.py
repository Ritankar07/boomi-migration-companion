"""
celigo_parser.py — parses a Celigo integrator.io integration export into a
common_ir.IntegrationIR, per
`references/migration-mapping/celigo-webmethods-iib-mapping.md` sections 2.1-2.4.

A Celigo integration (see `celigo-source/README.md`) is a directory containing JSON
resources exported from the platform or pulled via the Celigo API:
  integration.json          — container: name, ID, mode, flows, settings, shared resources
  flows/*.json              — execution mode, schedule/webhook, source export, imports,
                               routers/branches, sequencing
  exports/*.json            — connection ref, source object/endpoint, filters, paging,
                               delta logic, pre-save hooks
  imports/*.json            — connection ref, destination object/endpoint, operation,
                               mappings, lookups, batching, response handling
  connections/*.json        — connector type, endpoint, auth method (sanitized — never
                               real secret values)
  scripts/*.js              — JavaScript hooks (pre-save, post-submit, etc.)
  lookups/*, file-definitions/*.json, apis/*, samples/*

This is a best-effort structural parser against Celigo's JSON resource shapes as documented
by the Celigo Developer Platform API. Actual field names can vary by API version — per the
mapping document's "Important Implementation Note", validate against real exports from the
actual tenant before production use.

Usage:
    python scripts/celigo_parser.py path/to/IntegrationFolder --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import common_ir as ir_mod

# Celigo construct -> (IR step type, Boomi target, dimension) per mapping doc section 2.4.
EXPORT_TARGET = ("extract", "Source Connector + Operation", "connectivity")
IMPORT_TARGET = ("load", "Destination Connector + Operation", "connectivity")
ROUTER_TARGET = ("decision", "Decision or Route", "orchestration")

# JavaScript hook patterns that signal higher complexity — mirrors the caution in the
# mapping doc's Celigo risk hotspot note (hidden connection settings, complex mappings,
# paging/delta logic, operational retry behavior).
HOOK_COMPLEXITY_SIGNALS = [
    r"\bfor\s*\(", r"\bwhile\s*\(", r"\bfetch\(", r"\brequire\(", r"\bJSON\.parse\(",
    r"\btry\s*{", r"\.then\(", r"async\s+function",
]


def _load_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (json.JSONDecodeError, OSError):
        return None


def _find_files(integration_dir: Path, subfolder: str, pattern: str = "*.json") -> list[Path]:
    # Support both the flat convention (subfolder directly under the integration dir) and
    # the nested "integrations/<id>/<subfolder>" convention from the mapping doc.
    direct = sorted((integration_dir / subfolder).glob(pattern)) if (integration_dir / subfolder).exists() else []
    nested = sorted(integration_dir.glob(f"integrations/*/{subfolder}/{pattern}"))
    return direct + nested


def parse_integration(integration_dir: Path) -> ir_mod.IntegrationIR:
    if not integration_dir.exists():
        raise FileNotFoundError(f"Integration directory not found: {integration_dir}")

    integration_json = None
    for candidate in [integration_dir / "integration.json", *integration_dir.glob("integrations/*/integration.json")]:
        if candidate.exists():
            integration_json = _load_json(candidate)
            break

    name = integration_dir.name
    source_id = integration_dir.name
    if integration_json:
        name = integration_json.get("name", name)
        source_id = str(integration_json.get("_id", source_id))

    ir = ir_mod.IntegrationIR(source_platform="celigo", source_id=source_id, business_name=name)

    if not integration_json:
        ir.unresolved_questions.append(
            "integration.json not found — proceeding with whatever flows/exports/imports "
            "are directly present, but integration-level grouping/ownership metadata is "
            "unavailable."
        )
        ir_mod.score_dimension(ir, "artifacts", "amber", "integration.json missing")

    flow_files = _find_files(integration_dir, "flows")
    export_files = _find_files(integration_dir, "exports")
    import_files = _find_files(integration_dir, "imports")
    connection_files = _find_files(integration_dir, "connections")
    script_files = _find_files(integration_dir, "scripts", "*.js")

    if not flow_files:
        ir.unresolved_questions.append("No flow JSON files found — nothing to migrate for this integration.")

    exports_by_id = {}
    for ef in export_files:
        data = _load_json(ef)
        if data:
            exports_by_id[str(data.get("_id", ef.stem))] = data

    imports_by_id = {}
    for imf in import_files:
        data = _load_json(imf)
        if data:
            imports_by_id[str(data.get("_id", imf.stem))] = data

    worst_orchestration = "green"

    for ff in flow_files:
        flow = _load_json(ff)
        if not flow:
            ir.unresolved_questions.append(f"{ff}: could not parse as JSON")
            continue

        flow_name = flow.get("name", ff.stem)
        trigger_type = "webhook" if flow.get("webhook") else ("schedule" if flow.get("schedule") else "manual")
        if ir.trigger is None:
            ir.trigger = ir_mod.Trigger(type=trigger_type, configuration=flow.get("schedule") or flow.get("webhook") or {})

        # Source export (P0 per mapping doc 2.2)
        export_ref = flow.get("_exportId") or flow.get("export", {}).get("_id")
        if export_ref:
            export_data = exports_by_id.get(str(export_ref), {})
            step_id = f"{flow_name}#export:{export_ref}"
            ir.steps.append(
                ir_mod.Step(id=step_id, type=EXPORT_TARGET[0], config={"boomi_target": EXPORT_TARGET[1], "export_id": export_ref}, source_locator=str(ff))
            )
            ir_mod.merge_traceability(ir, source_ref=str(ff), ir_ref=step_id)
            conn = export_data.get("connection") or export_data.get("_connectionId")
            if conn:
                ir.connections.append(ir_mod.ConnectorOperation(logical_name=f"export:{export_ref}", connector=str(conn)))
            if export_data.get("delta") or export_data.get("filter"):
                ir_mod.score_dimension(ir, "connectivity", "amber", f"export {export_ref} uses delta/paging/filter logic")

        # Imports (可 multiple per flow; P0)
        import_refs = flow.get("_importIds") or ([flow["import"]["_id"]] if flow.get("import", {}).get("_id") else [])
        for import_ref in import_refs:
            import_data = imports_by_id.get(str(import_ref), {})
            step_id = f"{flow_name}#import:{import_ref}"
            ir.steps.append(
                ir_mod.Step(id=step_id, type=IMPORT_TARGET[0], config={"boomi_target": IMPORT_TARGET[1], "import_id": import_ref}, source_locator=str(ff))
            )
            ir_mod.merge_traceability(ir, source_ref=str(ff), ir_ref=step_id)
            conn = import_data.get("connection") or import_data.get("_connectionId")
            if conn:
                ir.connections.append(ir_mod.ConnectorOperation(logical_name=f"import:{import_ref}", connector=str(conn)))
            mappings = import_data.get("mapping", {}).get("fields", []) if isinstance(import_data.get("mapping"), dict) else []
            for m in mappings:
                ir.mappings.append(
                    ir_mod.Mapping(
                        source=m.get("extract", "?"),
                        target=m.get("generate", "?"),
                        lookup=m.get("lookupName"),
                        condition=m.get("conditional"),
                    )
                )
            if import_data.get("ignoreExisting") is False or import_data.get("responseMapping"):
                pass  # placeholder for future response-handling-specific scoring

        # Routers / branches (orchestration)
        routers = flow.get("routers") or flow.get("branches") or []
        if routers:
            step_id = f"{flow_name}#router"
            ir.steps.append(
                ir_mod.Step(id=step_id, type=ROUTER_TARGET[0], config={"boomi_target": ROUTER_TARGET[1], "router_count": len(routers)}, source_locator=str(ff))
            )
            worst_orchestration = "amber"

    if flow_files:
        ir_mod.score_dimension(ir, "orchestration", worst_orchestration, f"{len(flow_files)} flow(s) parsed" + (", router/branch logic present" if worst_orchestration != "green" else ""))

    # Connections -> data contracts / connectivity notes (sanitized: never read secret fields)
    for cf in connection_files:
        conn = _load_json(cf)
        if conn:
            ir.connections.append(
                ir_mod.ConnectorOperation(
                    logical_name=conn.get("name", cf.stem),
                    connector=conn.get("type", "unknown"),
                    secret_ref="<PLACEHOLDER_CONNECTION_SECRET>",
                )
            )

    # JavaScript hooks — flag complexity, never attempt to auto-translate arbitrary JS.
    if script_files:
        worst_script_tier = "amber"
        flagged = []
        for sf in script_files:
            text = sf.read_text(encoding="utf-8", errors="replace")
            hits = [p for p in HOOK_COMPLEXITY_SIGNALS if re.search(p, text)]
            if hits:
                worst_script_tier = "red"
                flagged.append(sf.name)
            ir.unresolved_questions.append(
                f"JavaScript hook '{sf.name}' requires manual review for translation to a "
                f"Boomi Map function, Decision, Data Process script, or subprocess."
            )
        ir_mod.score_dimension(
            ir, "transformation", worst_script_tier,
            f"{len(script_files)} JS hook(s)" + (f", complex patterns in {flagged}" if flagged else ""),
        )
    else:
        ir_mod.score_dimension(ir, "transformation", "green", "no JavaScript hooks found")

    ir.complexity.rollup()
    return ir


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("integration_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        ir = parse_integration(args.integration_dir)
    except FileNotFoundError as e:
        print(str(e), file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(ir.to_dict(), indent=2))
    else:
        print(f"Integration: {ir.source_id} ({ir.business_name})  [{ir.complexity.tier.upper()}]")
        print(f"  Steps: {len(ir.steps)}  Mappings: {len(ir.mappings)}  Connections: {len(ir.connections)}  Contracts: {len(ir.contracts)}")
        for dim, v in ir.complexity.dimensions.items():
            print(f"  {dim}: {v['tier']} — {v['reason']}")
        for q in ir.unresolved_questions:
            print(f"  ! {q}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
