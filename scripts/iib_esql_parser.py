"""
iib_esql_parser.py — parse an IIB/ACE .esql module into structured logic units for the
scoring pipeline and for /plan's ESQL-translation section.

ESQL is a declarative SQL-like language, not XML, so this is a line-oriented / regex-based
parser rather than a formal grammar parser. It is deliberately conservative: it counts and
extracts statement categories accurately enough to drive complexity scoring and blueprint
pseudocode, but it does not attempt full semantic analysis of arbitrary expressions.

Usage:
    python scripts/iib_esql_parser.py path/to/Module.esql
    python scripts/iib_esql_parser.py path/to/Module.esql --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Strip ESQL block comments (/* ... */) and line comments (-- ...) before scanning.
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
LINE_COMMENT = re.compile(r"--.*?$", re.MULTILINE)

MODULE_PATTERN = re.compile(r"CREATE\s+(COMPUTE|FILTER|DATABASE)\s+MODULE\s+([\w.]+)", re.IGNORECASE)

STATEMENT_PATTERNS = {
    "SET": re.compile(r"^\s*SET\s+.+?;", re.IGNORECASE | re.MULTILINE | re.DOTALL),
    "IF_CASE": re.compile(r"^\s*(IF|CASE)\b", re.IGNORECASE | re.MULTILINE),
    "FOR": re.compile(r"^\s*FOR\s+\w+\s+AS\s+\w+\s+IN\s+", re.IGNORECASE | re.MULTILINE),
    "WHILE": re.compile(r"^\s*WHILE\b", re.IGNORECASE | re.MULTILINE),
    "THROW": re.compile(r"^\s*THROW\s+(USER\s+EXCEPTION|EXCEPTION)", re.IGNORECASE | re.MULTILINE),
    "CALL": re.compile(r"^\s*CALL\s+(\w+(?:\.\w+)*)\s*\(", re.IGNORECASE | re.MULTILINE),
    "CREATE_FIELD": re.compile(r"^\s*CREATE\s+FIELD\s+", re.IGNORECASE | re.MULTILINE),
    "DECLARE": re.compile(r"^\s*DECLARE\s+\w+", re.IGNORECASE | re.MULTILINE),
    "PROPAGATE": re.compile(r"^\s*PROPAGATE\b", re.IGNORECASE | re.MULTILINE),
    "PASSTHRU": re.compile(r"\bPASSTHRU\s*\(", re.IGNORECASE),
}

# Statement category -> (Boomi target construct, difficulty tier)
STATEMENT_TO_BOOMI = {
    "SET": ("Map field-to-field / formula function", "green"),
    "IF_CASE": ("Decision Shape", "amber"),
    "FOR": ("Map looping function", "amber"),
    "WHILE": ("Data Process Shape (Groovy) — no native Boomi WHILE primitive", "red"),
    "THROW": ("Exception connector + Try/Catch Shape", "amber"),
    "CALL": ("Sub-process invocation", "amber"),
    "CREATE_FIELD": ("New target field in Map", "green"),
    "DECLARE": ("Process/Document property", "green"),
    "PROPAGATE": ("Process flow continuation (structural)", "green"),
    "PASSTHRU": ("Database connector — raw SQL passthrough", "green"),
}


@dataclass
class EsqlModule:
    module_name: str
    module_type: str
    source_file: str
    statement_counts: dict[str, int] = field(default_factory=dict)
    call_targets: list[str] = field(default_factory=list)
    tier: str = "green"
    tier_reasons: list[str] = field(default_factory=list)


def _strip_comments(text: str) -> str:
    text = BLOCK_COMMENT.sub("", text)
    text = LINE_COMMENT.sub("", text)
    return text


def parse_esql(path: Path) -> list[EsqlModule]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = _strip_comments(raw)

    modules: list[EsqlModule] = []
    module_matches = list(MODULE_PATTERN.finditer(text))

    if not module_matches:
        # Fall back to treating the whole file as one anonymous module.
        module_matches = [None]

    for idx, m in enumerate(module_matches):
        if m is None:
            module_type, module_name = "COMPUTE", path.stem
            body = text
        else:
            module_type, module_name = m.group(1).upper(), m.group(2)
            start = m.end()
            end = module_matches[idx + 1].start() if idx + 1 < len(module_matches) else len(text)
            body = text[start:end]

        counts = {}
        call_targets = []
        for category, pattern in STATEMENT_PATTERNS.items():
            matches = pattern.findall(body)
            counts[category] = len(matches)
            if category == "CALL":
                call_targets = [t if isinstance(t, str) else t[0] for t in matches]

        mod = EsqlModule(
            module_name=module_name,
            module_type=module_type,
            source_file=str(path),
            statement_counts=counts,
            call_targets=call_targets,
        )
        _score_module(mod)
        modules.append(mod)

    return modules


def _score_module(mod: EsqlModule) -> None:
    """Apply the ESQL-only slice of the GREEN/AMBER/RED rubric (msgflow/Java/DFDL layers
    are combined separately by iib_scorer.py)."""
    tier_rank = {"green": 0, "amber": 1, "red": 2}
    worst = "green"
    reasons = []
    for category, count in mod.statement_counts.items():
        if count == 0:
            continue
        target, tier = STATEMENT_TO_BOOMI.get(category, ("Unknown", "red"))
        if tier_rank[tier] > tier_rank[worst]:
            worst = tier
        if tier != "green":
            reasons.append(f"{count}x {category} -> {target} [{tier}]")
    mod.tier = worst
    mod.tier_reasons = reasons


def modules_to_dict(modules: list[EsqlModule]) -> list[dict]:
    return [asdict(m) for m in modules]


def print_summary(modules: list[EsqlModule]) -> None:
    for mod in modules:
        print(f"Module: {mod.module_name} ({mod.module_type})  [tier: {mod.tier}]")
        for category, count in mod.statement_counts.items():
            if count:
                target, tier = STATEMENT_TO_BOOMI[category]
                print(f"    {category}: {count}  -> {target} [{tier}]")
        if mod.call_targets:
            print(f"    CALL targets: {mod.call_targets}")
        if mod.tier_reasons:
            print(f"    Tier reasons: {mod.tier_reasons}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("esql_path", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if not args.esql_path.exists():
        print(f"File not found: {args.esql_path}", file=sys.stderr)
        return 1

    modules = parse_esql(args.esql_path)

    if args.json:
        print(json.dumps(modules_to_dict(modules), indent=2))
    else:
        print_summary(modules)
    return 0


if __name__ == "__main__":
    sys.exit(main())
