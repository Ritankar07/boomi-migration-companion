---
description: "Generate the full migration blueprint for selected flows/services/integrations; requires APPROVE PLAN"
---

# /migration-plan

## Goal
Turn each selected item's `IntegrationIR` (from `/analyze`, regardless of source platform)
into a human-readable migration blueprint — the direct input to `/migrate` — and get
explicit architect sign-off before any Boomi component is generated. Renamed from the
original `/plan`; now source-agnostic, with per-platform behavior in `.github/sources/`.

## Source guide (load first)
Take the session's `source_type` (set by `/source-connect`; also the first line of `migration-output/_inventory/repo-inventory.md`), then load
**`.github/sources/<source_type>.md`** (`iib`, `webmethods` or `celigo`) before doing
anything else. It holds that platform's artifact model, construct→Boomi tables, scoring,
redesign guidance and placeholder rules. Never apply another platform's guide.

## Steps

1. Read `migration-output/_inventory/selected-flows.md`.

2. **Redesign from the Boomi perspective, where it helps.** The plan is NOT a one-for-one
   copy of the source. Analyze the source structure first, then design the best native Boomi
   solution; state every redesign (what changed and why) in the blueprint so the architect
   can accept or reject it at `APPROVE PLAN`. Business behavior is preserved; source
   structure is not sacred. Source-specific redesign guidance is in the source guide.
   - **webMethods:** read the IR `consolidation` block
     (`python scripts/webmethods_parser.py <pkg> --json`) as the *proposed* grouping:
     **one Boomi process per integration entry point** (all single-use callee flows folded
     in, however many) plus **common subprocesses** for flows shared by 2+ integrations,
     called from the main processes and declared as shared dependencies. Show the
     architect a consolidation table (Integration | Folded flows | Common subprocesses) and
     a Common-subprocess table (Subprocess | Used by). Adjust the grouping if a better
     Boomi design exists, and say so. If entry points look wrong, re-run with `--entry`.
   - **Missing components or values** (external services, unknown connections, endpoints,
     credentials, recursion targets, etc.): plan a **placeholder** component or
     `<PLACEHOLDER_*>` value (tracked via `placeholder_registry.py`) — never block, never
     guess.

3a. **Resolve every gap now.** Read `MigrationPlan/gap-report.md`. Each gap is settled in the
   plan: a `<PLACEHOLDER_*>` value, a placeholder connection, or a **dummy process** for
   unknown functionality (disposition `placeholder`, with the reason). The plan is final once
   approved — `/migrate` must never have to come back with questions or send the architect
   back here. Ask the architect now (one batch, via AskUserQuestion) only for gaps that change
   the design; default everything else.

3b. **One mapping per input message.** Where the source applies several transformations,
   some via external calls (lookups, services, functions), plan a **single Boomi Map** per
   input message, with the external calls made inside the map (map functions/connector
   lookups per field) instead of a chain of separate steps/maps. Check feasibility; if a
   single map isn't possible (e.g. a call changes the document structure), keep separate
   maps and state why in the blueprint.

3. **Main process + coverage matrix.** Design each integration as ONE process named
   `MAIN_<IntegrationName>` containing all its logic and mappings; only functionality shared
   across integrations becomes a `Common_<name>` subprocess. Then open
   `MigrationPlan/coverage.json` (created by `/analyze`; re-run
   `coverage_verifier.py init --flow-name <name>` if absent — it preserves entries already
   filled) and, for EVERY source item, set `disposition` (mapped / merged / native /
   placeholder / dropped), `boomi_component` and `boomi_shape`, plus a `reason` for anything
   not a straight 1:1 mapping. List all planned components in `components` and the main
   process(es) in `main_processes`.
   Run `python scripts/coverage_verifier.py check --flow-name <name>`. If it reports
   missed/unmapped/unexplained items, fix the design or matrix and re-run — do not present
   the plan until it PASSES. Include the matrix as a "Source Coverage" table in the blueprint.

4. For each selected item, produce a blueprint containing:
   - **Overview** — purpose (inferred from naming/trigger), input/output shape, source
     platform.
   - **Component-by-component mapping** — each IR step → proposed Boomi shape/component,
     per the conversion tables in `copilot-instructions.md` for the relevant source
     platform, in execution order.
   - **Transformation logic translation** — each IR mapping/step rewritten as pseudocode for
     its target Boomi construct (Map function, Decision condition, Groovy snippet, etc.).
   - **Connector selection** — for every outbound REST/HTTP call, apply the HTTP Client vs
     REST Client preference rule from `copilot-instructions.md` ("Boomi Connector
     Selection") and state which was chosen and why.
   - **Custom-logic translation** — for JavaCompute/Java services/JavaScript hooks
     classified as pure mapping, the field-mapping table; for algorithm-class logic, target
     pseudocode; for anything requiring external I/O or manual review, an explicit "requires
     architect authoring" callout — never silently generated.
   - **Profile/contract translation** — proposed Boomi Profile structure for every IR data
     contract.
   - **Error handling plan** — per `copilot-instructions.md`'s "Basic Error Handling"
     section, confirm the established project pattern (Try/Catch + exception subprocess)
     will be applied; flag if this item needs something beyond the standard pattern.
   - **Listener/API architecture plan** — if this item is a listener/API process (HTTP,
     REST, SOAP, webhook start), plan the required structure per
     `copilot-instructions.md`'s "Listener Process Architecture": a thin listener process
     invoking a Passthrough-Start subprocess that holds the real business logic, so the
     subprocess can run independently in Boomi Test Mode.
   - **Audit branch plan** — for the same listener/API items, plan the isolated
     audit-incoming / audit-outgoing branches per "Audit Framework for Listener/API
     Processes", explicitly noting they're built as a replaceable, loosely-coupled unit
     (not wired into the business-logic subprocess itself).
   - **API process specifics** — if this item is an API process, plan for an API Service
     Component, the advance-section incoming headers to declare, and the RESTful resource
     path structure, per `copilot-instructions.md`'s "Boomi API Processes" section.
   - **Placeholder plan** — list every configuration value (Cross Reference, Process
     Property, connection parameter, URL/host/username/password/API key/token/file
     path/queue name, or other environment-specific value) that the source doesn't provide
     an actual value for, and the placeholder kind (`scripts/placeholder_registry.py`'s
     `PLACEHOLDER_KINDS`) that will be used — never silently invented at generation time
     without appearing here first.
   - **Dependency declarations** — which other planned components this one will reference
     by componentId (feeds `/migrate`'s dependency resolution directly).
   - **Open questions** — anything the parser/IR couldn't resolve confidently; per
     "Important Operating Principles", never guessed at.

5. Present all blueprints together, then ask the architect to review.

6. Require the architect's next message to contain the literal phrase **`APPROVE PLAN`**
   before proceeding. Partial approval (approve some, hold others) is allowed — track
   per-item approval state.

7. Write approved blueprints to `migration-output/<name>/MigrationPlan/blueprint.md`, one
   per item, using `templates/blueprint-template.md` as the structure.

8. Prompt: "Run `/migrate` to generate and push Boomi components for the approved
   blueprint(s)."

## Notes
- No AtomSphere API calls happen in this command — blueprint generation is entirely local.
- This is the one command in the pipeline that most benefits from architect attention: once
  `APPROVE PLAN` is given, `/migrate` proceeds automatically end-to-end per "Prefer
  automation" — get the plan right here rather than expecting to redirect mid-migration.
