#!/usr/bin/env python3
"""
Deterministic Architecture & Cross-Stack Invariant Checker for DocumentScanning.

Enforces:
1. 100% enum/literal parity between backend/models/schemas.py and frontend/src/types/index.ts
2. MCP server list_themes() catalog parity with schemas.py
3. Slide design anti-pattern guardrails (no curved borderTopWidth horns on SlidePreview.tsx)
4. Antigravity Agent Harness config validity (.agents/rules budget, .agents/hooks.json schema, .agents/skills frontmatter)
5. Secret hygiene (.gitignore rules & zero hardcoded API keys in source files)
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Set

REPO_ROOT = Path(__file__).resolve().parent.parent

SHARED_LITERALS = [
    "PresentationMode",
    "LayoutType",
    "ChartKind",
    "DesignStyle",
    "TransitionType",
    "AnimationType",
    "AnimationTrigger",
    "TextAlignType",
    "OverlayKind",
    "DocxPageSize",
]


def _extract_python_literals(py_path: Path) -> Dict[str, Set[str]]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    found: Dict[str, Set[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name not in SHARED_LITERALS:
                continue
            val = node.value
            if isinstance(val, ast.Subscript) and isinstance(val.value, ast.Name) and val.value.id == "Literal":
                elts = val.slice.elts if isinstance(val.slice, ast.Tuple) else [val.slice]
                vals: Set[str] = set()
                for e in elts:
                    if isinstance(e, ast.Constant) and isinstance(e.value, str):
                        vals.add(e.value)
                found[name] = vals
    return found


def _extract_ts_unions(ts_path: Path) -> Dict[str, Set[str]]:
    src = ts_path.read_text(encoding="utf-8")
    found: Dict[str, Set[str]] = {}
    for name in SHARED_LITERALS:
        pattern = re.compile(rf"export\s+type\s+{re.escape(name)}\s*=\s*([^;]+);", re.MULTILINE)
        m = pattern.search(src)
        if not m:
            continue
        rhs = m.group(1)
        vals = set(re.findall(r"['\"]([^'\"]+)['\"]", rhs))
        found[name] = vals
    return found


def check_schema_parity(errors: List[str]) -> None:
    py_path = REPO_ROOT / "backend" / "models" / "schemas.py"
    ts_path = REPO_ROOT / "frontend" / "src" / "types" / "index.ts"
    py_map = _extract_python_literals(py_path)
    ts_map = _extract_ts_unions(ts_path)

    for name in SHARED_LITERALS:
        if name not in py_map:
            errors.append(f"[Schema Parity] Missing Literal '{name}' in backend/models/schemas.py")
            continue
        if name not in ts_map:
            errors.append(f"[Schema Parity] Missing TS union '{name}' in frontend/src/types/index.ts")
            continue
        if py_map[name] != ts_map[name]:
            only_py = sorted(py_map[name] - ts_map[name])
            only_ts = sorted(ts_map[name] - py_map[name])
            errors.append(
                f"[Schema Parity] Drift in '{name}': only in Python={only_py}, only in TS={only_ts}"
            )


def check_mcp_catalog_parity(errors: List[str]) -> None:
    py_path = REPO_ROOT / "backend" / "models" / "schemas.py"
    mcp_path = REPO_ROOT / "backend" / "mcp_server.py"
    if not mcp_path.exists():
        return
    py_map = _extract_python_literals(py_path)
    mcp_src = mcp_path.read_text(encoding="utf-8")

    # Verify list_themes() payload mentions all expected design_styles, transitions, animations, layouts
    mapping = {
        "DesignStyle": "design_styles",
        "TransitionType": "transitions",
        "AnimationType": "animations",
        "LayoutType": "layouts",
    }
    for lit_name, key_name in mapping.items():
        m = re.search(rf'"{key_name}"\s*:\s*\[([^\]]+)\]', mcp_src, re.MULTILINE | re.DOTALL)
        if not m:
            errors.append(f"[MCP Parity] list_themes() missing key '{key_name}' in backend/mcp_server.py")
            continue
        listed = set(re.findall(r'["\']([^"\']+)["\']', m.group(1)))
        expected = py_map.get(lit_name, set())
        if listed != expected:
            errors.append(
                f"[MCP Parity] Drift in list_themes()['{key_name}']: missing={sorted(expected - listed)}, extra={sorted(listed - expected)}"
            )


def check_slide_design_guards(errors: List[str]) -> None:
    preview = REPO_ROOT / "frontend" / "src" / "components" / "SlidePreview.tsx"
    if not preview.exists():
        return
    src = preview.read_text(encoding="utf-8")
    if "borderTopWidth" in src:
        errors.append(
            "[Slide Design Guard] Found forbidden 'borderTopWidth' in SlidePreview.tsx (causes curved corner horns on rounded cards). Use renderTopAccent() instead."
        )


def check_agent_harness_config(errors: List[str]) -> None:
    agents_dir = REPO_ROOT / ".agents"
    if not (REPO_ROOT / "AGENTS.md").exists():
        errors.append("[Harness] Missing root AGENTS.md")

    # 1. Rules size budget (< 24,000 bytes per Antigravity docs/rules.md)
    rules_dir = agents_dir / "rules"
    if not rules_dir.exists() or not list(rules_dir.glob("*.md")):
        errors.append("[Harness] Missing .agents/rules/*.md workspace rules")
    else:
        for rule_file in sorted(rules_dir.glob("*.md")):
            size = rule_file.stat().st_size
            if size >= 24_000:
                errors.append(f"[Harness] Rule {rule_file.name} exceeds 24,000-byte cap ({size} bytes)")

    # 2. Hooks JSON schema validity
    hooks_file = agents_dir / "hooks.json"
    if not hooks_file.exists():
        errors.append("[Harness] Missing .agents/hooks.json lifecycle hooks configuration")
    else:
        try:
            raw = json.loads(hooks_file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                errors.append("[Harness] .agents/hooks.json must be a top-level JSON object")
            else:
                illegal_manifest_keys = {"inherits", "entries", "exclude"}
                bad_keys = illegal_manifest_keys.intersection(raw.keys())
                if bad_keys:
                    errors.append(f"[Harness] .agents/hooks.json contains forbidden manifest keys: {sorted(bad_keys)}")
                valid_events = {"enabled", "SessionStart", "PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"}
                for hook_name, cfg in raw.items():
                    if not isinstance(cfg, dict):
                        errors.append(f"[Harness] Hook '{hook_name}' must map to an object")
                        continue
                    unknown = set(cfg.keys()) - valid_events
                    if unknown:
                        errors.append(f"[Harness] Hook '{hook_name}' has unknown keys: {sorted(unknown)}")
        except json.JSONDecodeError as exc:
            errors.append(f"[Harness] Invalid JSON in .agents/hooks.json: {exc}")

    # 3. Skills frontmatter check
    skills_dir = agents_dir / "skills"
    if not skills_dir.exists() or not list(skills_dir.glob("*/SKILL.md")):
        errors.append("[Harness] Missing .agents/skills/*/SKILL.md workspace skills")
    else:
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            text = skill_md.read_text(encoding="utf-8")
            if not text.startswith("---"):
                errors.append(f"[Harness] Skill {skill_md} missing YAML frontmatter")
                continue
            parts = text.split("---", 2)
            if len(parts) < 3 or "name:" not in parts[1] or "description:" not in parts[1]:
                errors.append(f"[Harness] Skill {skill_md} frontmatter must define 'name' and 'description'")


def check_secret_hygiene(errors: List[str]) -> None:
    gitignore = REPO_ROOT / ".gitignore"
    if gitignore.exists():
        gi_text = gitignore.read_text(encoding="utf-8")
        for required in (".env", "mcp_config.json", ".agents/.state/"):
            if required not in gi_text:
                errors.append(f"[Security] .gitignore must ignore '{required}'")
    else:
        errors.append("[Security] Missing .gitignore")

    # Scan source files for accidentally hardcoded Google/Gemini API keys
    key_re = re.compile(r"AIza[0-9A-Za-z\-_]{35}")
    scan_roots = [
        REPO_ROOT / "backend",
        REPO_ROOT / "frontend" / "src",
        REPO_ROOT / "scripts",
        REPO_ROOT / ".agents",
    ]
    skip_dirs = {".venv", "venv", "node_modules", "__pycache__", "dist", ".state"}
    for root in scan_roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if any(part in skip_dirs for part in p.parts):
                continue
            if not p.is_file() or p.suffix.lower() not in {".py", ".ts", ".tsx", ".js", ".json", ".md", ".css", ".yml", ".yaml"}:
                continue
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if key_re.search(content):
                errors.append(f"[Security] Potential hardcoded Google API key found in {p.relative_to(REPO_ROOT)}")


def main() -> int:
    errors: List[str] = []
    check_schema_parity(errors)
    check_mcp_catalog_parity(errors)
    check_slide_design_guards(errors)
    check_agent_harness_config(errors)
    check_secret_hygiene(errors)

    if errors:
        print(f"INVARIANT CHECK FAILED ({len(errors)} issue(s)):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("INVARIANT CHECK PASSED: schema parity, MCP parity, slide guards, harness config, and secret hygiene OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
