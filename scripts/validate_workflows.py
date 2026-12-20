"""Static linter for exported n8n workflow JSON files.

Checks:
1. Valid JSON with non-empty nodes and connections.
2. Every connection source and target node exists in nodes.
3. No accidental doubled single quotes ('') inside JS Code nodes (common n8n API PUT bug).
4. No hardcoded API keys or raw Telegram bot tokens.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI/OpenRouter-style key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub PAT", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("Slack token", re.compile(r"\bxoxb-[A-Za-z0-9-]{20,}\b")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
]


def validate_workflow(path: Path) -> list[str]:
    errors: list[str] = []
    raw = path.read_text(encoding="utf-8")

    for label, pattern in _SECRET_PATTERNS:
        if pattern.search(raw):
            errors.append(f"{path.name}: potential hardcoded secret ({label})")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return [f"{path.name}: invalid JSON ({exc})"]

    nodes = data.get("nodes")
    connections = data.get("connections")
    if not isinstance(nodes, list) or not nodes:
        errors.append(f"{path.name}: 'nodes' must be a non-empty list")
        return errors
    if not isinstance(connections, dict) or not connections:
        errors.append(f"{path.name}: 'connections' must be a non-empty object")
        return errors

    node_names = {n.get("name") for n in nodes if isinstance(n, dict) and n.get("name")}
    if len(node_names) != len(nodes):
        errors.append(f"{path.name}: duplicate or missing node names")

    for src, outputs in connections.items():
        if src not in node_names:
            errors.append(f"{path.name}: connection source '{src}' not found in nodes")
        if not isinstance(outputs, dict):
            continue
        for branch_list in outputs.values():
            for group in branch_list or []:
                for edge in group or []:
                    target = edge.get("node")
                    if target not in node_names:
                        errors.append(
                            f"{path.name}: connection target '{target}' (from '{src}') not found in nodes"
                        )

    for node in nodes:
        if node.get("type") == "n8n-nodes-base.code":
            js = node.get("parameters", {}).get("jsCode", "")
            if isinstance(js, str) and "''" in js:
                # Ignore empty string literals like || '' or replace(..., '')
                suspicious = re.findall(r"[A-Za-z0-9]''[A-Za-z0-9]", js)
                if suspicious:
                    errors.append(
                        f"{path.name}: node '{node.get('name')}' contains suspicious doubled quotes: {suspicious[:3]}"
                    )

    return errors


def main() -> int:
    wf_dir = Path(__file__).resolve().parent.parent / "workflows"
    files = sorted(wf_dir.glob("*.json"))
    if not files:
        print("ERROR: no workflow JSON files found in workflows/")
        return 1

    all_errors: list[str] = []
    for f in files:
        errs = validate_workflow(f)
        if errs:
            all_errors.extend(errs)
            print(f"[FAIL] {f.name}")
            for e in errs:
                print(f"  - {e}")
        else:
            data = json.loads(f.read_text(encoding="utf-8"))
            print(
                f"[PASS] {f.name} (nodes={len(data['nodes'])}, connections={len(data['connections'])})"
            )

    if all_errors:
        print(f"\nValidation failed with {len(all_errors)} error(s).")
        return 1
    print(f"\nAll {len(files)} workflow(s) passed validation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
