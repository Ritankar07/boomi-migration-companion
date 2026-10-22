# Migration Blueprint — {{ITEM_NAME}}

**Source Platform:** {{SOURCE_PLATFORM}}   **Score:** {{TIER}}   **Source:** {{SOURCE_PATH}}   **Approved:** {{APPROVAL_STATUS}}

## Overview
{{ITEM_PURPOSE_DESCRIPTION}}

## Flow Consolidation (webMethods only)

| Integration (Boomi process) | Source flows folded in | Common subprocesses called |
|---|---|---|
| {{INTEGRATION_PROCESS}} | {{FOLDED_FLOWS}} | {{COMMON_SUBPROCESSES}} |

| Common subprocess | Source flow | Used by |
|---|---|---|
| {{COMMON_SUBPROCESS}} | {{SOURCE_FLOW}} | {{INTEGRATIONS}} |

## Source Coverage (nothing missed)

Main process: `MAIN_{{INTEGRATION_NAME}}`. Verified with `coverage_verifier.py` — status: {{COVERAGE_STATUS}}

| Source item | Disposition | Boomi component / shape | Reason (if merged/native/placeholder/dropped) |
|---|---|---|---|
| {{SOURCE_ITEM}} | {{DISPOSITION}} | {{BOOMI_COMPONENT}} | {{REASON}} |

## Component-by-Component Mapping

| Source Construct | Type | Boomi Shape/Component | Notes |
|---|---|---|---|
| {{CONSTRUCT_NAME}} | {{CONSTRUCT_TYPE}} | {{BOOMI_TARGET}} | {{NOTES}} |

## Transformation Logic Translation

| Source Location | Statement/Step | Boomi Construct | Pseudocode |
|---|---|---|---|
| {{LOCATION}} | {{STATEMENT}} | {{TARGET}} | {{PSEUDOCODE}} |

## Connector Selection

| Outbound Call | Chosen Connector | Reason |
|---|---|---|
| {{CALL}} | HTTP Client / REST Client | {{REASON — HTTP Client unless a specific capability requires REST Client}} |

## Custom-Logic Translation (JavaCompute / Java Service / JavaScript Hook)

| Name | Classification | Boomi Target | Detail |
|---|---|---|---|
| {{NAME}} | {{CLASSIFICATION}} | {{TARGET}} | {{DETAIL}} |

## Profile / Contract Translation

| Field | Type | Length/Delimiter | Boomi Profile Field |
|---|---|---|---|
| {{FIELD}} | {{TYPE}} | {{LENGTH}} | {{PROFILE_FIELD}} |

## Error Handling Plan
{{ERROR_HANDLING_NOTES — confirm standard Try/Catch + exception subprocess pattern applies, or note why it doesn't}}

## Listener/API Architecture Plan (if applicable)
{{LISTENER_ARCHITECTURE_NOTES — Passthrough-Start subprocess plan, or "not applicable"}}

## Audit Branch Plan (if applicable)
{{AUDIT_BRANCH_NOTES — isolated audit-incoming/audit-outgoing branch plan, or "not applicable"}}

## API Process Specifics (if applicable)
{{API_PROCESS_NOTES — API Service Component, advance-section headers, resource paths, or "not applicable"}}

## Placeholder Plan

| Component | Field | Placeholder Kind | Reason |
|---|---|---|---|
| {{COMPONENT}} | {{FIELD}} | {{KIND}} | {{REASON}} |

## Dependency Declarations

| Component | Depends On |
|---|---|
| {{COMPONENT}} | {{DEPENDENCY_LIST}} |

## Open Questions
- {{OPEN_QUESTION}}
