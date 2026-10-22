# Technical Design Document — {{ITEM_NAME}}

## 1. Overview
{{ITEM_PURPOSE}}

## 2. Source Structure ({{SOURCE_PLATFORM}})
- IIB: Message Flow: {{MSGFLOW_FILE}} / ESQL Modules: {{ESQL_MODULES}} / JavaCompute Classes: {{JAVA_CLASSES}} / DFDL Schemas: {{DFDL_SCHEMAS}}
- webMethods: Package: {{PACKAGE_NAME}} / FLOW Services: {{FLOW_SERVICES}} / Java Services: {{JAVA_SERVICES}} / Document Types: {{DOCUMENT_TYPES}}
- Celigo: Integration: {{INTEGRATION_NAME}} / Flows: {{FLOWS}} / Exports/Imports: {{EXPORTS_IMPORTS}} / JS Hooks: {{JS_HOOKS}}
(fill in only the section for the relevant source platform)

## 3. Target (Boomi) Structure
- Process: {{PROCESS_NAME}}
- Connectors: {{CONNECTORS}} (HTTP Client vs REST Client per `copilot-instructions.md`)
- Maps: {{MAPS}}
- Profiles: {{PROFILES}}
- API Service Component (if applicable): {{API_SERVICE_DETAILS}}

## 4. Component / Shape Mapping
{{MAPPING_TABLE}}

## 5. Transformation / Custom-Logic Translation Notes
{{TRANSLATION_NOTES}}

## 6. Error Handling, Audit, and Listener Architecture
- Error handling pattern applied: {{ERROR_HANDLING_SUMMARY}}
- Audit branch location and replacement plan (listener/API only): {{AUDIT_BRANCH_SUMMARY}}
- Listener/Passthrough-Start subprocess architecture (listener/API only): {{LISTENER_ARCHITECTURE_SUMMARY}}

## 7. Placeholders Requiring Attention
{{PLACEHOLDER_SECTION — from placeholder_registry.report_section()}}

## 8. Open Items Carried From /migration-plan
{{OPEN_ITEMS}}

## 9. Deployment
- Environments: {{ENVIRONMENTS}}
- Rollback plan: {{ROLLBACK_PLAN}}
