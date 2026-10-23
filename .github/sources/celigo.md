<!-- Source-specific guide. Loaded by the prompts when source_type == "celigo".
     Edit this file freely: it affects ONLY Celigo migrations. Cross-source rules live in
     ../copilot-instructions.md. -->

# Celigo → Boomi — Source Guide

## Celigo Source Artifact Model

A Celigo integration export (see `celigo-source/README.md`) is a directory of JSON
resources: `integration.json` (container), `flows/*.json` (execution mode,
schedule/webhook, source export, imports, routers/branches), `exports/*.json` (connection
ref, source object, filters, paging, delta logic), `imports/*.json` (connection ref,
destination object, operation, mappings, lookups, batching), `connections/*.json`
(sanitized — connector type, endpoint, auth method), `scripts/*.js` (JavaScript hooks).
Parsed by `scripts/celigo_parser.py`.

### Celigo construct → Boomi target

| Celigo Construct | Boomi Target Pattern | Migration Notes |
|---|---|---|
| Integration | Folder / solution grouping | Preserve business-domain grouping and ownership metadata |
| Flow | Boomi Process | Translate trigger, sequence and branches into explicit orchestration |
| Export | Source Connector + Operation | Retain query, delta, paging, batching and listener semantics |
| Import | Destination Connector + Operation | Retain insert/update/upsert/delete behavior and response handling |
| Mapping | Boomi Map | Preserve defaults, expressions, lookups, conditional maps and cardinality |
| Router / branch | Decision or Route | Validate first-match versus multi-route behavior |
| Lookup | Cross Reference, Cache, connector lookup or subprocess | Choose based on size, volatility and transaction semantics |
| JavaScript hook | Map function, Data Process script, Decision or subprocess | Prefer native shapes when practical; script only where justified — never auto-translate arbitrary JS |
| Connection | Boomi Connection with Environment Extensions | Never migrate secret values as source code — use a placeholder (see "Placeholder Strategy") |
| Webhook / API | Web Services Server, API Service or listener process | Carry contract, authentication and error response requirements |
| Schedule | Boomi process schedule | Reconcile timezone, frequency, overlap and catch-up behavior |
| Error retry | Try/Catch, Exception shape, retry subprocess and alerting | Prevent duplicate writes and preserve idempotency |

**Risk hotspot**: JavaScript hooks, distributed configuration, hidden connection settings,
complex mappings, paging/delta logic, and operational retry behavior require focused
review. Treat a missing referenced export/import/connection as a blocker, not an
assumption — `scripts/celigo_parser.py` records these as `unresolved_questions`, never
invents them.

### Celigo Complexity Scoring (six dimensions)

Unlike IIB's node/artifact-specific rubric, webMethods and Celigo are scored across the six
dimensions in `scripts/common_ir.COMPLEXITY_DIMENSIONS`, per the mapping document section
4.3. An item's overall tier is the **worst** dimension tier:

| Dimension | Green | Amber | Red |
|---|---|---|---|
| Orchestration | Linear flow with standard shapes | Several branches, loops or subprocesses | Dynamic routing, recursion or complex state |
| Transformation | Direct mapping and standard functions | Lookups, conditional mappings or moderate scripts | Large scripts, opaque rules or many-to-many structures |
| Connectivity | Standard Boomi connector | Custom endpoint behavior or advanced adapter configuration | Unsupported/proprietary protocol or custom library |
| Transactions | Independent operations | Multi-step retry/idempotency requirements | Distributed transaction or complex compensation |
| Artifacts | Complete and consistent | Minor missing samples or documentation | Missing code, contracts, dependencies or configuration |
| Testing | Reliable samples and expected outputs | Partial scenarios | No baseline or inaccessible dependencies |

## Main process rule (MAIN_) and source-coverage check

- Every integration gets **one main process named `MAIN_<IntegrationName>`**. It holds all of
  that integration's logic and mappings, and calls common subprocesses only for functionality
  shared with other integrations (named `Common_<name>`, built once, declared as shared
  dependencies). For listener/API integrations the thin listener wraps `MAIN_<Name>` as its
  Passthrough-Start subprocess, so `MAIN_<Name>` still holds the business logic.
- After the redesign, **verify nothing in the source was missed**: `/migration-plan` fills
  `MigrationPlan/coverage.json` (every source step, mapping, connection, data contract —
  and every flow service for webMethods — mapped to a Boomi component/shape, or marked
  merged / native / placeholder / dropped **with a reason**). Run
  `python scripts/coverage_verifier.py check --flow-name <name>`; it must PASS before
  `APPROVE PLAN` is requested, and is re-checked (`--stage built`) by `/migrate` and the
  validation report.

## Mapping rule: one Map per input message

Where the source performs several field transformations, some through external calls
(lookups, service calls, functions), design **one Boomi Map per input message**, with the
external calls made inside the map per field (map functions / connector lookups) rather than
a chain of separate steps. Verify feasibility during `/migration-plan`; fall back to
separate maps only when a call changes the document structure, and record why.

## Error handling on every process

Every process — `MAIN_*`, `Common_*` and dummy/placeholder processes — includes the basic
error handling pattern (Try/Catch + exception handling). No exceptions.

## Redesign vs. as-is (Celigo)

The goal is a **well-designed native Boomi integration**, not a copy of Celigo's
export/import/flow structure. In `/migration-plan`, redesign from Boomi's perspective where
it gives a better solution (e.g. merge export + import hooks into Maps, replace JS hooks with
Boomi shapes or scripts), and state each redesign and why in the blueprint for architect
review. Preserve business behavior.

## Missing components and values → placeholders

Anything the Celigo source does not provide or that cannot be resolved (external/unknown
services, missing connections, endpoints, credentials, mappings targets, queue names,
etc.) must be created as a **placeholder** — a component stub or a `<PLACEHOLDER_*>`
value — recorded through `scripts/placeholder_registry.py`. Never block, never guess, never
fabricate. Placeholders appear in the validation report automatically.
