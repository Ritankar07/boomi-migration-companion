---
description: "Clean up workspace artifacts"
---

# /tidy

## Goal
Remove stale/intermediate files from `migration-output/` and `.activity-log/` without
touching approved blueprints, pushed component records, or documentation.

## Steps

1. List candidates for cleanup: failed/superseded generation attempts, duplicate inventory
   runs, empty per-item output folders.
2. Confirm with the architect before deleting anything (never delete
   `MigrationPlan/blueprint.md`, `component-registry.json`, `placeholders.json`,
   `MigrationPlan/deploy-log.md`, `Documentations/`, or `TestCases/` without explicit
   confirmation).
3. Remove confirmed candidates.
4. Report what was removed and what was kept.

## Notes
- This command never touches anything already pushed/deployed to Boomi — local workspace
  cleanup only.
