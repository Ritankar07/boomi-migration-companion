---
description: "Select a source platform (IBM IIB, webMethods, or Celigo) and a subfolder to migrate from"
---

# /source-connect [subfolder-path]

## Goal
This is the single, generic entry point for all three supported source platforms — it
replaces the old IIB-only `/IIB-Connect`. There is no external source repository for any
platform: every source's artifacts live inside this repo, under that platform's top-level
folder (`iib-source/`, `webmethods-source/`, or `celigo-source/`).

## Steps

1. If no source platform is already selected for this session, present the menu:
   ```
   Select the source application:

   1. IBM IIB
   2. webMethods
   3. Celigo
   ```
   Store the choice as the session's `source_type` (`iib` | `webmethods` | `celigo`) —
   every subsequent command (`/analyze`, `/migration-plan`, `/migrate`, etc.) reads this to
   know which parser set and mapping rules to apply.

2. Resolve the subfolder:
   - If `subfolder-path` was given as an argument, use it directly.
   - Otherwise list the existing subfolders under the selected platform's top-level folder
     (`iib-source/`, `webmethods-source/`, or `celigo-source/`) and ask which one, or point
     to that folder's `README.md` if none exist yet.
   - If the given subfolder doesn't exist under the right platform folder, say so plainly
     and stop — never fall back to searching another platform's folder or elsewhere in the
     filesystem.

3. Check `preferred_connections.md` for a prior entry matching this `(source_type,
   subfolder)` pair; reuse any recorded notes instead of re-deriving them.

4. Walk the resolved subfolder recursively and classify every file, per the selected
   platform:

   **IBM IIB** — `*.msgflow` (flows), `*.esql` (ESQL modules), `*.java` under a JavaCompute
   node (JavaCompute), `*.xsd` with a `dfdl:` namespace (DFDL schemas), `*.subflow`
   (subflows). Uses the existing, unmodified `scripts/iib_*.py` parsers via
   `scripts/iib_ir_adapter.py`.

   **webMethods** — `manifest.v3` (package identity/dependencies), `ns/**/node.ndf` /
   `node.idf` (element metadata/signatures), `ns/**/flow.xml` (FLOW service steps),
   `ns/**/java.frag` + `code/source` (Java services), IS document types/WSDL/XSD/DTD,
   adapter/messaging/security config. Uses `scripts/webmethods_parser.py`. Prefer a complete
   package directory over hand-picked files — `manifest.v3` and cross-namespace references
   make dependencies essential.

   **Celigo** — `integration.json` (container), `flows/*.json`, `exports/*.json`,
   `imports/*.json`, `connections/*.json` (sanitized), `scripts/*.js` (JavaScript hooks),
   lookups, file definitions, API definitions. Uses `scripts/celigo_parser.py`.

5. If the subfolder appears to contain a compressed/packaged export (a `.bar` file for IIB,
   a package ZIP for webMethods) rather than extracted source, say so and ask the architect
   to extract it into the same subfolder first — never attempt to parse a binary/zip
   directly.

6. Print an inventory table for what was found (names, counts, and — for IIB — the
   associated ESQL/JavaCompute/DFDL per flow, matching the prior single-source behavior).

7. Write the inventory to `migration-output/_inventory/repo-inventory.md`, with a first line `source_type: <iib|webmethods|celigo>` so later commands can reload the right `.github/sources/` guide.

8. Record `(source_type, subfolder path)` in `preferred_connections.md` if new.

9. Prompt: "Run `/analyze` to score these for migration complexity."

## Output
`migration-output/_inventory/repo-inventory.md` — scoring is `/analyze`'s job, not this
command's.
