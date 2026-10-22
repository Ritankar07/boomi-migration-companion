# iib-source/

Drop your IIB/ACE source artifacts here — **inside this repo**, not as a separate cloned
repository. There is no external source-repo connection; everything `/source-connect` reads
comes from a subfolder under this directory.

## Convention

Create one subfolder per application/project you're migrating:

```
iib-source/
  OrderProcessingApp/
    flows/
      OrderProcessingFlow.msgflow
      EnrichmentSubflow.subflow
    esql/
      OrderTransform.esql
    src/
      com/example/EnrichCompute.java
    schemas/
      OrderRecord.xsd          (DFDL-annotated)
  ClaimsIntakeApp/
    ...
```

The internal layout under each project subfolder doesn't need to match this exactly —
`/source-connect` walks the whole subfolder recursively and classifies files by extension and
content (`.msgflow`, `.esql`, `.java` under a JavaCompute node, DFDL-annotated `.xsd`,
`.subflow`), not by directory convention. Keeping flows/esql/src/schemas separated is just
a readability convention, not a requirement.

## Usage

1. Copy or extract your IIB/ACE artifacts (or an extracted `.bar` file's contents) into a
   new subfolder here, e.g. `iib-source/OrderProcessingApp/`.
2. Run:
   ```
   /source-connect OrderProcessingApp
   ```
   passing the subfolder name (path relative to `iib-source/`). Choose **IBM IIB** when `/source-connect` asks which platform.
3. Continue the normal journey: `/analyze` → `/select-flows` → `/migration-plan` → `/migrate` → ...

This folder is **not** gitignored — subfolders you add here are meant to be committed
alongside the migration workspace so the source snapshot and the generated Boomi components
stay versioned together. If your IIB source is large or contains anything sensitive, review
`.gitignore` and adjust before committing.
