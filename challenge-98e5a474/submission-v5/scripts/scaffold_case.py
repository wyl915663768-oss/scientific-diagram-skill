#!/usr/bin/env python3
"""Initialize an honest partial result without dropping output_contract fields.

Also inventories actual input files with relative paths, sizes and SHA-256.
Existing result values are preserved; missing contract keys are inserted as null
for the agent to fulfill. A null placeholder is not a completed deliverable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def contract_keys(case: dict) -> list[str]:
    contract = case.get("output_contract", case.get("outputContract")) or {}
    if isinstance(contract, dict):
        return [str(key) for key in contract]
    if isinstance(contract, list):
        return [str(item if isinstance(item, str) else item.get("name", item.get("key", "")))
                for item in contract]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--inventory", required=True, type=Path)
    args = parser.parse_args()
    case = json.loads(args.case.read_text(encoding="utf-8"))
    case_id = case.get("case_id", case.get("caseId", case.get("id")))
    if case_id is None:
        raise ValueError("case.json has no case_id/caseId/id")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.inventory.parent.mkdir(parents=True, exist_ok=True)

    inventory = {"schema": "case-input-inventory/v1", "case_id": case_id, "files": []}
    for path in sorted(args.input_dir.rglob("*")):
        if path.is_file() and not path.is_symlink():
            inventory["files"].append({
                "ref": path.name, "path": str(path.relative_to(args.input_dir)),
                "bytes": path.stat().st_size, "sha256": sha256(path),
            })
    args.inventory.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result_path = args.output_dir / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    result["case_id"] = case_id
    inserted = []
    for key in contract_keys(case):
        if key not in result:
            result[key] = None
            inserted.append(key)
    result.setdefault("status", "partial")
    result.setdefault("sources", [])
    result.setdefault("uncertainty", ["Contract fields still null are unfulfilled; replace placeholders with actual artifacts"])
    result.setdefault("change_log", [])
    result.setdefault("human_review", "not performed")
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"case_id": case_id, "input_files": len(inventory["files"]),
                      "inserted_contract_placeholders": inserted,
                      "result": str(result_path), "inventory": str(args.inventory),
                      "status": result["status"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"scaffold_case: {exc}", file=sys.stderr)
        raise SystemExit(2)
