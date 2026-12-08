from pathlib import Path
import json

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_spec():
    spec = yaml.safe_load((ROOT / "agent.yaml").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "schemas" / "agent-spec.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(spec, schema)
    instructions = (ROOT / spec["spec"]["instructions"]).read_text(encoding="utf-8")
    if not instructions.strip():
        raise ValueError("Agent instructions must not be empty")
    if not (ROOT / "skills" / "get-leave-balance" / "README.md").is_file():
        raise ValueError("The get-leave-balance skill is missing")
    return spec, instructions
