---
description: "Deeper re-assessment of a single flow/service/integration beyond the /analyze summary score"
---

# /feasibility-detail <name>

## Goal
Give the architect a step-by-step breakdown of one item's migration difficulty, beyond the
single score `/analyze` produces — for whichever source platform is connected.

## Source guide (load first)
Take the session's `source_type` (set by `/source-connect`; also the first line of `migration-output/_inventory/repo-inventory.md`), then load
**`.github/sources/<source_type>.md`** (`iib`, `webmethods` or `celigo`) before doing
anything else. It holds that platform's artifact model, construct→Boomi tables, scoring,
redesign guidance and placeholder rules. Never apply another platform's guide.

## Steps

1. Locate the item's source artifacts, per the connected `source_type`:
   - **IIB**: `.msgflow`, associated ESQL, JavaCompute, DFDL.
   - **webMethods**: the package's `flow.xml` for this service, any `java.frag`/Java source
     it invokes, associated `node.ndf`/document types.
   - **Celigo**: the flow's JSON, its export/import JSON, any JavaScript hooks it invokes,
     associated connections.

2. Re-run the relevant parser(s) for this item only:
   - IIB: `iib_msgflow_parser.py`, `iib_esql_parser.py`, `iib_javacompute_scanner.py`,
     `iib_dfdl_parser.py` (via `iib_ir_adapter.py`).
   - webMethods: `webmethods_parser.py` against just this package/service.
   - Celigo: `celigo_parser.py` against just this integration/flow.

3. Present a per-step breakdown: source construct → proposed Boomi target → any caveat,
   citing the conversion rule table in `copilot-instructions.md` for the relevant platform.

4. For any custom-logic construct (IIB JavaCompute, webMethods Java service, Celigo
   JavaScript hook), show the specific heuristic/signal that drove its classification (pure
   mapping / algorithm / external I/O / requires manual review) and quote the offending
   import/call/pattern if it pushed the tier to RED.

5. For any complex control-flow construct (IIB ESQL `FOR`/`WHILE`/`THROW`/`CALL`,
   webMethods `BRANCH`/`LOOP`/`REPEAT`/`SEQUENCE`/`EXIT`, Celigo router/branch), show the
   construct and its target Boomi shape.

6. Summarize with a recommendation: proceed as scored, split the item before migrating, or
   downgrade/upgrade the score with reasoning.

7. Offer to update `analysis-report.md` with this detail if the architect agrees with a
   score change.

## Notes
- Read-only against the source; writes nothing unless the architect asks to update the score.
