---
description: "Identify components and dependencies, create and push them in resolved order, then automatically validate the migration"
---

# /migrate <name>

## Goal
Turn an approved blueprint (`migration-output/<name>/MigrationPlan/blueprint.md`) into
native Boomi components — generated locally, pushed in dependency order so every
cross-reference uses a **real Boomi componentId**, then automatically validated — with no
user interaction required beyond the plan approval already given in `/migration-plan`,
except where the system genuinely cannot proceed without more information (see "When this
command asks the architect something" below).

Needs `BOOMI_TARGET_FOLDER` (or a folder resolved via `scripts/boomi_folder.py`) and working
credentials — run `python scripts/boomi_env_check.py --test-auth` first if unsure.

## Source guide (load first)
Take the session's `source_type` (set by `/source-connect`; also the first line of `migration-output/_inventory/repo-inventory.md`), then load
**`.github/sources/<source_type>.md`** (`iib`, `webmethods` or `celigo`) before doing
anything else. It holds that platform's artifact model, construct→Boomi tables, scoring,
redesign guidance and placeholder rules. Never apply another platform's guide.

## Rules (read first)
- **The approved plan is final.** `/migrate` never sends the architect back to
  `/migration-plan`, never re-asks plan questions, and never stops on a coverage gap.
  Source-coverage issues are reported as warnings only.
- **Unknown values** → `<PLACEHOLDER_*>` via `placeholder_registry.record(...)`.
- **Unknown functionality** (external/unresolved service, untranslatable Java/script, unknown
  subprocess, unreachable flow) → generate a **dummy process** (or stub connector) named
  after the source function: Start → clear "NOT IMPLEMENTED — replace" note/Message shape →
  Stop, with error handling, registered via
  `placeholder_registry.record(flow, <name>, "logic", "PROCESS_LOGIC"|"EXTERNAL_SERVICE"|"CONNECTOR", reason)`.
  Callers reference it with `{{component:<name>}}` like any other subprocess.
- **Every process has basic error handling** — `MAIN_*`, `Common_*` and dummy/placeholder
  processes alike (Try/Catch + exception handling per `copilot-instructions.md`).
- **Mappings:** one Map per input message; external calls for field transformations are made
  inside the map, as laid out in the plan.

## Steps

1. Confirm the blueprint was approved (`APPROVE PLAN` in session, or an approval marker in
   the blueprint file).

2. **Identify all required components and dependencies** from the blueprint's
   "Dependency declarations" section: build the full component list (processes,
   connections, profiles, maps, properties/cross-references) with a `depends_on` list for
   each — this is exactly the input `scripts/dependency_resolver.py` needs.

   **webMethods:** the component list comes from the approved blueprint's consolidation
   plan — one process per integration entry point (its folded-in flows built into that
   single process, as redesigned in the plan) plus the common subprocesses. Common subprocesses are generated and pushed
   FIRST; each main process lists them in `depends_on` and calls them via
   `{{component:<Common_Subprocess>}}`. Build each common subprocess once, never per caller.
   Never generate a separate Boomi process for a folded-in flow.

   Each integration's process is named `MAIN_<IntegrationName>` and contains all of its logic
   and mappings; only `Common_*` subprocesses are separate. Use the names in
   `MigrationPlan/coverage.json` (`components`). Do not re-run the plan gate here.

3. **Generate each component's XML locally**, in the same dependency order the resolver
   will later push them in (leaves — connections, profiles, maps — before the processes
   that reference them):
   - Any reference to another planned component's componentId is written as the literal
     token `{{component:<dependency-name>}}` — never a guessed or fabricated ID. See
     `copilot-instructions.md`'s "Dependency Token Convention".
   - Any configuration value the source didn't provide (a cross reference, process
     property, connection parameter, URL, host, username, password, API key, token, file
     path, queue/topic name, or other environment-specific value) is filled via
     `scripts/placeholder_registry.py`'s `record(...)` — never hand-written inline — so it's
     tracked for the validation report automatically. Do not stop to ask the architect for
     each one; only ask if a value is genuinely required to create the component at all
     (e.g. a component type field with no valid default).
   - Every generated Boomi process includes the standard error-handling pattern from
     `copilot-instructions.md`'s "Basic Error Handling for Every Process" section.
   - Every listener/API process is generated per "Listener Process Architecture" (thin
     listener + Passthrough-Start subprocess) and "Audit Framework for Listener/API
     Processes" (isolated, replaceable audit branches) — mark the process's registry entry
     with `is_listener=true` metadata so `migration_validator.py` checks for the audit
     branch marker.
   - Outbound REST/HTTP calls use the HTTP Client vs REST Client selection rule from
     `copilot-instructions.md`'s "Boomi Connector Selection".
   - API processes get an API Service Component with the advance-section incoming headers
     and RESTful resource paths per "Boomi API Processes".
   - Write each file to the correct subfolder per `boomi_common.COMPONENT_TYPE_SUBFOLDER`
     (`processes/`, `connections/`, `profiles/`, `maps/`, `properties/`), then register it:
     `component_registry.register_generated(flow_name, component_name, local_file,
     component_type=..., depends_on=[...])`.

