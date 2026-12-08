import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from infra.parameters import parameters
from infra.whatif import main as normalize_whatif


@pytest.fixture
def infra_environment(monkeypatch):
    values = {
        "AZURE_LOCATION": "eastus2",
        "FOUNDATION_RESOURCE_GROUP": "rg-foundation-dev",
        "WORKLOAD_RESOURCE_GROUP": "rg-hr-dev",
        "LOG_ANALYTICS_WORKSPACE": "law-hr-dev",
        "SQL_ADMIN_OBJECT_ID": "11111111-1111-1111-1111-111111111111",
        "SQL_ADMIN_LOGIN": "Dev SQL Admins",
        "APIM_PUBLISHER_EMAIL": "owner@example.com",
        "SQL_ALLOWED_IPS": '["8.8.8.8"]',
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("API_BACKEND_URL", raising=False)
    return monkeypatch


def test_firewall_only_accepts_individual_public_addresses(infra_environment):
    values = parameters("workload")
    assert values["sqlAllowedIpRanges"][0]["startIpAddress"] == "8.8.8.8"
    infra_environment.setenv("SQL_ALLOWED_IPS", '["0.0.0.0"]')
    with pytest.raises(ValueError, match="public IPv4"):
        parameters("workload")
    infra_environment.setenv("SQL_ALLOWED_IPS", '["8.8.8.0/24"]')
    with pytest.raises(ValueError):
        parameters("workload")


def test_backend_requires_container_apps_https_origin(infra_environment):
    infra_environment.setenv("API_BACKEND_URL", "https://app.example.azurecontainerapps.io/")
    assert parameters("workload")["apiBackendUrl"] == "https://app.example.azurecontainerapps.io"
    for value in ("http://app.example.azurecontainerapps.io", "https://app.example.azurecontainerapps.io/path",
                  "https://app.azurecontainerapps.io.attacker.example"):
        infra_environment.setenv("API_BACKEND_URL", value)
        with pytest.raises(ValueError, match="API_BACKEND_URL"):
            parameters("workload")


def test_whatif_normalizes_order_and_rejects_missing_changes(tmp_path, monkeypatch):
    source = tmp_path / "input.json"
    output = tmp_path / "output.json"
    changes = [
        {"resourceId": "/b", "changeType": "Create"},
        {"resourceId": "/a", "changeType": "Modify"},
    ]
    source.write_text(json.dumps({"properties": {"changes": changes}}))
    monkeypatch.setattr("sys.argv", ["whatif.py", str(source), str(output)])
    normalize_whatif()
    assert [item["resourceId"] for item in json.loads(output.read_text())] == ["/a", "/b"]
    source.write_text('{"properties": {}}')
    with pytest.raises(ValueError, match="no changes array"):
        normalize_whatif()


def test_apply_rechecks_whatif_before_deployment(tmp_path, infra_environment):
    bash = shutil.which("bash")
    if os.name == "nt":
        git = shutil.which("git")
        git_bash = Path(git).parent.parent / "bin" / "bash.exe" if git else None
        bash = str(git_bash) if git_bash and git_bash.exists() else None
    if not bash:
        pytest.skip("Bash is not available")

    source = Path(__file__).resolve().parents[1] / "infra"
    infra = tmp_path / "infra"
    infra.mkdir()
    for name in ("deploy.sh", "parameters.py", "whatif.py"):
        shutil.copy(source / name, infra / name)
    binaries = tmp_path / "bin"
    binaries.mkdir()
    az = binaries / "az"
    az.write_text(
        "#!/usr/bin/env bash\n"
        "if [[ $1 == account ]]; then echo subscription-id; "
        "elif [[ $3 == what-if ]]; then printf '%s\\n' \"$MOCK_WHATIF\"; "
        "elif [[ $3 == create ]]; then echo deployed > \"$MOCK_MARKER\"; "
        "echo '{\"properties\":{\"outputs\":{}}}'; else exit 1; fi\n",
        encoding="utf-8",
    )
    az.chmod(0o755)
    marker = tmp_path / "created"
    env = os.environ.copy()
    env["PATH"] = str(binaries) + os.pathsep + env["PATH"]
    env["MOCK_MARKER"] = str(marker)
    env["MOCK_WHATIF"] = '{"changes":[{"resourceId":"/a","changeType":"Create"}]}'
    command = [bash, "infra/deploy.sh", "foundation"]
    plan = subprocess.run(command + ["plan"], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert plan.returncode == 0, plan.stderr
    env["MOCK_WHATIF"] = '{"changes":[{"resourceId":"/a","changeType":"Modify"}]}'
    apply = subprocess.run(command + ["apply"], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert apply.returncode != 0
    assert "Azure state changed" in apply.stderr
    assert not marker.exists()
    env["MOCK_WHATIF"] = '{"changes":[{"resourceId":"/a","changeType":"Create"}]}'
    apply = subprocess.run(command + ["apply"], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert apply.returncode == 0, apply.stderr
    assert marker.exists()
