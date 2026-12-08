import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from .assistant import answer
from .database import Balance
from .foundry import definition, project, request_tool
from .spec import ROOT, load_spec


def _sha():
    sha = os.environ["RELEASE_COMMIT_SHA"]
    if not re.fullmatch(r"[a-fA-F0-9]{40}", sha):
        raise ValueError("RELEASE_COMMIT_SHA must be a full Git commit SHA")
    return sha.lower()


def _definition_dict(spec, instructions):
    return definition(spec, instructions).as_dict()


def prerequisite(spec):
    with project() as client:
        client.deployments.get(os.environ.get("FOUNDRY_MODEL") or spec["spec"]["model"])
        client.connections.get(os.environ.get("FOUNDRY_CONNECTION") or spec["spec"]["dataSource"]["connection"])
    print("Foundry model deployment and named connection are accessible.")
    print("The API uses a separately configured SQL endpoint; connectivity and permissions require a runtime test.")


def create(spec, instructions, output):
    sha = _sha()
    with project() as client:
        version = client.agents.create_version(
            agent_name=spec["metadata"]["name"],
            definition=definition(spec, instructions),
            description=spec["metadata"]["description"],
            metadata={"git_sha": sha},
        )
    if not version.version:
        raise RuntimeError("Foundry returned no agent version")
    record = {
        "name": spec["metadata"]["name"],
        "version": str(version.version),
        "git_sha": sha,
        "project_endpoint": os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        "definition": _definition_dict(spec, instructions),
    }
    Path(output).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Created {record['name']} version {record['version']}; record: {output}")


def live_eval(record_path):
    record = json.loads(Path(record_path).read_text(encoding="utf-8"))
    if record["project_endpoint"] != os.environ["FOUNDRY_PROJECT_ENDPOINT"]:
        raise ValueError("Release record project endpoint does not match the current project")
    os.environ["FOUNDRY_AGENT_NAME"] = record["name"]
    os.environ["FOUNDRY_AGENT_VERSION"] = record["version"]
    cases = json.loads((ROOT / "evals" / "golden.json").read_text(encoding="utf-8"))
    balance = Balance("E1042", Decimal("12.50"))
    for case in cases:
        actual = answer(case["question"], balance, request_tool)
        if actual != case["expected"]:
            raise RuntimeError(f"Evaluation failed for {case['question']!r}: {actual!r}")
    print(f"Live evaluation passed: {len(cases)}/{len(cases)} cases.")


def drift(record_path):
    record = json.loads(Path(record_path).read_text(encoding="utf-8"))
    if record["project_endpoint"] != os.environ["FOUNDRY_PROJECT_ENDPOINT"]:
        raise ValueError("Release record project endpoint does not match the current project")
    with project() as client:
        version = client.agents.get_version(record["name"], record["version"])
        agent = client.agents.get(record["name"])
    live = version.definition.as_dict()
    if live != record["definition"] or (version.metadata or {}).get("git_sha") != record["git_sha"]:
        raise RuntimeError("DRIFT: pinned Foundry version or Git SHA differs from the release record")
    latest = agent.versions.latest
    if latest is None or str(latest.version) != record["version"]:
        raise RuntimeError("DRIFT: latest Foundry version differs from the recorded version")
    print(f"No drift detected for {record['name']} version {record['version']}.")


def main():
    parser = argparse.ArgumentParser(description="HR Leave AgentOps")
    parser.add_argument("command", choices=["validate", "plan", "prerequisite", "create", "eval", "drift"])
    parser.add_argument("--record", default="release.json")
    args = parser.parse_args()
    spec, instructions = load_spec()
    if args.command == "validate":
        print("Manifest, prompt, and single skill validated.")
    elif args.command == "plan":
        definition_data = _definition_dict(spec, instructions)
        print(json.dumps({
            "agent": spec["metadata"]["name"],
            "definition": definition_data,
            "definition_sha256": hashlib.sha256(
                json.dumps(definition_data, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "note": "Desired definition only; this is not a diff against live Foundry.",
        }, indent=2))
    elif args.command == "prerequisite":
        prerequisite(spec)
    elif args.command == "create":
        create(spec, instructions, args.record)
    elif args.command == "eval":
        live_eval(args.record)
    elif args.command == "drift":
        drift(args.record)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"AgentOps failed: {exc}", file=sys.stderr)
        sys.exit(1)
