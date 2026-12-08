"""Normalize Azure CLI what-if output before review and revalidation."""

import json
from pathlib import Path
import sys


def main():
    if len(sys.argv) != 3:
        raise ValueError("Usage: python infra/whatif.py INPUT_JSON OUTPUT_JSON")
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Unexpected what-if response: expected an object")
    changes = data.get("changes")
    if changes is None and isinstance(data.get("properties"), dict):
        changes = data["properties"].get("changes")
    if not isinstance(changes, list):
        raise ValueError("Unexpected what-if response: no changes array")
    for change in changes:
        if not isinstance(change, dict) or not isinstance(change.get("resourceId"), str) or not change.get("changeType"):
            raise ValueError("Unexpected what-if change: resourceId and changeType are required")
    changes.sort(key=lambda item: item["resourceId"].casefold())
    Path(sys.argv[2]).write_text(json.dumps(changes, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError) as error:
        print(f"Invalid what-if response: {error}", file=sys.stderr)
        sys.exit(1)
