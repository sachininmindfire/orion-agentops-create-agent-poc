import os

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import FunctionTool, PromptAgentDefinition
from azure.identity import DefaultAzureCredential


def project():
    return AIProjectClient(
        endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        credential=DefaultAzureCredential(),
    )


def definition(spec, instructions):
    return PromptAgentDefinition(
        model=os.environ.get("FOUNDRY_MODEL") or spec["spec"]["model"],
        instructions=instructions,
        tools=[FunctionTool(
            name="get_leave_balance",
            description="Get the authenticated employee's own vacation balance.",
            parameters={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
            strict=True,
        )],
    )


def request_tool(question: str):
    name = os.environ["FOUNDRY_AGENT_NAME"]
    version = os.environ["FOUNDRY_AGENT_VERSION"]
    with project() as client:
        with client.get_openai_client() as openai:
            response = openai.responses.create(
                input=question,
                extra_body={"agent_reference": {
                    "name": name, "version": version, "type": "agent_reference"
                }},
            )
    if response.status != "completed":
        raise RuntimeError(f"Agent response did not complete: {response.status}")
    return [item for item in response.output if item.type == "function_call"]