4. Validate every generated component's shape/type names against `references/` before
   registering it as ready to push — flag anything unrecognized and leave it out of this
   run's push batch rather than pushing something that would fail platform validation.

5. **Resolve dependencies and push, in one call:**
   ```
   python scripts/dependency_resolver.py --flow-name <name> --folder <folder-id>
   ```
   This topologically sorts all pending components, and for each one in order: substitutes
   any `{{component:X}}` tokens with X's already-resolved componentId, pushes it (create or
   update, reusing an existing componentId from a prior run automatically), and only then
   moves on to components that depend on it. If it reports `blocked` components (a cycle or
   a reference to something not in this run's component list), stop and report — that's a
   blueprint problem to fix in `/migration-plan`, not something to guess past.

6. **Retrieve/verify existing components when referenced.** If a dependency is a component
   from a *previous* migration run (already pushed, componentId already in the registry),
   the resolver reuses that componentId directly — it does not re-push or duplicate it. If
   the blueprint references a component this run doesn't know about at all (e.g. a shared
   connection from another flow's output), pull it explicitly first:
   ```
   python scripts/boomi_pull.py --verify --component <known-id>
   ```
   and only proceed once its existence is confirmed.

7. **Continue until every planned component is created** — this command does not stop
   after one component to ask for confirmation; it drives the full dependency graph to
   completion (or to a reported blocked/failed state) in one pass.

8. **Automatically validate** — no separate command needed:
   ```
   python scripts/migration_validator.py --flow-name <name>
   ```
   The report also has a "Source Coverage" section (report-only: notes, never a failure, never
   a trigger to re-plan). It checks component completeness, reference resolution, and process-level structure
   (error handling marker present, audit branch marker present for listener/API processes),
   and folds in every placeholder recorded in step 3.

9. Print the validation report exactly as `migration_validator.render_report()` produces it,
   followed by `placeholder_registry.report_section()` if any placeholders were used.

10. Write the full generation + push + validation summary to
    `migration-output/<name>/MigrationPlan/generation-summary.md`, including
    `component_registry.summary_table(name)`.

11. Show a "what next?" menu:
    - If the report status is `PASSED WITH WARNINGS` or `FAILED`: point at the specific
      missing/broken/warned items, and suggest `/push` to retry anything not yet resolved.
    - If `PASSED` cleanly: `/document`, `/unittest`.

## When this command asks the architect something

Essentially never. Missing values are placeholders and unknown functions are dummy
processes. The only exception is a technical blocker no placeholder can cover (e.g. Boomi
credentials in `.env` are absent), in which case report it and stop — do not ask plan-level
questions or route back to `/migration-plan`.

## Notes
- Any IR step classified RED and not explicitly downgraded in `/feasibility-detail` is
  generated as a stub with a `TODO: architect to implement` marker — still registered,
  pushed, and validated like everything else so it's visible in Boomi for follow-up.
- `/migrate` pushes automatically as part of this pipeline — that's what makes real
  componentIds available for cross-referencing. `/push` is for the separate, ad-hoc case
  (something failed here, or was hand-edited afterward via `/pull-component`/`/mapping`).
- Never deploys — deployment is `/deploy`, a separate, explicitly gated step.
