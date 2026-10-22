# Multi-Source-to-Boomi Migration Workspace

### GitHub Copilot + Boomi AtomSphere — IBM IIB/ACE, webMethods, and Celigo Migration & Modernization

> AI-assisted workflow for migrating three source platforms — IBM Integration Bus / App
> Connect Enterprise, IBM webMethods, and Celigo integrator.io — into native Boomi
> AtomSphere components, through a **single unified migration framework**: one common
> Intermediate Representation, one dependency-resolved generation/push pipeline, one
> automatic validation phase, with source-specific parsing as the only thing that differs
> per platform. Built entirely on GitHub Copilot's own customization features — prompt
> files (`.github/prompts/`) for slash commands and custom instructions
> (`.github/copilot-instructions.md`) for the shared knowledge base — plus the standalone
> Boomi Companion Agent Skill for platform knowledge. No Claude Code or Claude plugin
> system required anywhere in this workspace.
> Sibling workspace to [`aina-services-interop-boomi-companion`](https://github.com/Ritankar07/aina-services-interop-boomi-companion)
> (Java/.NET/Python → Boomi). Built for LTM (Arch Insurance) Interop Team / Center for Enablement.

---

## Core Migration Concept

This started as an IIB-only accelerator and has been extended into a genuine multi-source
framework rather than three separate scripts. Each platform has its own source folder and
parser, but everything downstream — blueprint generation, dependency-resolved component
creation, push, and automatic validation — is shared:

```
                    Migration Framework
                           |
          +----------------+----------------+
          |                |                |
        IIB Adapter    webMethods Parser  Celigo Parser
          |                |                |
          v                v                v
   (wraps existing)   flow.xml/manifest  JSON resources
          |                |                |
          +----------------+----------------+
                           |
              Common Intermediate Representation
                    (scripts/common_ir.py)
                           |
              /migration-plan -> /migrate -> validate
```

There is no separate source repository for any platform — you drop artifacts into a
subfolder under that platform's own folder inside this repo, then point `/source-connect`
at it:

| Platform | Source folder | Source artifacts |
|---|---|---|
| IBM IIB / ACE | [`iib-source/`](iib-source/) | `.msgflow`, `.esql`, JavaCompute `.java`, DFDL `.xsd` |
| IBM webMethods | [`webmethods-source/`](webmethods-source/) | `manifest.v3`, `flow.xml`, `node.ndf`/`node.idf`, `java.frag` |
| Celigo integrator.io | [`celigo-source/`](celigo-source/) | `integration.json`, `flows/exports/imports/*.json`, `scripts/*.js` |

The authoritative mapping specification for all three platforms is vendored at
[`references/migration-mapping/celigo-webmethods-iib-mapping.md`](references/migration-mapping/celigo-webmethods-iib-mapping.md) —
`.github/copilot-instructions.md`'s conversion tables are a working summary of it.

---

## Three-Pillar Architecture

**1. GitHub Copilot (AI Engine)** — custom slash commands (`.github/prompts/*.prompt.md`)
drive parsing, blueprint generation, and architect-facing summaries; `.github/copilot-instructions.md`
is auto-loaded into every chat so generated components match platform conventions across
all three source platforms.

**2. Official Boomi Skill (Knowledge Base)** — uses the standalone
[`boomi-integration`](https://github.com/OfficialBoomi/boomi-integration) Agent Skill (the
GitHub Copilot-compatible form of Boomi Companion — see "Official Boomi Companion" below)
for component definitions and platform-approved structures. `references/` is a synced local
copy of this skill's reference material, so validation works even without installing the
skill itself.

**3. Python Automation (Platform Integration)** — `scripts/` contains the source-side
parsers (`iib_ir_adapter.py`, `webmethods_parser.py`, `celigo_parser.py`), the common IR
(`common_ir.py`), the dependency-resolved push pipeline (`dependency_resolver.py`), the
automatic validator (`migration_validator.py`), the placeholder tracker
(`placeholder_registry.py`), and the AtomSphere API automation (`boomi_*.py`).

---

## Enterprise Governance & Control

- **Human gates** — nothing is auto-promoted. Explicit typed approvals (`YES MIGRATE`,
  `APPROVE PLAN`) are required before blueprint generation and before component generation
  begins. Once approved, `/migrate` runs end-to-end automatically — it does not stop to ask
  for confirmation after every component (see "Important Operating Principles").
- **Full audit trail** — every run writes a scored analysis report, migration plan,
  generated components, dependency-resolution log, and an automatic post-migration
  validation report to `migration-output/`, versionable in Git.
- **Credential security** — credentials live only in a gitignored `.env`; nothing is
  embedded in generated components; missing source configuration becomes a tracked,
  unmistakable placeholder (`<PLACEHOLDER_...>`) rather than a fabricated real-looking
  value or a blocked migration.
- **Platform-spec compliance** — generated components are checked against official Boomi
  reference materials before any push.
- **Self-correcting automation** — if a script under `scripts/` fails, Copilot diagnoses and
  fixes the script itself (never credentials, gates, scoring rules, or validation logic —
  see `.github/copilot-instructions.md`), logs the fix to `.activity-log/script-fixes.md`,
  and retries, rather than just reporting the failure back.

---

## Migration Journey

| Step | Command | What happens |
|---|---|---|
| 1. Select source & connect | `/source-connect` | Choose IBM IIB, webMethods, or Celigo, then a subfolder under that platform's source folder |
| 2. Discover & score | `/analyze` | Parse everything into a common IR; classify **GREEN / AMBER / RED** — rubric differs by platform, output shape doesn't |
| 3. Select | `/select-flows` | Architect picks what migrates now — confirms `YES MIGRATE` |
| 4. Generate blueprint | `/migration-plan` | Full component-by-component blueprint, connector selection, error-handling/audit/listener architecture plan, placeholder plan — `APPROVE PLAN` gate |
| 5. Migrate | `/migrate` | Identifies all components + dependencies, generates them, pushes in dependency-resolved order (real componentIds substituted into dependents), then **automatically validates** — no separate step needed |
| 6. Fix anything flagged | `/push` (only if the validation report shows gaps) | Explicit, choice-driven re-push |
| 7. Deploy | `/deploy` | Controlled promotion: Dev → Staging → Production |
| 8. Document | `/document` | TDD, mapping spec, migration report (including the validation report and placeholder list) → Markdown or Confluence |

```
/source-connect (pick platform + subfolder)
       ↓
     /analyze (scores inline, any platform)
       ↓
   /select-flows → YES MIGRATE
       ↓
   /migration-plan → APPROVE PLAN
       ↓
   /migrate  — generate → push in dependency order → resolve real componentIds →
              substitute into dependents → continue until all created →
              AUTOMATIC VALIDATION → report
       ↓ shows: "What next? /push (only if the report flagged gaps) /document /unittest"
   /push     (explicit — choice menu: all pending / new only / changed only / one component)
       ↓ shows: "What next? /deploy /document /unittest /debug"
   /deploy   (package + deploy to STG then PROD)
       ↓ shows: "What next? /debug /document /unittest"
   /debug    (if something fails)
```

---

## Technical Artifact Decoding

Full conversion tables for all three platforms — msgflow/ESQL/JavaCompute/DFDL for IIB,
FLOW steps/Java services for webMethods, flows/exports/imports/JS hooks for Celigo — live in
`.github/copilot-instructions.md`, matched 1:1 against the reference docs under
`references/steps/` and `references/components/` so `/migrate`'s validation step has
something concrete to check against. See that file for the full tables; the summary:

| Platform | Complex logic construct | Boomi target |
|---|---|---|
| IIB | JavaCompute (external I/O) | Custom Extension — flagged RED, manual review |
| IIB | ESQL `FOR`/`WHILE`/`THROW` | Map looping / Data Process / Try-Catch |
| webMethods | Java service | Native shapes/Groovy/custom connector — flagged for review |
| webMethods | `BRANCH`/`LOOP`/`REPEAT`/`SEQUENCE`/`EXIT` | Decision/Route/Map looping/Try-Catch |
| webMethods | Main flow + many called flow services | **One Boomi process per integration entry point**; single-use callees folded in; flows shared by 2+ integrations become common subprocesses (proposed in the plan; redesigned from Boomi's perspective where better) |
| Celigo | JavaScript hook | Map function/Data Process/Decision/subprocess — never auto-translated |
| Celigo | Router/branch | Decision or Route |

**Connector preference (all platforms)**: outbound REST/HTTP calls default to Boomi
**HTTP Client**; **REST Client** is used only when HTTP Client can't satisfy a specific
requirement, with the reasoning recorded in the blueprint. See
`.github/copilot-instructions.md`'s "Boomi Connector Selection".

**Every listener/API process** gets: an API Service Component with headers/resource paths
declared, the Passthrough-Start subprocess architecture (business logic never embedded
directly in the listener), and an isolated, replaceable audit branch — see "Boomi API
Processes", "Listener Process Architecture", and "Audit Framework for Listener/API
Processes" in `.github/copilot-instructions.md`.

**Migration pattern**: `Analyze → IR → Blueprint (approve) → Generate → Push (dependency-resolved) → Validate (automatic) → Document`

---

## Automatic Post-Migration Validation

`/migrate` runs `scripts/migration_validator.py` itself — no separate command needed —
checking component completeness, reference resolution, and process structure, and produces
a report like:

```
Migration Validation
====================

Status: PASSED WITH WARNINGS

Components:
  Created:     24
  Expected:    24
  Missing:      0

References:
  Valid:       37
  Broken:       0

Processes:
  Valid:       8
  Warnings:    2
  Errors:      0

Warnings:
  - CustomerAPI password uses placeholder value.
  - Cross Reference value was not available and was created with placeholder.

Overall Status: PASSED WITH WARNINGS
```

Every placeholder used because the source didn't have a real value shows up here and in
`scripts/placeholder_registry.py`'s report section — the migration never stops to ask for
each one individually.

---

## Quick Start

```bash
pip install requests python-dotenv lxml

git clone https://github.com/YOUR-ORG/multi-source-boomi-migration
cd multi-source-boomi-migration
code .

cp .env.template .env
# Fill in BOOMI_API_URL, BOOMI_USERNAME, BOOMI_API_TOKEN, BOOMI_ACCOUNT_ID, etc.

python scripts/boomi_env_check.py --test-auth

# Add source artifacts to the relevant platform folder, e.g.:
mkdir -p iib-source/MyIibApp            # or webmethods-source/MyPackage, celigo-source/MyIntegration
```

Then in VS Code: **Settings → search "prompt files" → enable the prompt files setting
(`chat.promptFiles`, or confirm `.github/prompts` is listed under
`chat.promptFilesLocations` on newer VS Code builds) → restart VS Code if it doesn't pick
them up immediately.** Open Copilot Chat, type `/source-connect`, and continue with `/` to
see the rest of the commands (they live in `.github/prompts/`, VS Code and Visual Studio's
real default location for prompt files — not `.github/copilot/prompts/`, which some blog
posts suggest but isn't recognized out of the box).

---

## Slash Commands

| Command | What It Does |
|---|---|
| `/source-connect` | Choose a source platform (IIB/webMethods/Celigo) and a subfolder — no external repo |
| `/analyze` | Parse everything for the connected platform into the common IR; score GREEN/AMBER/RED |
| `/select-flows` | Pick what to migrate now; confirm `YES MIGRATE` |
| `/migration-plan` | Full blueprint — components, connector selection, error/audit/listener architecture, placeholders — before anything is generated |
| `/migrate` | Generate components, push in dependency-resolved order, then automatically validate |
| `/mapping` | Build/fix a Boomi Map component — standalone or auto-invoked by `/migrate` |
| `/push` | Explicit, choice-driven push for anything not yet in Boomi or changed since its last push |
| `/deploy` | Package + deploy to STG or PROD |
| `/document` | TDD, mapping spec, migration report (incl. validation + placeholders) → Markdown or Confluence |
| `/unittest` | Test cases + Boomi Test mode checklist |
| `/debug` | Fetch execution logs, diagnose failures |
| `/pull-component` | Modify an existing AtomSphere component |
| `/marketplace` | Search Boomi Marketplace before hand-migrating a connector |
| `/feasibility-detail` | Deeper re-assessment of one item beyond the `/analyze` summary score |
| `/sync-references` | Refresh local copy of official Boomi reference docs |
| `/tidy` | Clean workspace artifacts |

---

## Credential Model (shared with sibling workspace)

```
BOOMI_API_URL=https://api.boomi.com      # root URL only
BOOMI_USERNAME=your.email@company.com    # separate from token
BOOMI_API_TOKEN=raw_token_here           # raw, NOT base64 — encoded at runtime
BOOMI_ACCOUNT_ID=your_account_id
BOOMI_TARGET_FOLDER=folder_guid_here     # default folder for new components
BOOMI_ENVIRONMENT_ID_STG=...
BOOMI_ENVIRONMENT_ID_PROD=...
BOOMI_TEST_ATOM_ID=atom_guid
```

Source is not a credential — it's selected per-session via `/source-connect` against one of
the three source folders inside this repo.

Full reference: [`.env.template`](.env.template). Verify with `python scripts/boomi_env_check.py --test-auth`.

---

## Folder Structure

```
iib-source/                   ← IBM IIB/ACE artifacts, one subfolder per app
webmethods-source/            ← IBM webMethods packages, one subfolder per package
celigo-source/                ← Celigo integrations, one subfolder per integration
.github/
  copilot-instructions.md     ← Multi-source knowledge base + scoring rules + self-correction policy (auto-read by Copilot)
  prompts/                     ← All slash commands (.github/prompts/*.prompt.md — the real default location)
  skills/                      ← (optional) Agent Skills you install, e.g. boomi-integration
migration-output/             ← Generated artifacts, one folder per migrated item
  <item-name>/
    processes/  connections/  profiles/  maps/  properties/   ← generated Boomi component XML, by type
    MigrationPlan/             ← blueprint.md, generation-summary.md, deploy-log.md, debug-log.md
    TestCases/                 ← test-cases.md
    Documentations/            ← TDD, mapping spec, migration report
    component-registry.json    ← local component name -> Boomi componentId, type, dependencies, status
    placeholders.json           ← every placeholder used, for the validation/migration report
scripts/                      ← Python automation
  common_ir.py                 ← Shared Intermediate Representation (all three platforms)
  iib_ir_adapter.py             ← Wraps the existing, unmodified IIB parsers into the common IR
  iib_msgflow_parser.py / iib_esql_parser.py / iib_javacompute_scanner.py / iib_dfdl_parser.py / iib_scorer.py
  webmethods_parser.py          ← Parses manifest.v3/flow.xml/java.frag into the common IR
  celigo_parser.py               ← Parses integration/flow/export/import/JS-hook JSON into the common IR
  dependency_resolver.py        ← Create → push → resolve real componentId → substitute → continue
  migration_validator.py        ← Automatic post-migration validation report
  placeholder_registry.py       ← Tracks every placeholder used for missing source configuration
  component_registry.py         ← componentId/type/dependency/status tracking per item
  boomi_*.py                    ← AtomSphere API automation (push/deploy/pull/logs/etc.)
  confluence_push.py            ← Publish documentation to Confluence Cloud
templates/                    ← Blueprint, TDD, and mapping-spec templates
references/                   ← Synced official Boomi reference material + the mapping specification
  migration-mapping/           ← celigo-webmethods-iib-mapping.md (authoritative source-to-Boomi spec)
.activity-log/
  script-fixes.md               ← Log of any self-correction Copilot applied to a script
preferred_connections.md      ← Connection reuse registry (per platform + subfolder)
.env                          ← Credentials (gitignored — create from .env.template)
```

---

## Relationship to the Java/.NET/Python Companion

This workspace is deliberately structured to mirror
[`aina-services-interop-boomi-companion`](https://github.com/Ritankar07/aina-services-interop-boomi-companion)
so the two can share the Boomi-side scripts (`boomi_push.py`, `boomi_deploy.py`, etc.), the
credential model, the governance gates, and the documentation pipeline. Only the
**source-side parsing layer** (`iib_ir_adapter.py`, `webmethods_parser.py`,
`celigo_parser.py`, `common_ir.py`) and the `/analyze`–`/migration-plan`–`/migrate` logic
differ, because each platform's artifact model is fundamentally different from a REST
codebase's (controllers/services/DTOs) — that's exactly why the common IR exists, so the
rest of the pipeline (blueprint format, dependency resolution, validation, documentation)
doesn't have to differ per platform.

## Official Boomi Companion (GitHub Copilot install)

Boomi Companion is built primarily as a **Claude Code plugin**; the full plugin experience
(marketplace, commands like `/freshies`) is Claude-only. For GitHub Copilot, install the
underlying **standalone Agent Skill** instead — same platform knowledge, no plugin
commands:

```bash
gh skill install OfficialBoomi/boomi-integration
gh skill install OfficialBoomi/boomi-marketplace
```

This installs to `.github/skills/<skill-name>/` (Copilot's project-scope default for `gh
skill install`). If your `gh` CLI doesn't support skill installs, clone
[`OfficialBoomi/boomi-integration`](https://github.com/OfficialBoomi/boomi-integration)
manually and copy its contents into `.github/skills/boomi-integration/`.

This workspace adds the multi-source migration-specific layer (flow analysis, feasibility
scoring, selection, blueprint generation, dependency-resolved generation, automatic
validation) on top — that layer lives entirely in `.github/prompts/` and `scripts/`, and
works whether or not you install the Boomi skill. The skill is a knowledge boost for
Copilot, not a dependency of this workspace's commands.

## Documentation

- [`GUIDE.md`](GUIDE.md) — full workflow guide
- [`SETUP-AND-EXECUTION.md`](SETUP-AND-EXECUTION.md) — step-by-step setup
- [`preferred_connections.md`](preferred_connections.md) — connection reuse registry
- [`references/migration-mapping/celigo-webmethods-iib-mapping.md`](references/migration-mapping/celigo-webmethods-iib-mapping.md) — the authoritative source-to-Boomi mapping specification

## License

Custom-built for LTM internal use. The Boomi Companion skill and reference material vendored
under `references/` are licensed under
[BSD-2-Clause](https://github.com/OfficialBoomi/boomi-integration/blob/main/LICENSE) (see
also `references/LICENSE-boomi-integration.txt`).

## Per-source guides

Source-specific behavior lives in separate files so one platform can be changed without
affecting the others: [`.github/sources/iib.md`](.github/sources/iib.md),
[`.github/sources/webmethods.md`](.github/sources/webmethods.md),
[`.github/sources/celigo.md`](.github/sources/celigo.md). Cross-source rules stay in
`.github/copilot-instructions.md`.

## Main processes and coverage check

Each integration is built as one `MAIN_<IntegrationName>` process holding all its logic and
mappings; only functionality shared across integrations becomes a `Common_<name>` subprocess.
After the redesign, `scripts/coverage_verifier.py` checks `MigrationPlan/coverage.json` so no
source step, mapping, connection, data contract or webMethods flow service is missed — each
is mapped to a Boomi component or explicitly merged/native/placeholder/dropped with a reason.
