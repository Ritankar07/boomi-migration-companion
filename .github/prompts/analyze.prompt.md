---
description: "Parse all source artifacts for the connected platform and score GREEN/AMBER/RED via the common IR"
---

# /analyze

## Goal
Run the full parsing + scoring pipeline over everything found by `/source-connect`, for
whichever platform was selected (IIB, webMethods, or Celigo), building a
`common_ir.IntegrationIR` per flow/service/integration either way, and present a single
scored inventory the architect can act on with `/select-flows`.

## Source guide (load first)
Take the session's `source_type` (set by `/source-connect`; also the first line of `migration-output/_inventory/repo-inventory.md`), then load
**`.github/sources/<source_type>.md`** (`iib`, `webmethods` or `celigo`) before doing
anything else. It holds that platform's artifact model, construct→Boomi tables, scoring,
redesign guidance and placeholder rules. Never apply another platform's guide.

## Steps

1. If no inventory exists yet, run the equivalent of `/source-connect` first.

2. Dispatch on the session's `source_type`:

   **IIB** (`source_type == "iib"`) — unchanged from the original implementation, reviewed
   against `references/migration-mapping/celigo-webmethods-iib-mapping.md` section 13 and
   found to already match closely; only wrapped, not rewritten:
   - `scripts/iib_msgflow_parser.py` → node/connection graph.
   - `scripts/iib_esql_parser.py` → ESQL statement categories per module.
   - `scripts/iib_javacompute_scanner.py` → Java class classification.
   - `scripts/iib_dfdl_parser.py` → DFDL structure/nesting.
   - `scripts/iib_scorer.py` → the authoritative GREEN/AMBER/RED tier (unchanged).
   - `scripts/iib_ir_adapter.py` → wraps all of the above into an `IntegrationIR` for the
     rest of the (now source-agnostic) pipeline.

   **webMethods** (`source_type == "webmethods"`) — `scripts/webmethods_parser.py` parses
   each package directory: `manifest.v3` for dependencies, `flow.xml` for FLOW steps
   (MAP/INVOKE/BRANCH/LOOP/REPEAT/SEQUENCE/EXIT), `java.frag` presence for Java services
   requiring manual review, `node.ndf` for document-type contracts. Returns an
   `IntegrationIR` directly, scored across the six complexity dimensions (orchestration,
   transformation, connectivity, transactions, artifacts, testing) per
   `scripts/common_ir.py`.

   **Celigo** (`source_type == "celigo"`) — `scripts/celigo_parser.py` parses
   `integration.json`, `flows/*.json`, `exports/*.json`, `imports/*.json`,
   `connections/*.json`, and `scripts/*.js`: exports/imports become extract/load steps,
   routers become decision steps, import mapping fields become IR mappings, JavaScript
   hooks are flagged for manual review (never auto-translated) and scanned for complexity
   signals. Also returns an `IntegrationIR`, same six-dimension scoring.

3. Roll each IR's `complexity.tier` up to a single flow/service/integration-level
   GREEN/AMBER/RED, with the specific dimension(s) and reason(s) that drove it — never just
   the color.

4. Present a table, with columns adapted to the source type but the same spirit as the
   original IIB table:
   - IIB: **Flow | Nodes | ESQL modules | JavaCompute classes | DFDL schemas | Score | Why**
   - webMethods: **Package/Service | FLOW steps | Java services | Document types | Score | Why**
   - Celigo: **Integration/Flow | Steps | JS hooks | Connections | Score | Why**

5. Write the full report to `migration-output/_inventory/analysis-report.md`, including the
   per-artifact/per-dimension detail behind each score, and the source platform used.

6. Prompt: "Run `/select-flows` to choose which to migrate now, or `/feasibility-detail
   <name>` for a deeper look at one first."

## Thorough analysis and gap discovery (all questions are settled HERE, not later)
Analysis is the only place unknowns are discovered. Go through the source completely —
every flow/subflow/service, ESQL/Java/JS body, call, mapping, connection, contract and
schedule/trigger — and list every gap: calls to services/adapters not in the source, missing
connection details, Java/script logic that can't be auto-translated, unreachable or recursive
flows, missing schemas or samples. Then run
`python scripts/coverage_verifier.py gaps --flow-name <name>` to write
`MigrationPlan/gap-report.md`, where each gap gets a default resolution (placeholder value,
placeholder connection, or dummy process). Ask the architect only about gaps that genuinely
change the design (at `/select-flows` / `/migration-plan`); everything else resolves to a
placeholder by default. Present the gap list in the inventory output.

## Persist the IR
For every analyzed item save its IR to `migration-output/<name>/MigrationPlan/source-ir.json`
(webMethods/Celigo: pipe the parser's `--json` output to a file and run
`python scripts/coverage_verifier.py init --flow-name <name> --ir-json <file>`; IIB: call
`iib_ir_adapter.build_ir(...)` and `coverage_verifier.init_coverage(name, ir)`). This is the
source baseline `/migration-plan` and `/migrate` verify against.

## Notes
- This command never generates Boomi components — analysis only.
- IIB subflows: recursively analyze and roll the worst score up into the parent flow's
  score (subflow itself still listed separately) — unchanged behavior.
- webMethods: the inventory unit is the **integration** (entry-point flow), not each flow
  service. `webmethods_parser.py` builds a call graph over all flow services and writes the
  result to the IR's `consolidation` block: entry points (flows nothing else in the package
  calls, plus manifest startup services; override with `--entry <service>`), flows inlined
  into each integration, and common flows used by 2+ integrations. List one row per
  integration (columns: **Integration | Source flows folded in | Common subprocesses called |
  Score | Why**) and list the common subprocesses in a separate table (**Common flow | Used
  by**). Never list the 20 callee flows as 20 top-level items. Surface recursive/orphan
  cycles and external (non-package) INVOKEs from `unresolved_questions`.
- Celigo: a flow's export/imports are analyzed as part of that flow, not listed separately,
  consistent with "Export parser"/"Import parser" being sub-parsers of the Flow parser per
  the mapping doc's Celigo parser table.
