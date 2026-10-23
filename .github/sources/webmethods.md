<!-- Source-specific guide. Loaded by the prompts when source_type == "webmethods".
     Edit this file freely: it affects ONLY webMethods migrations. Cross-source rules live in
     ../copilot-instructions.md. -->

# webMethods → Boomi — Source Guide

## webMethods Source Artifact Model

A webMethods Integration Server package (see `webmethods-source/README.md`) is a directory:
`manifest.v3` (identity/dependencies/startup/shutdown), `ns/<namespace>/node.ndf`+`node.idf`
(element metadata/signatures), `ns/<namespace>/flow.xml` (FLOW service steps), `java.frag` +
`code/source` (Java services), IS document types/WSDL/XSD/DTD, adapter/messaging/security
config. Parsed by `scripts/webmethods_parser.py`.

### webMethods construct → Boomi target

| webMethods Construct | Boomi Target Pattern | Migration Notes |
|---|---|---|
| Package / namespace | Folder hierarchy and component naming | Retain traceable source identifiers |
| FLOW service | Boomi Process or subprocess | Preserve pipeline, order, branching and invocation boundaries |
| `MAP` step | Boomi Map / Set Properties | Separate document transformation from process metadata |
| `INVOKE` | Process Call or connector operation | Resolve service dependency and transaction context |
| `BRANCH` | Decision or Route | Preserve switch, evaluate-label and default behavior |
| `LOOP` / `REPEAT` | Document flow, Map looping, Flow Control or process loop | Confirm collection scope and termination conditions |
| `SEQUENCE` with `EXIT` behavior | Try/Catch and controlled process paths | Rebuild failure and completion semantics explicitly |
| Java service | Native shapes, map functions, script or custom connector | Port core algorithm, not webMethods pipeline APIs |
| IS document type | XML/JSON/flat-file Profile | Preserve references, cardinality and constraints |
| Adapter service | Boomi Connector Operation | Review SQL, transactions, batching and stored procedures |
| JMS trigger / messaging trigger | Listener process and messaging connector | Validate acknowledgement, ordering and redelivery |
| Web service descriptor | Boomi API/service process and profiles | Preserve WSDL/OpenAPI and fault contracts |
| ACL | Boomi access and API security model | Map intent, not product-specific role names |
| Scheduler | Boomi process schedule | Verify timezone and concurrency |

### Flow consolidation (one process per integration)

A webMethods integration is usually a main flow that calls many other flow services. Boomi
gets one process per integration, designed from Boomi's perspective:

- `webmethods_parser.py` builds a call graph over every flow service and records a
  **proposed** grouping in the IR `consolidation` block (starting point, not a mandate).
- **Entry points** = flows no other flow calls, plus manifest startup services
  (override with `--entry`). Each becomes **one Boomi process**.
- Flows reachable from only one entry point are **folded into that process** (20 callee
  flows → still one process), redesigned where Boomi offers a better structure.
- Flows used by **2+ integrations** become **common subprocesses**, built once, called via
  Process Call, declared as shared dependencies (`{{component:Common_<name>}}`).
- Build order: common subprocesses first, then integration processes.
- Recursive flows, cycles with no entry point and `INVOKE`s of services outside the package
  get **placeholder** subprocesses/values and an open-question note.
- Traceability: every source flow maps to its Boomi process/subprocess
  (`service_to_component`).

**Risk hotspot**: Java services, dynamic service invocation, shared pipeline state,
transactions, custom adapters, proprietary JARs, and Trading Networks/B2B assets usually
need manual architecture decisions and focused regression tests — flag RED, per
`scripts/webmethods_parser.py`'s Java-service handling.

### webMethods Complexity Scoring (six dimensions)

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

## Redesign vs. as-is (webMethods)

The goal is a **well-designed native Boomi integration**, not a one-for-one copy of the flow
services. `/migration-plan` analyzes the package structure and then designs from Boomi's
perspective: redesign where it gives a better Boomi solution, and state each redesign (and
why) in the blueprint for architect review. Business behavior is preserved; webMethods
structure is not sacred.


## Missing components and values → placeholders

Anything the webMethods source does not provide or that cannot be resolved (external/unknown
services, missing connections, endpoints, credentials, mappings targets, queue names,
etc.) must be created as a **placeholder** — a component stub or a `<PLACEHOLDER_*>`
value — recorded through `scripts/placeholder_registry.py`. Never block, never guess, never
fabricate. Placeholders appear in the validation report automatically.
