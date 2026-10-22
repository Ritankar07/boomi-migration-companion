---
description: "Generate test cases and a Boomi Test mode checklist for a migrated flow/service/integration"
---

# /unittest <flow-name>

## Goal
Produce test cases that exercise the migrated item's logic paths, mapped from the original
source branches so nothing the source handled goes untested — source-agnostic.

## Source guide (load first)
Take the session's `source_type` (set by `/source-connect`; also the first line of `migration-output/_inventory/repo-inventory.md`), then load
**`.github/sources/<source_type>.md`** (`iib`, `webmethods` or `celigo`) before doing
anything else. It holds that platform's artifact model, construct→Boomi tables, scoring,
redesign guidance and placeholder rules. Never apply another platform's guide.

## Steps

1. Enumerate logic branches from the blueprint, per platform:
   - IIB: every ESQL `IF`/`CASE`/`FOR` condition, every `THROW`, every JavaCompute
     conditional path.
   - webMethods: every `BRANCH` case, every `LOOP`/`REPEAT` iteration boundary, every
     `SEQUENCE`/`EXIT` failure path.
   - Celigo: every router/branch condition, every JavaScript hook conditional, every
     export/import delta or paging edge case.
2. For each branch, define a test case: input payload shape, expected routing/output,
   expected exception (if applicable).
3. Include at least one negative test per Try/Catch shape (malformed input, downstream
   connector failure simulation) and one test per placeholder-configured connection
   (confirm the process fails gracefully or is clearly blocked from running against a real
   endpoint until the placeholder is replaced).
4. For a listener/API process built with the Passthrough-Start subprocess architecture (see
   `copilot-instructions.md`), include a test that runs the subprocess directly in Boomi
   Test Mode, independent of the listener Start Shape.
5. Write test cases to `migration-output/<flow-name>/TestCases/test-cases.md`.
6. Produce a Boomi **Test mode checklist**: which shapes to step through, which connectors to
   point at test endpoints/mock services before running Test mode, and what to check in the
   Process Reporting execution log after each run.

## Notes
- This command does not execute tests — it produces the test plan and checklist for the
  architect (or `/debug`) to run against Boomi Test mode or a deployed Atom.
