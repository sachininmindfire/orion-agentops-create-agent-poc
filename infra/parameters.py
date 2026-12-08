"""Prepare and validate non-secret parameters for the Dev IaC pipelines."""

import ipaddress
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from uuid import UUID


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} must be configured")
    return value


def parameters(stack):
    location = required("AZURE_LOCATION")
    foundation = required("FOUNDATION_RESOURCE_GROUP")
    workload = required("WORKLOAD_RESOURCE_GROUP")
    if foundation.casefold() == workload.casefold():
        raise ValueError("Foundation and workload resource groups must be different")
    workspace = required("LOG_ANALYTICS_WORKSPACE")
    common = {
        "location": location,
        "foundationResourceGroupName": foundation,
        "logAnalyticsWorkspaceName": workspace,
    }
    if stack == "foundation":
        return {**common, "workloadResourceGroupName": workload}
    if stack != "workload":
        raise ValueError(f"Unknown stack: {stack}")

    principal_id = str(UUID(required("SQL_ADMIN_OBJECT_ID")))
    principal_type = os.environ.get("SQL_ADMIN_PRINCIPAL_TYPE", "Group")
    if principal_type not in {"User", "Group", "Application"}:
        raise ValueError("SQL_ADMIN_PRINCIPAL_TYPE must be User, Group, or Application")
    email = required("APIM_PUBLISHER_EMAIL")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("APIM_PUBLISHER_EMAIL must be an email address")

    addresses = json.loads(os.environ.get("SQL_ALLOWED_IPS", "[]"))
    if not isinstance(addresses, list):
        raise ValueError("SQL_ALLOWED_IPS must be a JSON array of individual public IPv4 addresses")
    rules = []
    seen = set()
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if ip.version != 4 or not ip.is_global:
            raise ValueError(f"SQL firewall address is not a public IPv4 address: {address}")
        if str(ip) in seen:
            raise ValueError(f"Duplicate SQL firewall address: {address}")
        seen.add(str(ip))
        rules.append({"name": f"client-{str(ip).replace('.', '-')}", "startIpAddress": str(ip), "endIpAddress": str(ip)})

    backend = os.environ.get("API_BACKEND_URL", "").strip()
    if backend:
        parsed = urlsplit(backend)
        if (parsed.scheme != "https" or not parsed.hostname
                or not parsed.hostname.endswith(".azurecontainerapps.io")
                or parsed.username or parsed.password or parsed.port
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
            raise ValueError("API_BACKEND_URL must be an HTTPS Azure Container Apps origin without path or credentials")
        backend = backend.rstrip("/")

    return {
        **common,
        "apimPublisherEmail": email,
        "sqlAdminObjectId": principal_id,
        "sqlAdminLogin": required("SQL_ADMIN_LOGIN"),
        "sqlAdminPrincipalType": principal_type,
        "modelName": os.environ.get("FOUNDRY_MODEL_NAME", "gpt-4.1-mini"),
        "modelVersion": os.environ.get("FOUNDRY_MODEL_VERSION", "2025-04-14"),
        "modelDeploymentName": os.environ.get("FOUNDRY_MODEL_DEPLOYMENT", "gpt-4.1-mini"),
        "modelCapacity": int(os.environ.get("FOUNDRY_MODEL_CAPACITY", "10")),
        "sqlAllowedIpRanges": rules,
        "apiBackendUrl": backend,
    }


def main():
    if len(sys.argv) != 3:
        raise ValueError("Usage: python infra/parameters.py foundation|workload OUTPUT_FILE")
    values = parameters(sys.argv[1])
    document = {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {key: {"value": value} for key, value in values.items()},
    }
    Path(sys.argv[2]).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError) as error:
        print(f"Invalid infrastructure parameters: {error}", file=sys.stderr)
        sys.exit(1)
