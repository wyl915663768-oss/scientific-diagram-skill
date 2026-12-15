#!/usr/bin/env python3
"""Check the text-only Skill submission package and its required documentation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024
SECRET_PATTERNS = {
    "openai_like_key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "github_token": re.compile(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]{20,}"),
    "playground_agent_key": re.compile(r"\bhht_[A-Za-z0-9_-]{20,}"),
    "assigned_playground_token": re.compile(r"PLAYGROUND_TOKEN\s*=\s*[^\s$][^\s]*"),
}


def check_frontmatter(path: Path, errors: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if len(lines) < 3 or lines[0] != "---":
        errors.append("SKILL.md lacks YAML frontmatter")
        return
    try:
        end = lines.index("---", 1)
    except ValueError:
        errors.append("SKILL.md frontmatter is not closed")
        return
    keys: list[str] = []
    values: dict[str, str] = {}
    for line in lines[1:end]:
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", line)
        if not match:
            errors.append("SKILL.md frontmatter must contain only simple name/description entries")
            continue
        key, value = match.groups()
        keys.append(key)
        values[key] = value.strip()
    if set(keys) != {"name", "description"} or len(keys) != 2:
        errors.append("SKILL.md frontmatter must contain exactly name and description")
    if values.get("name") != path.parent.name or re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", values.get("name", "")) is None:
        errors.append("Skill name must be lowercase kebab-case and match its directory")
    if not values.get("description"):
        errors.append("Skill description is empty")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--require-github", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve(strict=False)
    errors: list[str] = []
    warnings: list[str] = []
    files: list[Path] = []
    if not root.is_dir():
        errors.append("submission root is not a directory")
    else:
        for path in root.rglob("*"):
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                errors.append(f"{relative}: symlinks are forbidden")
            elif path.is_file():
                files.append(path)
            elif not path.is_dir():
                errors.append(f"{relative}: unsupported filesystem entry")
        if len(files) > MAX_FILES:
            errors.append(f"contains {len(files)} files; maximum is {MAX_FILES}")
        total_bytes = sum(path.stat().st_size for path in files)
        if total_bytes > MAX_TOTAL_BYTES:
            errors.append(f"total size {total_bytes} exceeds {MAX_TOTAL_BYTES} bytes")
        for path in files:
            relative = path.relative_to(root).as_posix()
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                errors.append(f"{relative}: size {size} exceeds {MAX_FILE_BYTES} bytes")
            data = path.read_bytes()
            if b"\x00" in data:
                errors.append(f"{relative}: NUL byte suggests a binary file")
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                errors.append(f"{relative}: not valid UTF-8 text")
                continue
            for label, pattern in SECRET_PATTERNS.items():
                if pattern.search(text):
                    errors.append(f"{relative}: possible credential pattern {label}; remove secrets before submission")
        skill = root / "SKILL.md"
        if not skill.is_file():
            errors.append("SKILL.md is missing")
        else:
            check_frontmatter(skill, errors)
        if not (root / "SUBMISSION.md").is_file():
            errors.append("SUBMISSION.md is missing")
        if not (root / "references" / "example.md").is_file():
            errors.append("minimum invocation documentation is missing")
        github = root / "GITHUB_URL.txt"
        if not github.is_file():
            message = "GITHUB_URL.txt is absent; the GitHub additional point is not claimed"
            (errors if args.require_github else warnings).append(message)
        else:
            lines = github.read_text(encoding="utf-8").splitlines()
            if not lines or re.fullmatch(r"https://github\.com/[^\s]+", lines[0].strip()) is None:
                errors.append("GITHUB_URL.txt first line must be a real HTTPS GitHub URL")
    status = "failed" if errors else "pass_with_warnings" if warnings else "complete"
    print(json.dumps({
        "status": status, "root": str(root), "file_count": len(files),
        "total_bytes": sum(path.stat().st_size for path in files), "errors": errors, "warnings": warnings,
        "scope": "Package validity only; scientific quality and official benchmark gains require actual platform evaluation.",
    }, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
