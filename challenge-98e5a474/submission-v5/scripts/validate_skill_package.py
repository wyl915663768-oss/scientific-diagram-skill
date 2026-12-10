#!/usr/bin/env python3
"""Check a Skill package against the Playground text-resource limits.

Checks symlinks, UTF-8 text, per-file and aggregate size, file count, and the
required SKILL.md YAML frontmatter keys. It does not execute the Skill or judge
scientific correctness.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MAX_FILES = 50
MAX_FILE_BYTES = 500_000
MAX_TOTAL_BYTES = 2_000_000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Skill package root")
    args = parser.parse_args()
    root = args.package.resolve()
    if not root.is_dir():
        raise ValueError(f"package directory does not exist: {root}")

    errors: list[str] = []
    warnings: list[str] = []
    files: list[Path] = []
    symlinks: list[str] = []
    for path in root.rglob("*"):
        if ".git" in path.relative_to(root).parts:
            continue
        if path.is_symlink():
            symlinks.append(str(path.relative_to(root)))
        elif path.is_file():
            files.append(path)
    if symlinks:
        errors.append(f"symlinks are not allowed: {symlinks}")
    if len(files) > MAX_FILES:
        errors.append(f"file count {len(files)} exceeds {MAX_FILES}")

    total = 0
    for path in files:
        size = path.stat().st_size
        total += size
        if size > MAX_FILE_BYTES:
            errors.append(f"{path.relative_to(root)} is {size} bytes; limit is {MAX_FILE_BYTES}")
        try:
            path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"{path.relative_to(root)} is not UTF-8 text")
    if total > MAX_TOTAL_BYTES:
        errors.append(f"aggregate size {total} exceeds {MAX_TOTAL_BYTES} bytes")

    skill_path = root / "SKILL.md"
    if not skill_path.is_file():
        errors.append("SKILL.md is missing at package root")
    else:
        text = skill_path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            errors.append("SKILL.md must start with YAML frontmatter")
        else:
            end = text.find("\n---\n", 4)
            if end < 0:
                errors.append("SKILL.md YAML frontmatter is not closed")
            else:
                frontmatter = text[4:end]
                if not re.search(r"^name:\s*[^\s#]+\s*$", frontmatter, re.M):
                    errors.append("SKILL.md frontmatter needs a non-empty name")
                if not re.search(r"^description:\s*\S", frontmatter, re.M):
                    errors.append("SKILL.md frontmatter needs a non-empty description")

    report = {"schema": "skill-package-validation/v1", "ok": not errors,
              "package": str(root), "file_count": len(files), "total_bytes": total,
              "limits": {"files": MAX_FILES, "per_file_bytes": MAX_FILE_BYTES,
                         "total_bytes": MAX_TOTAL_BYTES},
              "errors": errors, "warnings": warnings,
              "scope": "package structure and resource limits only; not runtime or science validation"}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        print(f"validate_skill_package: {exc}", file=sys.stderr)
        raise SystemExit(2)
