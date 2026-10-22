"""
iib_ir_adapter.py — wraps the EXISTING IIB parsers (iib_msgflow_parser, iib_esql_parser,
iib_javacompute_scanner, iib_dfdl_parser, iib_scorer) into a common_ir.IntegrationIR, so
IIB participates in the same unified /analyze -> /migration-plan -> /migrate pipeline as
webMethods and Celigo.

This file does NOT change any of the four existing IIB parsers or iib_scorer.py — per the
review against the mapping document, the existing GREEN/AMBER/RED per-artifact scoring in
iib_scorer.py already matches the mapping doc's IIB section (13.4/13.6) closely enough that
it's kept as the authoritative IIB-specific scorer; this adapter only re-expresses its
output as an IntegrationIR for the parts of the pipeline (blueprint, dependency resolution,
validation) that are now source-agnostic.

Usage:
    from iib_ir_adapter import build_ir
    ir = build_ir(flow_name, msgflow_path, esql_paths, java_paths, dfdl_paths)
"""

from __future__ import annotations

from pathlib import Path

import common_ir as ir_mod
import iib_dfdl_parser
import iib_esql_parser
import iib_javacompute_scanner
import iib_msgflow_parser
import iib_scorer

# IIB node/ESQL/Java tier -> which of the six common dimensions it best represents, for the
# cross-source rollup view (analysis-report.md's combined table). The per-artifact IIB
# scoring itself still comes from iib_scorer.py, unchanged.
NODE_TYPE_DIMENSION = {
    "Compute": "transformation",
    "Filter": "orchestration",
    "RouteToLabel": "orchestration",
    "JavaCompute": "transformation",
    "Collector": "orchestration",
    "Aggregate": "orchestration",
    "Database": "connectivity",
    "MQInput": "connectivity",
    "MQOutput": "connectivity",
    "HTTPInput": "connectivity",
    "HTTPRequest": "connectivity",
    "SOAPInput": "connectivity",
    "SOAPRequest": "connectivity",
    "TryCatch": "transactions",
    "SubFlow": "orchestration",
}


def build_ir(
    flow_name: str,
    msgflow_path: Path | None,
    esql_paths: list[Path],
    java_paths: list[Path],
    dfdl_paths: list[Path],
) -> ir_mod.IntegrationIR:
    ir = ir_mod.IntegrationIR(source_platform="iib", source_id=flow_name, business_name=flow_name)

    msgflow_dict = None
    if msgflow_path and msgflow_path.exists():
        graph = iib_msgflow_parser.parse_msgflow(msgflow_path)
        msgflow_dict = iib_msgflow_parser.graph_to_dict(graph)
        for node in graph.nodes:
            ir.steps.append(
                ir_mod.Step(
                    id=node.node_id,
                    type=node.canonical_type,
                    config={"boomi_shape": node.boomi_shape, "tier": node.tier},
                    source_locator=f"{msgflow_path.name}#{node.name}",
                )
            )
            ir_mod.merge_traceability(ir, source_ref=f"{msgflow_path.name}#{node.name}", ir_ref=node.node_id)
            dim = NODE_TYPE_DIMENSION.get(node.canonical_type)
            if dim:
                existing = ir.complexity.dimensions.get(dim)
                if not existing or ir_mod.TIER_RANK[node.tier] > ir_mod.TIER_RANK[existing["tier"]]:
                    ir_mod.score_dimension(ir, dim, node.tier, f"node {node.name} ({node.canonical_type})")

    esql_modules = []
    for p in esql_paths:
        if not p.exists():
            continue
        mods = iib_esql_parser.parse_esql(p)
        esql_modules.extend(iib_esql_parser.modules_to_dict(mods))
        for mod in mods:
            for category, count in mod.statement_counts.items():
                if count:
                    ir.mappings.append(
                        ir_mod.Mapping(source=f"{mod.module_name}.{category}", target="(pending /migration-plan)")
                    )

    java_assessments = []
    for p in java_paths:
        if not p.exists():
            continue
        assessment = iib_javacompute_scanner.scan_java(p)
        java_assessments.append(
            {
                "class_name": assessment.class_name,
                "source_file": assessment.source_file,
                "tier": assessment.tier,
                "rationale": assessment.rationale,
            }
        )
        existing = ir.complexity.dimensions.get("transformation")
        if not existing or ir_mod.TIER_RANK[assessment.tier] > ir_mod.TIER_RANK[existing["tier"]]:
            ir_mod.score_dimension(ir, "transformation", assessment.tier, "; ".join(assessment.rationale))

    dfdl_assessments = []
    for p in dfdl_paths:
        if not p.exists():
            continue
        assessment = iib_dfdl_parser.parse_dfdl(p)
        dfdl_assessments.append(
            {
                "schema_name": assessment.schema_name,
                "tier": assessment.tier,
                "rationale": assessment.rationale,
            }
        )
        for f in assessment.fields:
            ir.contracts.append(
                ir_mod.DataContract(name=f.name, format="flat", schema_ref=assessment.schema_name)
            )
        existing = ir.complexity.dimensions.get("artifacts")
        if not existing or ir_mod.TIER_RANK[assessment.tier] > ir_mod.TIER_RANK[existing["tier"]]:
            ir_mod.score_dimension(ir, "artifacts", assessment.tier, "; ".join(assessment.rationale))

    # Authoritative IIB tier still comes from the existing, unmodified iib_scorer.py.
    flow_score = iib_scorer.score_flow(flow_name, msgflow_dict, esql_modules, java_assessments, dfdl_assessments)
    ir.complexity.tier = flow_score.tier
    ir.unresolved_questions = flow_score.worst_reasons(limit=20)

    return ir
