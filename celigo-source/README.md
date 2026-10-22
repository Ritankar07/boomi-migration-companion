# celigo-source/

Drop your Celigo integrator.io export/API extract here — one subfolder per integration
(or per account export). Selected via `/source-connect` after choosing "Celigo" as the
source platform.

## Convention

```
celigo-source/
  CustomerOrderIntegration/
    manifest/
      account-inventory.json
      export-checksums.json
    integrations/
      <integration-id>/
        integration.json
        flows/*.json
        exports/*.json
        imports/*.json
        connections/*.json
        scripts/*.js
        lookups/*
        file-definitions/*.json
        apis/*
        samples/*
    shared/
      connections/
      scripts/
      schemas/
    docs/
```

See the mapping document's "Mandatory Celigo Assets" table (`references/migration-mapping/`
if synced) for the full priority list: integration/flow definitions, exports, imports,
sanitized connections, JavaScript hooks/modules, mappings/lookups, schedules/webhooks, file
definitions/schemas/sample payloads, API definitions, and error/retry/logging config.

## Usage

```
/source-connect
```
then choose **Celigo**, then the integration subfolder name, e.g.
`CustomerOrderIntegration`.
