#!/usr/bin/env bash
set -euo pipefail

stack="${1:?stack required}"
action="${2:?plan or apply required}"
case "$stack" in
  foundation)
    template="infra/foundation/main.bicep"
    scope=(sub)
    scope_args=(--location "${AZURE_LOCATION:?AZURE_LOCATION required}")
    ;;
  workload)
    template="infra/workload/main.bicep"
    scope=(group)
    scope_args=(--resource-group "${WORKLOAD_RESOURCE_GROUP:?WORKLOAD_RESOURCE_GROUP required}")
    ;;
  *) echo "Unknown infrastructure stack: $stack" >&2; exit 1 ;;
esac

mkdir -p infra-plan
printf '%s\n%s\n%s\n' "$(az account show --query id --output tsv)" \
  "$AZURE_LOCATION" "$WORKLOAD_RESOURCE_GROUP" > infra-plan/current-scope.txt
if [[ "$action" == plan ]]; then
  python infra/parameters.py "$stack" infra-plan/parameters.json
  mv infra-plan/current-scope.txt infra-plan/reviewed-scope.txt
elif [[ "$action" != apply ]]; then
  echo "Unknown action: $action" >&2
  exit 1
elif ! cmp -s infra-plan/reviewed-scope.txt infra-plan/current-scope.txt; then
  echo "Deployment subscription or scope changed since the plan." >&2
  exit 1
fi

az deployment "${scope[@]}" what-if "${scope_args[@]}" \
  --name "hr-${stack}-dev" --template-file "$template" \
  --parameters @infra-plan/parameters.json --no-pretty-print \
  --result-format FullResourcePayloads --output json > infra-plan/raw-whatif.json
python infra/whatif.py infra-plan/raw-whatif.json infra-plan/current-whatif.json

if [[ "$action" == plan ]]; then
  mv infra-plan/current-whatif.json infra-plan/reviewed-whatif.json
  rm infra-plan/raw-whatif.json
  echo "Review infra-plan/reviewed-whatif.json before approving the apply job."
else
  if ! cmp -s infra-plan/reviewed-whatif.json infra-plan/current-whatif.json; then
    echo "Azure state changed since the reviewed what-if. Start a new plan and review it." >&2
    exit 1
  fi
  az deployment "${scope[@]}" create "${scope_args[@]}" \
    --name "hr-${stack}-dev" --template-file "$template" \
    --parameters @infra-plan/parameters.json --output json > infra-plan/deployment.json
  python -c "import json; d=json.load(open('infra-plan/deployment.json')); print(json.dumps(d['properties']['outputs'], indent=2))"
fi
