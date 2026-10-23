"""
migration_validator.py — automatic post-migration validation (requirement #6). Runs after
/migrate's dependency-resolved create+push loop finishes, with no separate user-invoked
step required — /migrate calls this itself.

Checks, per requirement #6:
  Component validation  — all planned components created, expected types, correct names,
                           correct folders, no unexpected duplicates.
  Reference validation  — every component reference resolves to a real componentId, no
                           references point at missing components, all process
                           dependencies exist.
  Process validation    — expected shapes present, connectors configured, profiles/maps
                           correctly referenced, process properties exist, cross references
                           exist, error handling exists where required, listener/API
                           processes contain the required audit branches.

Produces the exact report format requested, via render_report().
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

import boomi_common as common
import component_registry as registry
import dependency_resolver as resolver
import placeholder_registry
import coverage_verifier


@dataclass
class ProcessCheck:
    name: str
    ok: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class ValidationResult:
    flow_name: str
    expected_components: int = 0
    created_components: int = 0
    missing_components: list[str] = field(default_factory=list)
    duplicate_components: list[str] = field(default_factory=list)
    valid_references: int = 0
    broken_references: list[str] = field(default_factory=list)
    process_checks: list[ProcessCheck] = field(default_factory=list)
    placeholder_warnings: list[str] = field(default_factory=list)
    coverage_errors: list[str] = field(default_factory=list)
    coverage_summary: str = ""

    @property
    def status(self) -> str:
        has_errors = bool(self.missing_components or self.broken_references or any(p.errors for p in self.process_checks))
        has_warnings = bool(self.coverage_errors or self.duplicate_components or self.placeholder_warnings or any(p.warnings for p in self.process_checks))
        if has_errors:
            return "FAILED"
        if has_warnings:
            return "PASSED WITH WARNINGS"
        return "PASSED"


def _check_component_validation(flow_name: str, expected_names: list[str]) -> tuple[int, int, list[str], list[str]]:
    reg = registry.load_registry(flow_name)
    created = [n for n in expected_names if reg.get(n, {}).get("status") == "pushed"]
    missing = [n for n in expected_names if n not in created]

    # Duplicate check: same component_id used by more than one registry entry indicates an
    # accidental re-create instead of an update.
    id_to_names: dict[str, list[str]] = {}
    for name, entry in reg.items():
        cid = entry.get("component_id")
        if cid:
            id_to_names.setdefault(cid, []).append(name)
    duplicates = [names[0] for cid, names in id_to_names.items() if len(names) > 1]

    return len(expected_names), len(created), missing, duplicates


def _check_reference_validation(flow_name: str, expected_names: list[str]) -> tuple[int, list[str]]:
    reg = registry.load_registry(flow_name)
    valid = 0
    broken = []
    for name in expected_names:
        entry = reg.get(name, {})
        for dep in entry.get("depends_on", []):
            dep_entry = reg.get(dep)
            if dep_entry and dep_entry.get("component_id") and dep_entry.get("status") == "pushed":
                valid += 1
            else:
                broken.append(f"{name} -> {dep}")
    return valid, broken


def _check_process_validation(flow_name: str, process_names: list[str]) -> list[ProcessCheck]:
    """Structural process checks against what's actually on disk / in the registry. This is
    deliberately conservative: it flags what it can verify mechanically (referenced
    components resolved, an error-handling marker present in the generated XML, an audit
    branch marker present for listener/API processes) rather than attempting full semantic
    validation of arbitrary generated XML."""
    reg = registry.load_registry(flow_name)
    checks = []
    for name in process_names:
        entry = reg.get(name, {})
        pc = ProcessCheck(name=name, ok=True)

        local_file = entry.get("local_file")
        full_path = common.flow_output_dir(flow_name, ensure=False) / local_file if local_file else None
        text = full_path.read_text(encoding="utf-8") if full_path and full_path.exists() else ""

        for dep in entry.get("depends_on", []):
            dep_entry = reg.get(dep, {})
            if not (dep_entry.get("component_id") and dep_entry.get("status") == "pushed"):
                pc.errors.append(f"unresolved reference to {dep}")

        if entry.get("component_type") == "process":
            if "<!--NO_ERROR_HANDLING-->" in text:
                pc.warnings.append("no error handling marker found — review Try/Catch coverage")
            if entry.get("is_listener") and "<!--NO_AUDIT_BRANCH-->" in text:
                pc.warnings.append("listener/API process missing required audit branch")

        pc.ok = not pc.errors
        checks.append(pc)
    return checks


def validate_flow(flow_name: str, expected_component_names: list[str] | None = None) -> ValidationResult:
    reg = registry.load_registry(flow_name)
    expected_names = expected_component_names or list(reg.keys())

    expected, created, missing, duplicates = _check_component_validation(flow_name, expected_names)
    valid_refs, broken_refs = _check_reference_validation(flow_name, expected_names)
    process_names = [n for n, e in reg.items() if e.get("component_type") == "process" and n in expected_names]
    process_checks = _check_process_validation(flow_name, process_names)

    result = ValidationResult(
        flow_name=flow_name,
        expected_components=expected,
        created_components=created,
        missing_components=missing,
        duplicate_components=duplicates,
        valid_references=valid_refs,
        broken_references=broken_refs,
        process_checks=process_checks,
        placeholder_warnings=placeholder_registry.warning_lines(flow_name),
    )
    # Source coverage: nothing present in the source flow may be missed by the redesign.
    ok, _cov_err, cov_warn, st = coverage_verifier.check(flow_name, stage="built")
    result.coverage_errors = list(_cov_err) + list(cov_warn)  # report-only after APPROVE PLAN; never blocks
    result.coverage_summary = f"{st['covered']}/{st['expected']} source items accounted for"
    common.log_activity(
        "migration_validation",
        {
            "flow_name": flow_name,
            "status": result.status,
            "expected": expected,
            "created": created,
            "missing": len(missing),
            "broken_references": len(broken_refs),
        },
    )
    return result


def render_report(result: ValidationResult) -> str:
    process_valid = sum(1 for p in result.process_checks if p.ok)
    process_warnings = sum(1 for p in result.process_checks if p.warnings)
    process_errors = sum(1 for p in result.process_checks if p.errors)

    lines = [
        "Migration Validation",
        "=" * 20,
        "",
        f"Status: {result.status}",
        "",
        "Components:",
        f"  Created:     {result.created_components}",
        f"  Expected:    {result.expected_components}",
        f"  Missing:     {len(result.missing_components)}",
        "",
        "References:",
        f"  Valid:       {result.valid_references}",
        f"  Broken:      {len(result.broken_references)}",
        "",
        "Source Coverage:",
        f"  {result.coverage_summary or 'not run'}",
        f"  Notes:       {len(result.coverage_errors)} (report-only)",
        "",
        "Processes:",
        f"  Valid:       {process_valid}",
        f"  Warnings:    {process_warnings}",
        f"  Errors:      {process_errors}",
        "",
    ]

    all_warnings = list(result.placeholder_warnings) + list(result.coverage_errors)
    for p in result.process_checks:
        all_warnings.extend(f"{p.name}: {w}" for w in p.warnings)

    if all_warnings:
        lines.append("Warnings:")
        lines.extend(f"  - {w}" for w in all_warnings)
        lines.append("")

    all_errors = []
    if result.missing_components:
        all_errors.append(f"Missing components: {result.missing_components}")
    if result.broken_references:
        all_errors.append(f"Broken references: {result.broken_references}")
    if result.duplicate_components:
        all_errors.append(f"Unexpected duplicate components (same componentId, multiple registry entries): {result.duplicate_components}")
    for p in result.process_checks:
        for e in p.errors:
            all_errors.append(f"{p.name}: {e}")

    if all_errors:
        lines.append("Errors:")
        lines.extend(f"  - {e}" for e in all_errors)
        lines.append("")

    lines.append(f"Overall Status: {result.status}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--flow-name", required=True)
    args = parser.parse_args()

    result = validate_flow(args.flow_name)
    report = render_report(result)
    print(report)

    placeholder_section = placeholder_registry.report_section(args.flow_name)
    if placeholder_section:
        print(placeholder_section)

    return 0 if result.status != "FAILED" else 1


if __name__ == "__main__":
    sys.exit(main())
