# Enterprise AgentOps Reference Architecture: CI/CD & Configuration Management for AI Agents

**Practice:** Orion Innovation — AI & Cloud Platform Engineering  
**Document Type:** Technical Reference Architecture (Pre-Sales & Delivery Blueprint)  
**Target Platforms:** Microsoft Foundry (Azure AI Foundry), Amazon Bedrock & Bedrock AgentCore, Google Vertex AI Agent Builder / Gemini Enterprise Agent Platform, and LangChain / LangGraph (LangSmith Deployment)  
**Verification Baseline:** Current as of December 2026 (fast-moving preview/beta capabilities and uncertain limits are explicitly flagged)

> **Scope and implementation status:** This document is a multi-platform target
> architecture, not a description of the capabilities already implemented in
> the HR Leave Assistant POC. Dev-only Bicep workflows provision a minimal
> public-endpoint sandbox foundation and HR workload, but do not deploy the
> API or implement an enterprise landing zone. These workflows have not been
> verified against Azure. See [deployment.md](deployment.md) and
> [README.md](README.md#deploy-the-dev-poc) for the actual deployment steps
> and remaining planned automation.

---

## 1. Executive Technical Overview & Architectural Principles

Enterprise adoption of autonomous and semi-autonomous AI agents shifts operational complexity from stateless REST microservices to stateful, multi-model, tool-augmented systems. Unlike traditional software where behavior is determined solely by compiled source code, an agent's production behavior is governed by a **seven-part configuration surface**:

1. **Prompts:** System instructions, persona/developer templates, dynamic context variables, and prompt-hub commit pins.
2. **Skills:** Modular instruction + script + reference packs (increasingly standardized on the open [Agent Skills `SKILL.md` format](https://agentskills.io/specification)) loaded via progressive disclosure.
3. **Model Selection:** Primary/fallback model IDs, regional/global inference profiles, reasoning budgets, and sampling hyperparameters.
4. **Tools:** OpenAPI specifications, Model Context Protocol (MCP) servers/gateways, action groups, built-in sandboxes (code interpreter, browser), and Agent-to-Agent (A2A) endpoints.
5. **Guardrails:** Input/output content safety filters, prompt-injection/indirect-attack shields, PII detection/redaction, contextual groundedness checks, outbound network egress allowlists, and deterministic tool-authorization policies (e.g., Cedar).
6. **Knowledge Sources:** Vector indexes, RAG pipelines, chunking/embedding configurations, hybrid retrieval parameters, and data-freshness SLAs.
7. **Runtime Parameters:** Compute/memory sizing, checkpointer and long-term memory stores, session TTLs, concurrency limits, VPC/PrivateLink bindings, and environment/secret references.

### Core Architectural Tenets

* **GitOps Single Source of Truth with Environment Overlays:** Every mutable aspect of the seven-part agent configuration is declared in version-controlled YAML (`AgentSpec`) alongside code, skills, tool contracts, and golden evaluation datasets. Environment-specific bindings (subscriptions/accounts/projects, VPC subnets, KMS keys, model capacity SKUs, secret URIs) are isolated in environment overlays and never hardcoded in prompts or application code.
* **Control-Plane vs. Data-Plane Separation:** Platform Infrastructure-as-Code (Terraform, Bicep, CloudFormation) owns long-lived foundation resources (projects, IAM, VPCs, registries, guardrails, KMS, log sinks). Release pipelines own immutable agent versions, configuration bundles, container digests, and traffic pointers. Where Terraform providers also touch agent specs (notably Vertex AI Agent Engine and Microsoft Foundry), explicit `lifecycle.ignore_changes` or split state prevents `terraform apply` from reverting deployed agent versions.
* **Build Once, Sign Once, Promote by Reference:** Source code, locked dependencies, prompts, and skill digests are built once into an immutable release artifact (OCI image `@sha256` or pinned bundle + CycloneDX SBOM/AIBOM + cryptographic signature). Dev, Stage, and Prod reference the exact promoted digest/version rather than rebuilding per environment.
* **Never Mutate Live Pointers Automatically in Production:** Platforms default to auto-routing traffic to newly created versions (`Always use latest` in Microsoft Foundry, `DEFAULT` endpoint in Bedrock AgentCore, `Always latest` on Vertex AI). Production pipelines must pin endpoints/aliases to explicit immutable version IDs and execute explicit promotion steps.
* **Continuous Quality, Safety & Drift Closure:** Deterministic unit/contract tests run on every PR; LLM-as-judge evaluations and adversarial red-teaming gate promotion to Stage/Prod; OpenTelemetry GenAI traces + custom governance attributes drive automated canary rollback and scheduled/event-driven drift reconciliation.

---

## 2. Overall Architecture & Pipeline Diagrams

### 2.0 Azure Landing Zone and AgentOps Deployment Boundaries

For the HR Leave Assistant, landing-zone provisioning and agent CI/CD are
complementary, not alternatives. Reuse an existing platform landing zone where
available; otherwise establish an approved foundation. The following is the
**target** sequence, not a claim that the POC currently implements it:

```mermaid
flowchart LR
    BOOT["Authorized bootstrap<br/>governance, OIDC, permissions"]
    PLATFORM["Platform IaC pipeline<br/>shared governance, network, identity"]
    WORKLOAD["HR workload IaC pipeline<br/>Foundry, SQL, API host, monitoring"]
    RELEASE["AgentOps pipeline<br/>agent + API build, eval and promotion"]
    OPERATE["Operations<br/>monitoring, drift, recovery"]
    BOOT --> PLATFORM
    PLATFORM -->|"approved foundation inputs"| WORKLOAD
    WORKLOAD -->|"verified non-secret outputs"| RELEASE
    RELEASE --> OPERATE
    PLATFORM --> OPERATE
    WORKLOAD --> OPERATE
```

Platform and workload pipelines use separately scoped identities, reviewable
plans and environment approvals. Platform teams own shared governance and
networking; workload teams deploy approved HR-specific infrastructure; the
AgentOps pipeline releases the application and agent without managing the
shared foundation. Dev, staging and production infrastructure applies are
separate, with approvals before protected-environment changes. Follow
[deployment.md](deployment.md) for prerequisites, sequence and operational
checks. An AI gateway is optional: verify traffic-path support and need before
including it.

### 2.1 Overall AgentOps Reference Architecture

```mermaid
flowchart TB
    subgraph SRC["1. GitOps Source of Truth"]
        REPO["Git Repository<br/>AgentSpec YAML + Prompts + SKILL.md<br/>Tool Schemas + Eval Datasets + IaC"]
        COMP["AgentConfig Compiler & Linter<br/>JSON Schema + Policy Pre-flight + Quota Checks"]
        REPO --> COMP
    end

    subgraph ADAPT["2. Platform Adapter Layer"]
        AD_AZ["Azure Foundry Adapter<br/>azure.yaml / AzAPI + APIM Policy"]
        AD_AWS["AWS Bedrock / AgentCore Adapter<br/>TF/CFN + Config Bundle + Cedar Policy"]
        AD_GCP["GCP Agent Platform Adapter<br/>TF ignore_changes + ADK + Model Armor"]
        AD_LG["LangGraph Adapter<br/>langgraph.json + Assistants + Control Plane v2"]
        COMP --> AD_AZ
        COMP --> AD_AWS
        COMP --> AD_GCP
        COMP --> AD_LG
    end

    subgraph CICD["3. CI/CD, Quality & Provenance Control Plane"]
        PIPE["CI/CD Orchestrator<br/>GitHub Actions / Azure DevOps<br/>OIDC Keyless Federation"]
        EVAL["Eval & Red-Team Engine<br/>Golden Datasets + LLM-as-Judge<br/>PyRIT / Garak / Native Evals"]
        REG["Artifact & Provenance Store<br/>OCI Registry + SBOM/AIBOM + Cosign"]
        PIPE --> EVAL
        PIPE --> REG
    end

    AD_AZ --> PIPE
    AD_AWS --> PIPE
    AD_GCP --> PIPE
    AD_LG --> PIPE

    subgraph RUN["4. Target Runtime & Data Planes"]
        AZ["Microsoft Foundry<br/>Hosted & Prompt Agents<br/>APIM AI Gateway Canary"]
        AWS["AWS Bedrock & AgentCore<br/>Runtime + Gateway + Memory<br/>Cedar Policy + Config Bundles"]
        GCP["GCP Agent Platform<br/>Agent Runtime / Engine + ADK<br/>Agent Gateway + Model Armor"]
        LG["LangSmith Agent Server<br/>Cloud / Hybrid BYOC / Self-Hosted K8s<br/>Ingress Canary + Postgres/Redis"]
    end

    PIPE --> AZ
    PIPE --> AWS
    PIPE --> GCP
    PIPE --> LG

    subgraph XCU["5. Cross-Cutting Governance, Telemetry & Drift Plane"]
        ID["Identity & Secrets Plane<br/>2LO Workload ID + 3LO/OBO Token Vault<br/>KMS / CMK + PrivateLink / PSC"]
        OBS["Observability & FinOps Plane<br/>OTel GenAI Collector + BaggageSpanProcessor<br/>Token/Tool/Eval Cost Attribution"]
        DRIFT["Drift Reconciliation Engine<br/>Config Hash Diff + Model Sunset Check<br/>RAG Freshness + Online Eval Alerts"]
    end

    AZ --> OBS
    AWS --> OBS
    GCP --> OBS
    LG --> OBS
    OBS --> DRIFT
    DRIFT -. "Opens Drift PR / Triggers Rollback" .-> REPO
    ID --- AZ
    ID --- AWS
    ID --- GCP
    ID --- LG
```

### 2.2 End-to-End CI/CD Promotion, Canary & Drift Pipeline

```mermaid
flowchart LR
    PR["PR / Commit"] --> LINT["1. Lint & Validate<br/>Schema, SKILL.md,<br/>MCP Contracts, Secrets,<br/>IaC Plan, Quota Check"]
    LINT --> UNIT["2. Unit & Prompt Tests<br/>Mocked Tools, Graph<br/>Topology, Token Budgets,<br/>Structured Outputs"]
    UNIT --> BUILD["3. Build & Sign<br/>Locked Deps, OCI Digest,<br/>Config Bundle Hash,<br/>CycloneDX AIBOM + Cosign"]
    BUILD --> DEV["4. Auto Deploy: DEV<br/>Pinned Version / Preview<br/>Ephem. or Dev Endpoint"]
    DEV --> GATE["5. Eval & Safety Gates<br/>Golden Dataset + LLM Judge<br/>Trajectory & RAG Grounding<br/>Adversarial Red-Team Suite"]
    GATE -->|"Pass Thresholds"| APPR1["6. Tech Lead Approval<br/>Env Protection Rule"]
    GATE -->|"Fail"| BLOCK["Block Promotion +<br/>Report Trace Diffs"]
    APPR1 --> STAGE["7. Deploy: STAGE<br/>Promote Immutable Digest<br/>Soak + Shadow Traffic"]
    STAGE --> APPR2["8. Prod CAB / AI Gov<br/>2-Person Sign-Off +<br/>Audit Evidence Bundle"]
    APPR2 --> CANARY["9. Prod Canary Rollout<br/>5% -> 25% -> 50%<br/>Native Split or AI Gateway"]
    CANARY --> MON["10. Online OTel + Eval<br/>5xx, P99, Block Rate,<br/>Judge Score, Cost/Task"]
    MON -->|"SLOs Healthy"| PROMOTE["11. Promote 100%<br/>Retain N-1 Version"]
    MON -->|"SLO / Eval Breach"| ROLLBACK["Automated Rollback<br/>Revert Alias / Gateway<br/>to Pinned N-1"]
    PROMOTE --> DRIFT["12. Scheduled Drift Loop<br/>Live API vs Git Hash<br/>Model Sunset & RAG SLA"]
    DRIFT -->|"Drift Detected"| ALERT["Create Incident /<br/>Auto-Open Sync PR"]
```

---

## 3. Platform Deployment & Configuration Surface Comparison

### 3.1 Microsoft Foundry (Azure AI Foundry Agent Service)

* **Deployment Models:** Supports both declarative **Prompt Agents** (`kind: prompt` via `PromptAgentDefinition`, optionally backed by the managed Copilot harness) and containerized/source-packaged **Hosted Agents** (`kind: hosted`, container protocol `2.0.0`, `linux/amd64` OCI images). Unified `azure.yaml` (via `azd` CLI `>=1.36.0` + `azure.ai.agents` extension) supersedes the legacy split `agent.manifest.yaml` / `agent.yaml` format.
* **Control Plane vs. Data Plane APIs:**
  * *ARM Control Plane:* Foundry Account (`Microsoft.CognitiveServices/accounts`), Foundry Project (`accounts/projects`), Model Deployments (`accounts/deployments`), Connections (`projects/connections`), and Guardrails/RAI policies (`accounts/raiPolicies`).
  * *Foundry Data Plane:* Logical agents, versions, toolboxes, skills, and evaluations live on the project data-plane endpoint (`https://<account>.services.ai.azure.com/api/projects/<project>/agents?api-version=v1`, Entra audience `https://ai.azure.com`).
* **IaC Support:**
  * *Bicep / ARM:* Native support for base Foundry account/project/deployments/RAI policies; `azd ai agent init --infra=bicep` or `--infra=terraform` can synthesize or eject IaC under `./infra` (note: Terraform ejection currently has `network:` limitations).
  * *Terraform:* `azurerm` covers base resources (`azurerm_cognitive_account`, `azurerm_cognitive_account_project`, `azurerm_cognitive_deployment`, `azurerm_cognitive_account_rai_policy`), whereas logical hosted agents require `azapi_data_plane_resource` (`type = "Microsoft.Foundry/agents@v1"`, AzAPI `>= 2.9.0`) because `azurerm` lacks a hosted-agent resource.
* **Versioning, Aliases & Traffic Routing:**
  * Every definition update creates an immutable numbered agent version (`1`, `2`, ...); **Draft versions** (`draft-{timestamp}`) are also available in Preview without advancing release version numbers.
  * **Critical Routing Discrepancy (GA vs. Preview):** Official `manage-hosted-agent` and `configure-agent` GA docs state that Foundry Agent Endpoints (`agentEndpoint.versionSelector`) support **only one active version at 100% traffic** (`type: "FixedRatio", traffic_percentage: 100`, traffic splitting unsupported), whereas Microsoft's `deploy-hosted-agent-production` **Preview** guide documents multi-rule `FixedRatio` splits (e.g., `90%` / `10%`) via `azd ai agent endpoint update`. Until native percentage splitting reaches GA SLA parity across all regions/agent kinds, treat native `FixedRatio` splitting as Preview/unverified per tenant and place **Azure API Management (APIM) AI Gateway** (or Azure Front Door) in front of blue/green agent endpoints when strict GA-backed canary routing is required.
  * **Default Policy Pitfall:** Endpoints default to *Always use latest*; CI/CD must explicitly pin `version_selector` (`100%` to `N-1`) before creating a candidate version in production so testing does not shift live consumer traffic.
* **Environment Isolation:** Separate Azure Subscriptions or Resource Groups per environment (`dev`, `stage`, `prod`), each hosting an isolated Foundry Account/Project, ACR, Key Vault, and VNet (`peSubnet` + `agentSubnet` for BYO-VNet private networking).
* **Documented Limits & Operational Constraints:**
  * **Agent Service (fixed):** 128 registered tools per agent; 1,000 versions per agent; 10,000 files per agent/thread (512 MB max per file, 300 GB total across agent uploads, 2M tokens/file in vector stores); 100,000 messages per thread (1.5M chars/message).
  * **Concurrent Hosted Sessions (per subscription/region, adjustable via support):** 5,000 in East US 2; 2,000 in Canada Central, Japan East, North Central US, South Africa North, Southeast Asia, Sweden Central, West US 3; 1,000 in all other supported regions. Container idle timeout configurable 2–240 minutes (default 15m).
  * **Evaluations:** Max 100,000 rows per batch evaluation; 2 MB max per row; tenant/subscription/project rate limits.
  * **Guardrails & Flags:** Agent content-safety guardrails (tool call/response intervention points, PII, Task Adherence) and Foundry Skills (`azure.ai.skill`) remain marked **Preview** in current Microsoft Learn docs. **Azure OpenAI Groundedness detection (preview) retires April 30, 2027** — pipelines should standardize on Foundry Evaluations or custom grounding checks instead.

---

### 3.2 Amazon Bedrock (Classic Bedrock Agents & Amazon Bedrock AgentCore)

AWS provides two complementary agentic tiers in 2026: **Classic Amazon Bedrock Agents** (fully managed declarative orchestration) and **Amazon Bedrock AgentCore** (framework-agnostic modular runtime, gateway, memory, identity, Cedar policy, evaluations, and observability). Enterprise CI/CD typically standardizes on **AgentCore** for custom/LangGraph/Strands/ADK code while still supporting **Classic Bedrock Agents** for low-code declarative flows.

* **Control Plane vs. Data Plane APIs:**
  * *Classic Bedrock Agents:* `bedrock-agent` control plane (`CreateAgent`, `PrepareAgent`, `CreateAgentVersion`, `CreateAgentAlias`, `UpdateAgentAlias`) and `bedrock-agent-runtime` data plane (`InvokeAgent`).
  * *AgentCore:* Split control plane (`bedrock-agentcore-control`: `CreateAgentRuntime`, `CreateAgentRuntimeEndpoint`, `CreateGateway`, `CreatePolicyEngine`, `CreatePolicy`, `CreateConfigBundle`, `CreateABTest`) and data plane (`bedrock-agentcore`: `InvokeAgentRuntime`, `InvokeAgentRuntimeCommand`, `InvokeAgentRuntimeWithWebSocketStream`, `CreateEvent`, `RetrieveMemoryRecords`).
* **IaC Support:**
  * *Terraform (`hashicorp/aws`):* Mature resources for classic (`aws_bedrockagent_agent`, `aws_bedrockagent_agent_alias`, `aws_bedrockagent_knowledge_base`, `aws_bedrockagent_prompt`, `aws_bedrock_guardrail`) and AgentCore (`aws_bedrockagentcore_agent_runtime`, `aws_bedrockagentcore_gateway`, `aws_bedrockagentcore_gateway_target`, `aws_bedrockagentcore_memory`, `aws_bedrockagentcore_policy_engine`, `aws_bedrockagentcore_policy`, `aws_bedrockagentcore_api_key_credential_provider`).
  * *AWS CloudFormation / CDK & CLI:* Full CloudFormation nested stack patterns (`aws-samples/sample-agentic-ai-lifecycle-aws-native`) and the `agentcore` CLI (`agentcore create/add/deploy/status/eval`).
* **Versioning, Aliases & Traffic Routing:**
  * *Classic Bedrock Agents:* Mutable `DRAFT` version -> `PrepareAgent` -> immutable numbered version (`1`, `2`, ...) -> `AgentAlias` (`routingConfiguration` supports **at most 1 item**, i.e., no native multi-version weight split inside a single alias).
  * *AgentCore Runtime:* Every `UpdateAgentRuntime` creates an immutable numbered version (`V1`, `V2`, ...). The `DEFAULT` endpoint automatically tracks the latest version, while custom named endpoints (`dev`, `stage`, `prod`) remain pinned until `UpdateAgentRuntimeEndpoint` moves them.
  * *AgentCore Native A/B & Canary Routing:* **AgentCore Gateway** supports native **A/B Testing (`CreateABTest`)** in two modes: (1) **Configuration-Bundle A/B testing** (single Runtime receiving control vs. treatment prompt/model/parameter bundles via W3C Baggage headers and `BedrockAgentCoreContext.get_config_bundle()`) and (2) **Target-based routing** (splitting traffic across two separate Runtime endpoints/versions), tied directly to `OnlineEvaluationConfig` scores!
* **Environment Isolation:** AWS Organizations multi-account isolation (`dev`, `stage`, `prod` accounts) with Cross-Account ECR pulls or per-account ECR replication, distinct VPCs/PrivateLink endpoints, and per-environment AgentCore Gateways & Policy Engines.
* **Documented Limits & Operational Constraints:**
  * *Classic Bedrock Agents:* 1,000 agents/account; **10 aliases/agent (non-adjustable)**; 20 action groups/agent (adjustable); 2 KBs/agent (adjustable); **20,000 chars max in agent instructions (non-adjustable)**; `UpdateAgentAlias` 2 req/s; Bedrock Guardrails 100/account/region, **20 versions/guardrail (non-adjustable)**.
  * *AgentCore Runtime:* 5,000 active concurrent sessions in `us-east-1`/`us-west-2` (2,500 other regions, adjustable); 1,000 agents/account, 1,000 versions/agent, 10 endpoints/agent (all adjustable); V2 Docker image max **10 GB** (2 GB on V1; direct code ZIP max 250 MB compressed / 750 MB uncompressed); **4 KB total environment variable limit per agent (non-adjustable — critical constraint!)**; max hardware 8 vCPU / 32 GB (V2); sync timeout 15 min, streaming 60 min, async microVM max 8 hr (Instances compute max 14 days); data plane 1,000 TPS shared (adjustable), new session creation 25 TPS (adjustable), control-plane mutations 50 TPS (non-adjustable).
  * *AgentCore Gateway, Policy, Bundles, Evals, Registry:* Gateway: 1,000 gateways/acct, 100 targets/gateway, 1,000 tools/target, 15 min timeout, 200 TPS tool-call. Policy: 1,000 policy engines/acct/region, 1,000 policies/engine (10 KB/policy, **400 KB Cedar schema cap** per policy engine across all attached gateway tools). Config Bundles: 1,000 bundles/acct, 10,000 versions/bundle, 5 MB JSON payload. Evals: 1,000 online configs/acct, 1M evaluator input tokens/min, 1,200 evals/min (200 in Mumbai/Singapore), 5 active batch evals, max 500 sessions/batch eval. A/B Tests: max 1 active test per gateway, 2 treatments (control + 1 treatment). Agent Registry Skills: 5 MiB compressed / 50 MiB uncompressed ZIP, 100 KiB `SKILL.md` max.

---

### 3.3 Google Vertex AI Agent Builder / Gemini Enterprise Agent Platform

In April 2026 (Cloud Next '26), Google folded Vertex AI Agent Engine and related services into **Gemini Enterprise Agent Platform** (documentation uses both *Vertex AI Agent Engine* and *Agent Runtime* interchangeably). It spans **Agent Runtime / Engine** (Python-based ADK, LangGraph, custom containers, A2A), **Conversational Agents (Dialogflow CX)** for structured deterministic/playbook flows, **Vertex AI RAG Engine / Discovery Engine Data Stores**, **Agent Gateway**, **Agent Identity**, and **Model Armor**.

* **Control Plane vs. Data Plane APIs:**
  * `aiplatform.googleapis.com` (`ReasoningEngineService` v1 / v1beta1 for revisions/traffic; `MemoryBankService`; `VertexRagService`; `EvaluateInstances`/Gen AI Eval); `dialogflow.googleapis.com` for Conversational Agents; `modelarmor.googleapis.com` for prompt/response sanitization.
  * Data plane: `:query`, `:streamQuery`, `:bidiStreamQuery`, plus A2A (`sendMessage`, `getCard`).
* **IaC Support:**
  * *Terraform:* `google_vertex_ai_reasoning_engine` (`hashicorp/google >= 6.0`; `google-beta` required for `spec.agent_card`), `google_discovery_engine_data_store`, `google_dialogflow_cx_agent` (note: Dialogflow default start flow requires REST `PATCH` or `null_resource` workaround on first deploy).
  * **Critical Terraform Gotcha:** Terraform creates the Reasoning Engine as an infrastructure "shell" (managing IAM, buckets, identity, VPC/PSC, labels) and **must** specify `lifecycle { ignore_changes = [spec[0].class_methods, spec[0].container_spec, spec[0].source_code_spec, spec[0].deployment_spec, spec[0].agent_card] }`. Without this, a routine `terraform apply` overwrites ADK-deployed production code back to the placeholder! Also, changing `agent_identity` forces engine replacement (`deletion_policy = "FORCE"` needed if sessions exist).
  * *CLI / Deployment Modes:* `adk deploy agent_engine` or `agents-cli deploy` supporting 5 paths: in-memory object, local source files, Dockerfile, Artifact Registry container image (BYOC), or Developer Connect Git link. **Python-only** for Agent Engine/Runtime (`requirements.txt` pinned).
* **Versioning, Aliases & Traffic Routing:**
  * **Revisions & Traffic Splitting (Preview `v1beta1`):** Changing versioned fields creates an immutable revision. Unlike Foundry or classic Bedrock, **Agent Runtime supports whole-number percentage traffic splitting across active revisions** via `traffic_config` (`client.runtimes.update()` or Console *Govern -> Deployments -> Revisions -> Manage traffic*), enabling native canary rollouts (`10% -> 50% -> 100%`) and instant rollback to a prior active revision.
  * **Gotchas:** Default routing mode is *Always latest* unless explicit `traffic_config` is managed. Each agent defaults to keeping up to 100 revisions (configurable up to 950); auto-garbage collection deletes oldest *0%-traffic active* revisions during an update (if none exist at 0%, the update fails!). Changing an **Agent Gateway binding archives all existing revisions permanently** and requires 100% traffic on the latest revision first.
* **Environment Isolation:** Separate GCP Projects per environment (`dev`, `stage`, `prod`) inside VPC Service Controls (VPC-SC) perimeters, with Private Service Connect (PSC) interfaces for private tool egress through **Agent Gateway**.
* **Documented Limits & Operational Constraints:**
  * **Agent Runtime / Platform (per project/region):** 100 agent entities; 6,000 total revisions per project/region; **950 revisions max per agent (non-adjustable internal system limit)**; 10 write requests/min (`create/delete/update`); **90 `Query`/`StreamQuery` RPM default quota** (critical to request quota increase before load testing/prod!); 10 concurrent `BidiStreamQuery`/min; 60 A2A post requests/min; 1,000 Sandbox code execution RPM.
  * **Gen AI Evaluation Service:** 1,000 RPM/project/region; 20 concurrent evaluation runs/project/region; 60s request timeout (up to 2 min cold-start delay on first project call).
  * **Model Armor:** 1,200 QPM/project; cannot screen document uploads via Agent Platform integration and requires template in the same region. **Critical Safety Risk:** Agent Platform **fails open** (skips sanitization and processes request) if Model Armor is unreachable or errors in-region! Also, **Model Armor filter v1/v2 retire December 17, 2026** (must pin v4+).
  * **RAG Engine:** 60 RPM data-management APIs; 600 RPM `RetrievalContexts`; 3 concurrent `ImportRagFiles` requests/min; 10,000 files max per import request.

---

### 3.4 LangChain / LangGraph (LangSmith Deployment / Agent Server)

In 2025–2026, LangGraph Platform evolved into **LangSmith Deployment / LangSmith Agent Server**, available in three hosting topologies: **LangSmith Cloud** (GitHub-connected SaaS), **Hybrid / BYOC** (Control Plane in LangSmith SaaS, Data Plane Listener + K8s in customer VPC), and **Self-Hosted Enterprise Kubernetes** (both Control Plane `/api-host` and Data Plane in customer cluster).

* **Configuration & Packaging (`langgraph.json` + Assistants + Prompt Hub):**
  * `langgraph.json` declares `graphs` (module:object or factory function taking `RunnableConfig`), `source` (`kind: "uv"` with `uv.lock` for deterministic builds, preferred over loose `dependencies`), `python_version` (`3.11`/`3.12`/`3.13`) or `node_version` (`20`), `image_distro` (`wolfi` recommended), `store` (semantic embedding index + TTL), `checkpointer` (PostgreSQL default, Mongo, or custom + TTL/serde), `auth` (`langgraph_sdk.Auth`), `http` (custom FastAPI/Starlette app, CORS, route toggles), and `webhooks` (domain/HTTPS policies).
  * **Assistants API:** Separates *graph code* from *runtime configuration* (`prompts`, `model`, `tools` parameters). Each update creates an immutable **Assistant version** with instant pointer promotion/rollback (`PATCH` requires full payload!).
  * **Prompt Hub:** Git-like commits with mutable environment tags (`staging` and `production` reserved tags) and rollback history (`client.pull_prompt("name:production")`).
* **Control Plane vs. Data Plane APIs:**
  * *Control Plane (`v2/deployments`):* `POST /v2/deployments`, `GET /v2/deployments/{id}`, `GET .../revisions/{rev_id}` (poll until `DEPLOYED`), `PATCH /v2/deployments/{id}`, authenticated via `X-Api-Key` + `X-Tenant-Id`. Note: **`PATCH` with `resource_spec` replaces the entire object** (omitted fields revert to defaults!).
  * *Data Plane (Agent Server):* `/runs/*`, `/threads/*`, `/assistants/*`, `/store/*`, `/mcp`, `/a2a/*`, `/ok`.
* **IaC Support:**
  * *Kubernetes / Helm (Self-Hosted & Hybrid):* Official `langchain/langsmith` Helm chart with `config.deployment.enabled: true`, provisioning `listener`, `operator`, `host-backend`, and the **`LangGraphPlatform` CRD**, backed by **KEDA** queue-based autoscaling, PostgreSQL (checkpointer/store), and Redis. (Note: the standalone `langsmith-observability` Helm chart is **deprecated** — use standard OTel Collector pipelines instead.)
  * *Terraform:* No official Terraform provider resource for LangSmith Deployments; Terraform manages underlying EKS/AKS/GKE, RDS PostgreSQL, ElastiCache/Redis, ECR/ACR/GAR, and Helm releases, while CI/CD invokes the Control Plane REST API (`v2/deployments`) or `langgraph deploy`.
* **Versioning, Canary & Rollback Mechanics:**
  * Agent Server builds **asynchronous immutable revisions** (`langgraph build` + `docker push` for Hybrid/Self-Hosted, or GitHub build for Cloud).
  * **Critical Gaps & Workarounds:**
    1. **No native percentage canary routing** between Agent Server revisions inside a single deployment. Canary requires either (a) deploying two Agent Servers (`prod-blue`, `prod-green`) behind Kubernetes Ingress / Istio / Envoy / API Gateway weighted routing, or (b) running config-only canaries via **Assistant IDs** / **Prompt Hub tags** routed at the application gateway.
    2. **No single-click revision rollback API documented** on Agent Server deployments; rolling back code requires re-deploying the prior immutable OCI image tag/SHA via `PATCH /v2/deployments/{id}` (fast when DB already exists, though still incurs pod rollout delay) or flipping Ingress weights back to `prod-blue`.
* **Documented Limits & Operational Constraints:**
  * **Compute & Scaling:** Run concurrency per deployment = `queue_workers * N_JOBS_PER_WORKER` (default 10). Request concurrency scales horizontally with API server replicas. `resource_spec` CPU rounded to 0.1; CPU/memory limits default to 2x requests; Redis memory constrained to `512–16,384 MB` in `128 MB` increments.
  * **Usage/Ingestion Limits:** Plan-based API RPM and monthly trace ingestion caps at Workspace, Agent Environment ("Project"), and User scopes (traces exceeding limits are dropped).
  * **Flagged Uncertainties:** Maximum retained revisions per Agent Server deployment and maximum concurrent Agent Servers per self-hosted cluster are not formally published as hard service quotas in LangSmith Control Plane docs (governed by cluster K8s/DB capacity and subscription tier).

---

## 4. Cross-Platform Capability Matrix

| Capability Dimension | Microsoft Foundry (Azure) | AWS Bedrock Agents (Classic) | AWS Bedrock AgentCore | Google Vertex AI Agent Engine / Platform | LangChain / LangGraph (LangSmith Deployment) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Primary Execution Model** | Prompt (managed/Copilot harness) & Hosted (Docker container) | Fully managed declarative orchestration | Framework-agnostic microVMs / Instances + managed Gateway/Memory | Managed Python Runtime (ADK, LangGraph, BYOC container) + Dialogflow CX | Managed or Self-Hosted K8s Agent Server (`langgraph.json` + Postgres/Redis + KEDA) |
| **Native IaC Support** | Bicep/ARM + `azurerm` (base); `azapi_data_plane_resource` (agents) | CloudFormation, CDK, Terraform (`aws_bedrockagent_*`) | CloudFormation, CDK, Terraform (`aws_bedrockagentcore_*`) | Terraform `google_vertex_ai_reasoning_engine` (needs `ignore_changes`) | Terraform (infra/Helm) + Helm (`LangGraphPlatform` CRD) + Control Plane API `v2` |
| **Versioning Unit** | Immutable Agent Version (`1, 2, ...`) + Skill Version | `DRAFT` -> Immutable Numbered Version (`1, 2, ...`) | Immutable Runtime Version (`V1, V2, ...`) + Config Bundle Version | Immutable Runtime Revision (`v1beta1` preview) | Async Deployment Revision (image/commit) + Assistant Version + Prompt Commit |
| **Endpoint / Alias Model** | Single `agentEndpoint` with `versionSelector` | `AgentAlias` (up to 10/agent, non-adjustable) | Named Endpoints (`DEFAULT` + custom `prod`, `stage`, max 10 adj.) | Runtime resource + Revision traffic map | Deployment URL + Assistant IDs + Prompt Hub `:staging`/`:production` tags |
| **Native Canary / Traffic Split** | **Mixed / Preview** (GA docs mandate 100% `FixedRatio` to 1 version; `azd` Preview docs show multi-rule `FixedRatio` split; use APIM AI Gateway for GA SLA) | **No** (max 1 item in `routingConfiguration`; use API GW/Lambda) | **Yes** (Gateway A/B Testing: Config-Bundle baggage OR Target-based split) | **Yes (Preview `v1beta1`)** (Whole-number % split via `traffic_config`) | **No** at revision level (use K8s Ingress/Istio or Assistant routing) |
| **Instant Rollback** | Fast (`PATCH` `versionSelector` to `N-1`, 100%) | Fast (`UpdateAgentAlias` to `N-1`) | Fast (`UpdateAgentRuntimeEndpoint` or stop A/B test) | Fast (shift `traffic_config` to prior active revision; archived unrecoverable) | Config-only: Instant (Assistant/Prompt tag); Code: Slow (new revision or Ingress flip) |
| **Prompt Management** | Prompt Agent definition / `AgentConfig` in Git | `aws_bedrockagent_prompt` + `prompt_version` | Config Bundles (up to 10k versions, 5 MB JSON) + S3/Git | Code/ADK templates / Vertex Prompt Management | LangSmith Prompt Hub (commits + `:staging`/`:production` tags) + Assistants |
| **Agent Skills (`SKILL.md`)** | **Preview** (`azure.ai.skill` + `agentskills.io` pattern) | N/A natively (use Action Groups / Instructions) | **GA** (Harness Skills + AWS Agent Registry `SKILL.md` ZIPs, 5 MiB) | **GA** via ADK `SkillToolset` (`load_skill`, `run_skill_script`) | Framework-agnostic (mount/load `SKILL.md` in graph/tools) |
| **Tooling & MCP Support** | `azure.ai.toolbox`, OpenAPI, MCP, Code Interpreter | Action Groups (Lambda/OpenAPI), 20 max | **AgentCore Gateway** (Lambda, OpenAPI, Smithy, MCP + semantic tool search) | ADK Tools, Agent Registry, **Agent Gateway** (MCP egress) | Python/JS tools, native `/mcp` endpoint, custom Starlette routes |
| **Guardrails & Policy** | RAI Policies (input/output; tool call/response & egress **Preview**) | Bedrock Guardrails (100/acct, 20 versions, ApplyGuardrail) | Bedrock Guardrails + **AgentCore Policy (Cedar)** on Gateway | **Model Armor** (`CONTENT_AUTHZ`) + IAP (`REQUEST_AUTHZ`) — *fails open if down* | Custom middleware, LangGraph `@auth.on`, webhook URL policies, external guardrails |
| **Knowledge / RAG** | Azure AI Search connection, Foundry Vector Store | Bedrock Knowledge Bases (2/agent default, adj.) | External/Bedrock KBs + **AgentCore Memory** (episodic/semantic) | **Vertex RAG Engine** + Discovery Engine Data Stores + Memory Bank | LangGraph `BaseStore` (pgvector semantic index + TTL) + custom retrievers |
| **CI/CD CLI & API** | `azd ai agent`, `az rest`, `azure-ai-projects` SDK | AWS CLI / `boto3` (`bedrock-agent`) | `agentcore` CLI, `boto3` (`bedrock-agentcore-control`) | `adk deploy agent_engine`, `agents-cli`, `gcloud` | `langgraph` CLI (`dev`/`build`/`deploy`), Control Plane API `/v2/deployments` |
| **Eval & Red-Teaming** | Foundry Evaluations (GA) + AI Red Teaming Agent (Preview) | Bedrock Model/Agent Evaluation | **AgentCore Evaluations** (Online, Batch, Skill evals) + Dataset Gen | Vertex Gen AI Eval Service (1,000 RPM, Gemini 2.5 Flash judge) | LangSmith Evals, `openevals`, `agentevals`, Pytest/Vitest CI integrations |
| **Observability & OTel** | OTel (`AIProjectInstrumentor`) -> App Insights + Foundry Monitor | CloudWatch Logs / Bedrock Invocation Logs | Native OTel + ADOT -> **CloudWatch GenAI Observability** + Baggage | Default OTel on ADK -> **Cloud Trace** + BigQuery FinOps views | Native LangSmith Tracing + OTLP `/otel` ingestion/fan-out |
| **Agent Identity & Auth** | Entra Managed Identity + Project Connections (OBO) | IAM Execution Role (`bedrock:InvokeModel`) | **AgentCore Identity** (Workload ID + 2LO/3LO Token Vault) | **Agent Identity** (SPIFFE mTLS) + IAP + Secret Manager | `langgraph_sdk.Auth`, LangSmith Auth Service v2 (OAuth), K8s Workload ID |
| **Top Hard Limit / Gotcha** | GA vs Preview canary doc conflict; OAI Groundedness retires Apr 2027 | 10 aliases/agent; 20k instruction chars; 20 guardrail versions | **4 KB total env vars** on Runtime; 400 KB Cedar schema cap | **90 Query RPM default**; 950 revisions/agent; Model Armor fails open | `PATCH resource_spec` full-replace; no native code canary/1-click rollback |

---

## 5. Platform-Neutral Agent-Config-as-Code Specification & Adapters

### 5.1 Canonical `AgentSpec` YAML Schema (`agentops.orion.io/v1alpha1`)

To avoid vendor lock-in across heterogeneous cloud APIs while preserving platform-specific hardening, Orion Innovation uses a canonical declarative manifest (`agent.spec.yaml`) paired with environment overlays (`env/<env>.yaml`).

```yaml
# agent.spec.yaml — Canonical Platform-Neutral Agent Configuration
apiVersion: agentops.orion.io/v1alpha1
kind: AgentSpec
metadata:
  name: order-ops-concierge
  domain: customer-operations
  ownerTeam: commerce-ai-platform
  costCenter: CC-4820
  riskTier: medium # low | medium | high (maps to EU AI Act / CAB gating)
  version: "1.4.0"

spec:
  # 1. PROMPTS (immutable content-addressed references)
  prompts:
    system:
      source: ./prompts/system.md
      sha256: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
      maxTokens: 2500
    templates:
      escalationSummary:
        source: ./prompts/escalation.j2
        requiredVariables: ["order_id", "customer_tier", "policy_code"]
    promptRegistry:
      syncEnabled: true
      tagStrategy: "env-pointer" # maps to :staging / :production or ConfigBundle

  # 2. SKILLS (aligned with agentskills.io SKILL.md open specification)
  skills:
    progressiveDisclosure: true
    packages:
      - name: order-refund-policy
        path: ./skills/order-refund-policy/SKILL.md
        digest: "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
        allowedTools: ["orders-mcp:get_order", "orders-mcp:issue_refund"]
      - name: carrier-tracking
        gitRef: "https://github.com/orion-client/agent-skills.git//skills/carrier-tracking@v2.1.0"

  # 3. MODEL SELECTION & INFERENCE ROUTING
  model:
    primary:
      logicalTier: reasoning-balanced # resolved per platform in env overlay
      family: claude-sonnet-4-6 # or gpt-5.4-mini / gemini-2.5-flash
      pinnedVersion: "2026-05-01"
      parameters:
        temperature: 0.1
        maxOutputTokens: 4096
        reasoningEffort: medium
    fallback:
      - logicalTier: fast-standard
        family: gemini-2.5-flash
        triggerOn: ["429", "503", "timeout"]

  # 4. TOOLS & MCP SERVERS
  tools:
    mcpServers:
      - id: orders-mcp
        transport: streamable-http
        endpointRef: "${ORDERS_MCP_URL}"
        schemaRef: ./contracts/orders-mcp.json
        auth:
          mode: 3lo-user-delegated # 2lo-workload | 3lo-user-delegated | api-key
          oauthProviderRef: corporate-entra-oidc
          scopes: ["orders.read", "refunds.write"]
        timeoutSeconds: 15
        requiresHumanApproval:
          - toolName: issue_refund
            condition: "amount > 250"
    builtinTools:
      codeInterpreter:
        enabled: true
        sandboxNetwork: isolated
      browser:
        enabled: false

  # 5. GUARDRAILS & DETERMINISTIC POLICIES
  guardrails:
    contentSafety:
      interventionPoints: ["input", "tool_call", "tool_response", "output"]
      hate: medium
      violence: high
      selfHarm: high
      sexual: high
      promptInjectionShield: strict
      indirectAttackShield: strict
      failMode: closed # CRITICAL: enforce fail-closed wrapper if platform fails open
    piiProtection:
      mode: redact # redact | block | audit
      entities: ["CREDIT_CARD", "SSN", "EMAIL", "PHONE"]
    grounding:
      minimumFaithfulnessScore: 0.85
    egress:
      mode: allowlist-only
      allowedDomains:
        - "api.orders.internal.corp"
        - "tracking.carrier.example.com"
    toolAuthorization:
      engine: cedar
      mode: enforce # log-only | enforce
      policiesRef: ./policies/order-ops.cedar

  # 6. KNOWLEDGE SOURCES (RAG & MEMORY)
  knowledge:
    sources:
      - id: return-policy-kb
        type: hybrid-vector
        corpusRef: "${RETURN_POLICY_INDEX_ID}"
        embeddingModel: text-embedding-3-large
        embeddingDims: 3072
        chunking:
          strategy: semantic
          maxTokens: 512
          overlapTokens: 64
        retrieval:
          topK: 6
          rerank: true
          freshnessSlaHours: 24
    memory:
      shortTermCheckpointer:
        enabled: true
        ttlMinutes: 1440
      longTermSemanticStore:
        enabled: true
        strategies: ["user_preferences", "episodic_summary"]
        retentionDays: 90

  # 7. RUNTIME PARAMETERS & PROTOCOL SURFACE
  runtime:
    mode: container # container | declarative-managed
    entrypoint: "src.agent.app:compiled_graph"
    container:
      architecture: linux/amd64 # compiler maps to arm64 for AWS Graviton/AgentCore when configured
      cpu: "1.0"
      memory: "2Gi"
      minReplicas: 2
      maxReplicas: 20
      idleSessionTimeoutMinutes: 15
      maxSessionLifetimeHours: 8
    protocols:
      - type: responses
        version: "2.0.0"
      - type: a2a
        agentCardRef: ./contracts/agent-card.json
    env:
      LOG_FORMAT: json
      OTEL_TRACES_EXPORTER: otlp
      OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT: "false" # PII compliance default
    secrets:
      - envVar: ERP_CLIENT_SECRET
        secretRef: "vault://agentops/order-ops/erp-client-secret"

  # 8. QUALITY, EVAL & ROLLOUT POLICIES
  evaluation:
    goldenDatasetRef: "datasets/order-ops-golden-v3.jsonl"
    redTeamProfile: "owasp-asi-2026-standard"
    gates:
      taskCompletionMin: 0.90
      toolSelectionAccuracyMin: 0.95
      groundednessMin: 0.88
      safetyBlockComplianceMin: 0.99
      maxLatencyP95Ms: 4500
      maxCostPerTaskUsd: 0.045
  rollout:
    strategy: canary # pinned-blue-green | canary
    steps:
      - weightPercent: 5
        soakMinutes: 30
      - weightPercent: 25
        soakMinutes: 60
      - weightPercent: 100
    autoRollback:
      errorRatePercentMax: 1.5
      p99LatencyMsMax: 7000
      onlineEvalScoreDropMax: 0.05
      costPerTaskSpikeMultiplier: 2.0
```

**Environment Overlay Example (`env/prod.yaml`):**

```yaml
apiVersion: agentops.orion.io/v1alpha1
kind: AgentEnvironmentOverlay
metadata:
  environment: prod
spec:
  targetPlatform: aws-agentcore # azure-foundry | aws-bedrock | aws-agentcore | gcp-vertex | langgraph
  platformBinding:
    awsAccountId: "111122223333"
    region: "us-east-1"
    vpcId: "vpc-0abc123prod"
    kmsKeyArn: "arn:aws:kms:us-east-1:111122223333:key/9999"
    endpointName: "prod"
  modelOverrides:
    primary:
      modelId: "global.anthropic.claude-sonnet-4-6"
      provisionedThroughputArn: "arn:aws:bedrock:us-east-1:111122223333:provisioned-model/xyz"
  runtimeOverrides:
    minReplicas: 4
    maxReplicas: 50
    observabilitySamplingRate: 0.05 # 5% steady-state online eval; 100% during canary
  approvals:
    requiredReviewers: 2
    cabTicketRequired: true
```

### 5.2 Per-Platform Adapter Mapping & Lossy-Translation Guards

A lightweight CLI compiler (`agentctl compile --spec agent.spec.yaml --overlay env/prod.yaml --target <platform>`) validates invariants and generates native IaC + deployment payloads. **Crucial rule:** if a target platform cannot enforce a declared `AgentSpec` control natively, the adapter either provisions a compensating wrapper or fails compilation with an explicit policy diagnostic—never silently ignoring safety/canary controls.

| `AgentSpec` Section | Microsoft Foundry Adapter | AWS Bedrock & AgentCore Adapter | Google Vertex AI / Agent Platform Adapter | LangChain / LangGraph Adapter |
| :--- | :--- | :--- | :--- | :--- |
| **`prompts`** | Inline `instructions` in `PromptAgentDefinition` or mounted into hosted container; hash stamped on `metadata`. | **Classic:** `aws_bedrockagent_prompt` + `prompt_version` (warns if `>20k` chars). **AgentCore:** Emits **Configuration Bundle** JSON (`system_prompt` + templates) to bypass 4 KB env limit. | Loaded into ADK `LlmAgent(instruction=...)` from immutable build package + optional Vertex Prompt resource. | Pushed to **LangSmith Prompt Hub** with commit SHA + promoted `:staging`/`:production` tags, or Assistant config payload. |
| **`skills`** | Generates `azure.ai.skill` service blocks (validating unquoted YAML frontmatter & `^[a-z0-9-]+$`) + `agentCard.skills`. | Packages `SKILL.md` directories into `< 5 MiB` ZIPs for **AWS Agent Registry** or S3/Git refs in AgentCore harness. | Generates ADK `SkillToolset` loader pointing to bundled `skills/` inside container/source artifact. | Bundles `skills/` directory into OCI image; attaches progressive-disclosure tool loader to graph state. |
| **`model`** | Maps `logicalTier` to `azure.ai.project.deployments[]` SKU + `AZURE_AI_MODEL_DEPLOYMENT_NAME`. | Maps to Bedrock Foundation Model / Inference Profile ID + optional Provisioned Throughput ARN in IAM/Runtime. | Maps to Gemini model string + Vertex Endpoint / Provisioned Throughput in ADK config. | Maps to LangChain `init_chat_model` config inside **Assistant** configuration + model router fallback node. |
| **`tools`** | Emits `azure.ai.connection` + `azure.ai.toolbox` (fails if `>128` tools). HITL mapped to container tool-approval middleware. | **Classic:** Lambda/OpenAPI Action Groups (`<=20`). **AgentCore:** `aws_bedrockagentcore_gateway` + `gateway_target` (MCP/Lambda/OpenAPI) with semantic tool search. | Registers internal MCP tools in **Agent Registry** + configures **Agent Gateway** egress targets + ADK `FunctionTool`. | Exposes/consumes MCP via `/mcp` + binds tool nodes in graph; HITL implemented via LangGraph `interrupt()`. |
| **`guardrails`** | Emits `azurerm_cognitive_account_rai_policy` + Foundry egress rules; injects app-layer groundedness check (pre-2027 retirement). | Emits `aws_bedrock_guardrail` + **AgentCore Policy** (`aws_bedrockagentcore_policy` Cedar rules on Gateway, checks `<400 KB` schema). | Generates **Model Armor** v4+ template + `CONTENT_AUTHZ` / `REQUEST_AUTHZ` Gateway Service Extensions + **emits fail-closed client wrapper**! | Generates NeMo/Lakera/Guardrails middleware node + `@auth.on` authorization handler + `webhooks.url` allowlists. |
| **`knowledge`** | Emits `CognitiveSearch` connection + `memoryStores` options (`chatSummary`, `userProfile`, TTL). | Emits `aws_bedrockagent_knowledge_base` + `aws_bedrockagentcore_memory` (up to 6 memory strategies/resource). | Emits `google_discovery_engine_data_store` / RAG Engine corpus + Agent Platform Memory Bank & Sessions. | Generates `langgraph.json` `store.index` (`embed`, `dims`, `fields`) + `ttl` + `checkpointer` Postgres TTL/serde settings. |
| **`runtime`** | Emits `azure.yaml` (`azure.ai.agent` `kind: hosted`, `linux/amd64`) + `azapi_data_plane_resource` (`Microsoft.Foundry/agents@v1`). | Emits `aws_bedrockagentcore_agent_runtime` (V2 ARM64 image `<=10 GB`, lifecycle timeouts, enforces `<4 KB` env var budget). | Emits `google_vertex_ai_reasoning_engine` TF (auto-injecting `lifecycle.ignore_changes`) + `adk deploy agent_engine` manifest. | Generates `langgraph.json` (`source.kind: "uv"`, `image_distro: "wolfi"`) + Control Plane `v2/deployments` full `resource_spec` payload. |
| **`rollout.canary`** | **Dual Mode:** Emits `azure.yaml` `FixedRatio` split where Preview flag enabled, OR **Azure APIM AI Gateway** weighted backend policy across blue/green endpoints for GA SLA. | Emits AgentCore Gateway **`CreateABTest`** (Config-Bundle or Target-based) + `OnlineEvaluationConfig` (100% sampled). | Emits `v1beta1` `traffic_config` update sequence (`10% -> 25% -> 100%`) + `query` direct-revision smoke check. | **Compensating Control:** Emits **K8s Gateway API / Istio `VirtualService`** weighted traffic split across `blue`/`green` Agent Server deployments. |

---

## 6. CI/CD Pipeline Stages (Detailed Specification)

### Stage 1: Lint & Static Validation (PR Trigger)
* **Config & Skill Validation:** Validate `agent.spec.yaml` against the `AgentSpec` JSON Schema; verify `sha256` digests match prompt files in Git; validate every `SKILL.md` frontmatter against `agentskills.io` constraints (`name` regex `^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`, <= 64 chars, unquoted for Foundry compatibility, `description` <= 1024 chars).
* **Platform Quota Pre-Flight:** Adapter runs static bounds checks *before* any cloud API call (e.g., AgentCore env vars `<= 4 KB`, Bedrock classic instructions `<= 20,000` chars, Foundry tools `<= 128`, AgentCore skill ZIP `<= 5 MiB`, Cedar policy `<= 10 KB`).
* **Contract, Supply-Chain & Secret Scanning:** Lint OpenAPI/MCP JSON schemas (reject ambiguous or typosquatted tool names per OWASP ASI02); run `gitleaks`/`trufflehog` on prompts, skills, and env overlays; run `tflint`, `checkov`/`tfsec`, `bicep build`, and `terraform plan` (posted as PR comment).

### Stage 2: Unit & Prompt Tests (PR Trigger)
* **Deterministic Graph & Tool Unit Tests:** Run `pytest` / `vitest` using deterministic mock LLM responses (`FakeListChatModel` / recorded HTTP fixtures) to verify state-machine transitions, max-recursion bounds, error-handling fallbacks, tool argument serialization, and Pydantic output schemas.
* **Prompt Invariant & Token-Budget Tests:** Assert rendered system prompts remain within `prompts.system.maxTokens`, required Jinja/template variables resolve without undefined keys, mandatory compliance disclaimers exist, and zero forbidden secret patterns or PII literals appear in few-shot examples.

### Stage 3: Build, AIBOM & Cryptographic Provenance (Merge to `main` / Release Candidate)
* **Hermetic Dependency Locking:** Build exclusively from frozen lockfiles (`uv export --frozen`, `npm ci`, pinned `requirements.txt`).
* **Immutable Artifact Packaging:**
  * *Containers:* Build `linux/amd64` (Foundry, standard K8s) or `linux/arm64` (AWS AgentCore Graviton) using hardened Wolfi/distroless bases; push by immutable `@sha256` digest to ACR / ECR / Artifact Registry.
  * *Config Bundles & Skills:* Package immutable Config Bundle JSON (AgentCore), prompt commits (LangSmith), and skill archives with SHA-256 checksums.
* **Vulnerability Scan & CycloneDX AIBOM:** Scan image with Trivy/Grype (fail on Critical/High CVEs); generate **CycloneDX v1.6+ SBOM + AIBOM** enumerating foundation model IDs/versions, prompt SHA-256s, skill digests, MCP endpoint contracts, and guardrail policy versions; sign image and attestation via **Sigstore Cosign** (keyless OIDC).

### Stage 4: Deploy to Dev (Automated on Merge)
* Provision/update shared Dev IaC only if `infra/` changed.
* Deploy candidate artifact to `dev` alias/endpoint (or ephemeral PR preview Agent Server in LangSmith via Control Plane `POST /v2/deployments`).
* Execute readiness & protocol smoke test (`/ok`, `:streamQuery`, `responses` / `a2a` agent card check) targeting the exact candidate version.

### Stage 5: Eval Gates (Golden Datasets & LLM-as-Judge) & Safety/Red-Team Checks
* **Tiered Evaluation Strategy (Cost & Speed Control):**
  * *PR Fast Gate:* 25–50 curated high-signal smoke cases run deterministically + lightweight judge (`gpt-5.4-mini` / `gemini-2.5-flash` / `claude-haiku`) to catch regressions quickly.
  * *Stage/Prod Promotion Gate:* Full Golden Dataset (300–2,000+ cases) + regression bank of historical prod failures.
* **Evaluation Dimensions:**
  * *Deterministic:* Tool name/argument exact/schema match, state invariants, latency/token ceiling.
  * *Trajectory & Skill Selection:* `agentevals` trajectory match, AWS `Builtin.SkillSelectionAccuracy`, Foundry `builtin.task_adherence`.
  * *RAG & Groundedness:* Context Recall, Context Precision, Faithfulness/Groundedness (note: prefer Foundry Evaluations / Ragas / DeepEval over retiring Azure OpenAI Groundedness filter).
  * *Calibrated LLM-as-Judge:* Pin exact judge model version and temperature `0`; periodically calibrate judge scores against human-annotated golden subset (target Cohen's κ >= 0.80); evaluate **paired non-inferiority** against current `prod` baseline rather than fragile single-run absolute thresholds.
* **Safety & Adversarial Red-Teaming:**
  * Automated attack probes mapped to **OWASP Agentic Top 10 (2026)**: direct & indirect prompt injection via RAG context (ASI01), unauthorized tool-chaining & argument injection (ASI02), privilege escalation across OBO scopes (ASI03), code-interpreter escape (ASI05), and PII/system-prompt exfiltration.
  * Tooling: **Microsoft Foundry AI Red Teaming Agent** (`data_source.scenario="red_team"`, strategies like Flip, Base64, IndirectJailbreak), **NVIDIA Garak**, **PyRIT**, **Promptfoo**, plus Cedar static validation (`FAIL_ON_ANY_FINDINGS`) and `ApplyGuardrail` / Model Armor policy dry-runs.

### Stage 6: Deploy to Stage & Prod (Pinned Promotion)
* **Never rebuild in Stage or Prod:** Consume the exact signed OCI `@sha256`, wheel hash, and prompt/config bundle hash validated in Dev.
* **Production Version Pinning Protocol:**
  1. Verify production endpoint/alias is explicitly pinned to current version `N-1` (never left on *Always use latest* / `DEFAULT`).
  2. Register candidate version `N` without routing consumer traffic to it (`0%` active traffic).
  3. Run direct-version synthetic smoke tests (e.g., Vertex query targeting revision `N`, Foundry `--version N`, AgentCore dedicated test endpoint).

### Stage 7: Canary Rollout & Automated Rollback
* **Shadow / Dark-Traffic Phase (Optional for High-Risk):** Replay anonymized production inputs asynchronously against `N` in Stage/shadow endpoint; compare tool-call divergence and cost before exposing live users.
* **Progressive Canary Steps:** Shift `5% -> 25% -> 50% -> 100%` using native routing (Vertex `v1beta1` `traffic_config`, AgentCore Gateway `create_ab_test` + online evals) or AI Gateway / Ingress weighted routing (Azure APIM for Foundry, Istio/Envoy Gateway API for LangGraph). Sticky session hashing ensures a single conversation/thread stays pinned to one version!
* **Automated Rollback Triggers:** Watchdog monitors 5-minute rolling windows of OTel + Online Eval metrics:
  * HTTP 5xx / tool execution failure rate `> 1.5%`
  * P99 turn latency `> threshold`
  * Guardrail false-positive block spike or safety violation `> 0`
  * Online judge score drops `> 0.05` below baseline `N-1`
  * Token/cost-per-task spikes `> 2.0x` baseline (detects infinite tool loops / ASI08)
  * *Action:* Immediately execute `100%` traffic revert to pinned `N-1` (`FixedRatio 100%`, `UpdateAgentAlias`, Vertex `traffic_config`, or Gateway weight revert) and quarantine candidate version `N`.

### Stage 8: Drift Detection & Reconciliation
Agent systems suffer four distinct drift vectors compared to classic apps:

1. **Configuration Drift:** Someone edits a system prompt, model temperature, or endpoint pin in the Foundry Portal, AWS Console, or LangSmith UI.
   * *Detection:* Scheduled reconciliation job (every 1–4 hours) + cloud audit-event triggers (EventBridge / Azure Activity Log / GCP Cloud Audit Logs / LangSmith Webhooks) compare live control-plane/data-plane JSON exports + `terraform plan -detailed-exitcode` against Git `AgentSpec` SHA-256.
2. **Model & Guardrail Drift:** Cloud providers silently deprecate model snapshots or retire safety filters (e.g., GCP Model Armor v1/v2 retiring Dec 17, 2026; Azure OAI Groundedness retiring Apr 30, 2027).
   * *Detection:* Adapter deprecation registry check during nightly pipeline + automated GitHub/ADO issue/PR generation.
3. **Knowledge / RAG Drift:** Vector indexes grow stale, upstream SharePoint/S3/Confluence docs change format, or retrieval relevance decays.
   * *Detection:* Track corpus ingestion timestamp vs. `freshnessSlaHours`, embedding model fingerprint check, and online context-precision sampling.
4. **Behavioral & Cost Drift:** User input distributions shift over time, degrading groundedness or inflating reasoning-token spend.
   * *Detection:* Continuous sampled online evaluations (Foundry Continuous Eval, AgentCore Online Evaluations, LangSmith Online Evaluators) triggering drift alerts and harvesting anonymized failing traces into candidate regression test cases.

---

## 7. CI/CD Pipeline Skeletons

### 7.1 GitHub Actions Workflow Skeleton (`.github/workflows/agentops-cicd.yml`)

```yaml
name: agentops-cicd
on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  workflow_dispatch:
    inputs:
      target_env:
        type: choice
        options: [stage, prod]
      rollback_to_version:
        type: string
        required: false

permissions:
  contents: read
  id-token: write       # Keyless OIDC for Azure, AWS, GCP & Sigstore Cosign
  security-events: write

concurrency:
  group: agentops-${{ github.ref }}
  cancel-in-progress: false # Never cancel an in-flight prod promotion/rollback

jobs:
  # ------------------------------------------------------------------
  # 1. LINT, SCHEMA VALIDATION, QUOTA CHECKS & SECRET SCAN
  # ------------------------------------------------------------------
  lint-validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: gitleaks/gitleaks-action@v2
      - name: Validate AgentSpec, SKILL.md, MCP Contracts & Platform Quotas
        run: |
          agentctl validate --spec agent.spec.yaml --all-overlays
          agentctl compile --spec agent.spec.yaml --overlay env/prod.yaml --dry-run
      - name: Lint & Plan IaC (Terraform / Bicep)
        run: |
          tflint --recursive infra/
          checkov -d infra/ --quiet

  # ------------------------------------------------------------------
  # 2. DETERMINISTIC UNIT, GRAPH & PROMPT TESTS
  # ------------------------------------------------------------------
  unit-prompt-tests:
    needs: lint-validate
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run Graph, Tool Contract & Prompt Invariant Tests
        run: |
          uv sync --frozen
          uv run pytest tests/unit tests/prompts -q --junitxml=reports/unit.xml

  # ------------------------------------------------------------------
  # 3. BUILD IMMUTABLE ARTIFACT, AIBOM & SIGN (Main branch only)
  # ------------------------------------------------------------------
  build-and-sign:
    if: github.event_name == 'push'
    needs: unit-prompt-tests
    runs-on: ubuntu-latest
    outputs:
      image_digest: ${{ steps.build.outputs.digest }}
      bundle_sha256: ${{ steps.bundle.outputs.sha256 }}
    steps:
      - uses: actions/checkout@v4
      - name: OIDC Auth (Example: GCP WIF / AWS IAM / Azure OIDC)
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ vars.CI_BUILD_ROLE_ARN }}
          aws-region: ${{ vars.AWS_REGION }}
      - id: build
        name: Build OCI Image & Push by Digest
        run: |
          # Example: linux/arm64 for AgentCore or linux/amd64 for Foundry/K8s
          docker buildx build --platform linux/amd64 --push \
            -t ${{ vars.REGISTRY }}/order-ops:${{ github.sha }} .
          echo "digest=sha256:$(crane digest ${{ vars.REGISTRY }}/order-ops:${{ github.sha }})" >> "$GITHUB_OUTPUT"
      - id: bundle
        name: Compile Platform Config Bundles & Generate CycloneDX AIBOM
        run: |
          agentctl bundle --spec agent.spec.yaml --out dist/bundle.json
          agentctl aibom --spec agent.spec.yaml --image-digest "${{ steps.build.outputs.digest }}" --out dist/aibom.cdx.json
          echo "sha256=$(sha256sum dist/bundle.json | awk '{print $1}')" >> "$GITHUB_OUTPUT"
      - name: Scan & Sign Image + Attestation (Cosign)
        run: |
          trivy image --exit-code 1 --severity CRITICAL,HIGH "${{ vars.REGISTRY }}/order-ops@${{ steps.build.outputs.digest }}"
          cosign sign --yes "${{ vars.REGISTRY }}/order-ops@${{ steps.build.outputs.digest }}"
          cosign attest --yes --predicate dist/aibom.cdx.json --type cyclonedx "${{ vars.REGISTRY }}/order-ops@${{ steps.build.outputs.digest }}"

  # ------------------------------------------------------------------
  # 4. DEPLOY DEV + OFFLINE EVAL & RED-TEAM SAFETY GATES
  # ------------------------------------------------------------------
  deploy-dev-and-eval:
    needs: build-and-sign
    environment: dev
    runs-on: ubuntu-latest
    outputs:
      candidate_version: ${{ steps.deploy.outputs.version }}
    steps:
      - uses: actions/checkout@v4
      - id: deploy
        name: Deploy Immutable Candidate to Dev
        run: |
          agentctl deploy --env dev --image-digest "${{ needs.build-and-sign.outputs.image_digest }}" \
            --bundle-sha "${{ needs.build-and-sign.outputs.bundle_sha256 }}" --pin-endpoint
      - name: Run Golden Dataset Eval Gate (Trajectory + Groundedness + Judge)
        run: |
          agentctl eval run --env dev --dataset datasets/order-ops-golden-v3.jsonl \
            --baseline-env prod --enforce-thresholds
      - name: Run Adversarial Red-Team Suite (OWASP ASI 2026)
        run: |
          agentctl redteam run --env dev --profile owasp-asi-2026-standard --fail-on-breach

  # ------------------------------------------------------------------
  # 5. DEPLOY STAGE (Approval via GitHub Environment) + SOAK
  # ------------------------------------------------------------------
  deploy-stage:
    needs: [build-and-sign, deploy-dev-and-eval]
    environment: stage
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Promote Digest to Stage & Run Shadow/Soak Verification
        run: |
          agentctl deploy --env stage --image-digest "${{ needs.build-and-sign.outputs.image_digest }}" \
            --smoke-test --soak-minutes 15

  # ------------------------------------------------------------------
  # 6. DEPLOY PROD CANARY -> OBSERVE -> PROMOTE OR AUTO-ROLLBACK
  # ------------------------------------------------------------------
  deploy-prod-canary:
    needs: [build-and-sign, deploy-stage]
    environment: production # Enforces 2-person approval + deployment branch rule
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Record Pinned Production Baseline Version (N-1)
        id: preflight
        run: |
          echo "prev_version=$(agentctl endpoint get-pinned --env prod)" >> "$GITHUB_OUTPUT"
          agentctl endpoint ensure-pinned --env prod
      - name: Register Candidate Version N at 0% & Smoke Test Direct Version
        id: register
        run: |
          echo "cand_version=$(agentctl deploy --env prod --image-digest "${{ needs.build-and-sign.outputs.image_digest }}" --no-route)" >> "$GITHUB_OUTPUT"
          agentctl smoke-test --env prod --version "${{ steps.register.outputs.cand_version }}"
      - name: Progressive Canary (5% -> 25% -> 100%) with Automated Rollback
        run: |
          trap 'agentctl rollback --env prod --to-version "${{ steps.preflight.outputs.prev_version }}"' ERR
          agentctl canary shift --env prod --version "${{ steps.register.outputs.cand_version }}" --percent 5 --watch-minutes 30
          agentctl canary shift --env prod --version "${{ steps.register.outputs.cand_version }}" --percent 25 --watch-minutes 60
          agentctl canary shift --env prod --version "${{ steps.register.outputs.cand_version }}" --percent 100
```

**Scheduled Drift Detection Skeleton (`.github/workflows/agentops-drift.yml`):**

```yaml
name: agentops-drift-reconciliation
on:
  schedule:
    - cron: "0 */2 * * *" # Every 2 hours
  workflow_dispatch:

permissions:
  contents: write
  pull-requests: write
  id-token: write

jobs:
  detect-drift:
    strategy:
      matrix:
        env: [stage, prod]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Check IaC State, Live Agent Data-Plane Hash, Model Sunsets & RAG SLA
        run: |
          agentctl drift check --env ${{ matrix.env }} --spec agent.spec.yaml \
            --check-iac --check-live-prompts --check-model-deprecations --check-kb-sla \
            --out drift-report-${{ matrix.env }}.json
      - name: Alert & Open Remediation Issue/PR on Drift
        if: failure()
        run: |
          agentctl drift notify --report drift-report-${{ matrix.env }}.json --open-pr-if-safe
```

### 7.2 Azure DevOps Pipeline Skeleton (`azure-pipelines.yml`)

```yaml
trigger:
  branches:
    include: [main]

pr:
  branches:
    include: [main]

pool:
  vmImage: ubuntu-latest

stages:
  - stage: Validate_And_UnitTest
    displayName: "1. Lint, Quota Check & Unit/Prompt Tests"
    jobs:
      - job: StaticAndUnit
        steps:
          - script: |
              agentctl validate --spec agent.spec.yaml --all-overlays
              uv sync --frozen && uv run pytest tests/unit tests/prompts -q
            displayName: "Validate Spec, SKILL.md, Quotas & Unit Tests"
          - task: AzureCLI@2
            displayName: "IaC What-If / Terraform Plan"
            inputs:
              azureSubscription: "ado-wif-foundry-nonprod" # Workload Identity Federation
              scriptType: bash
              scriptLocation: inlineScript
              inlineScript: |
                terraform -chdir=infra plan -detailed-exitcode -out=tfplan || true

  - stage: Build_And_Sign
    displayName: "2. Build Container, Bundle & CycloneDX AIBOM"
    dependsOn: Validate_And_UnitTest
    condition: and(succeeded(), eq(variables['Build.SourceBranch'], 'refs/heads/main'))
    jobs:
      - job: PackageArtifact
        steps:
          - task: AzureCLI@2
            displayName: "Build & Push Immutable Digest to ACR"
            inputs:
              azureSubscription: "ado-wif-acr-build"
              scriptType: bash
              scriptLocation: inlineScript
              inlineScript: |
                az acr login --name $(ACR_NAME)
                docker build --platform linux/amd64 -t $(ACR_LOGIN)/order-ops:$(Build.BuildId) .
                docker push $(ACR_LOGIN)/order-ops:$(Build.BuildId)
                DIGEST=$(az acr repository show -n $(ACR_NAME) --image order-ops:$(Build.BuildId) --query digest -o tsv)
                echo "##vso[task.setvariable variable=IMAGE_DIGEST;isOutput=true]$DIGEST"
                agentctl aibom --spec agent.spec.yaml --image-digest "$DIGEST" --out $(Build.ArtifactStagingDirectory)/aibom.cdx.json
            name: buildStep
          - publish: $(Build.ArtifactStagingDirectory)
            artifact: release-manifest

  - stage: Dev_Eval_And_RedTeam
    displayName: "3. Deploy Dev & Run Eval/Safety Gates"
    dependsOn: Build_And_Sign
    variables:
      IMAGE_DIGEST: $[ stageDependencies.Build_And_Sign.PackageArtifact.outputs['buildStep.IMAGE_DIGEST'] ]
    jobs:
      - deployment: DeployDev
        environment: "agentops-dev"
        strategy:
          runOnce:
            deploy:
              steps:
                - task: AzureCLI@2
                  inputs:
                    azureSubscription: "ado-wif-foundry-dev"
                    scriptType: bash
                    scriptLocation: inlineScript
                    inlineScript: |
                      agentctl deploy --env dev --image-digest "$(IMAGE_DIGEST)" --pin-endpoint
                      agentctl eval run --env dev --dataset datasets/order-ops-golden-v3.jsonl --enforce-thresholds
                      agentctl redteam run --env dev --profile owasp-asi-2026-standard --fail-on-breach

  - stage: Deploy_Stage
    displayName: "4. Stage Soak (Gated by ADO Environment Check)"
    dependsOn: Dev_Eval_And_RedTeam
    jobs:
      - deployment: StageRollout
        environment: "agentops-stage" # Configure ADO Approval + Business Hours Check
        strategy:
          runOnce:
            deploy:
              steps:
                - script: agentctl deploy --env stage --image-digest "$(IMAGE_DIGEST)" --smoke-test

  - stage: Deploy_Prod_Canary
    displayName: "5. Prod Canary & Auto-Rollback"
    dependsOn: Deploy_Stage
    jobs:
      - deployment: ProdCanary
        environment: "agentops-prod" # Configure 2-Approver CAB + Invoke REST Check
        strategy:
          runOnce:
            deploy:
              steps:
                - task: AzureCLI@2
                  displayName: "Pin N-1, Register N, Shift APIM/Endpoint Canary"
                  inputs:
                    azureSubscription: "ado-wif-foundry-prod"
                    scriptType: bash
                    scriptLocation: inlineScript
                    inlineScript: |
                      PREV=$(agentctl endpoint get-pinned --env prod)
                      CAND=$(agentctl deploy --env prod --image-digest "$(IMAGE_DIGEST)" --no-route)
                      agentctl smoke-test --env prod --version "$CAND"
                      agentctl canary shift --env prod --version "$CAND" --percent 10 --watch-minutes 30 \
                        || agentctl rollback --env prod --to-version "$PREV"
                      agentctl canary shift --env prod --version "$CAND" --percent 100 \
                        || agentctl rollback --env prod --to-version "$PREV"
```

---

## 8. Promotion & Approval Workflow

Enterprise governance requires separating **Artifact Creation**, **Quality Verification**, and **Traffic Exposure**:

| Transition | Trigger / Gatekeeper | Mandatory Evidence Required | Automation Level | Rollback / Escape Hatch |
| :--- | :--- | :--- | :--- | :--- |
| **PR -> `main`** | Automated PR Checks + 1 Peer Code/Prompt Reviewer | Schema valid, 0 leaked secrets, unit/prompt pass, PR fast-eval delta >= `-0.02`, IaC plan clean | Automated checks + human PR merge | Reject/fix PR |
| **`main` -> Dev** | Post-merge build & sign | Trivy clean, CycloneDX AIBOM attached, Cosign signature verified | Fully automated | Re-deploy previous `main` commit |
| **Dev -> Stage** | Automated Eval & Red-Team Gate + Tech Lead Approval (for `medium`/`high` risk) | Full golden dataset pass, statistical non-inferiority vs `prod`, 0 red-team breaches (OWASP ASI01–10) | Gate automated; approval configurable by `riskTier` | Halt promotion; attach trace report |
| **Stage -> Prod Canary** | Change Advisory / AI Governance 2-Person Approval (GitHub/ADO Prod Environment) | Stage soak telemetry (0 crashes), signed AIBOM, cost-per-task within ceiling, rollback target `N-1` verified pinned | Mandatory human sign-off for Prod (`high`/`medium` risk) | Instant pointer revert to `N-1` |
| **Prod Canary -> 100%** | Automated Canary Watchdog | 30–60 min soak at 5% & 25%: 5xx `<1.5%`, P99 `<7s`, online judge drop `<0.05`, cost spike `<2x` | Automated promote on healthy metrics; auto-abort on breach | Automatic revert to `N-1`; candidate marked quarantined |
| **Break-Glass Hotfix** | Incident Commander + Security On-Call | Emergency prompt/guardrail/Cedar block or kill-switch (disable endpoint / revert alias) | Pre-authorized emergency pipeline (`workflow_dispatch`) | Mandatory Git reconciliation PR within 24 hours |

**Key Rule on Prompt-Only & Guardrail-Only Hotfixes:** While platforms like LangSmith Prompt Hub (`:production` tag), AgentCore Config Bundles, and Bedrock Guardrail versions allow updating prompts/guardrails without rebuilding containers, **never edit them manually in a web console for production**. Instead, trigger a fast-path Git commit (`prompts/` or `policies/*.cedar`) that skips heavy Docker rebuilds if `src/` is untouched, runs the Stage 5 Eval & Safety Gate, and promotes the new Config Bundle / Prompt Commit via CI/CD.

---

## 9. Observability & Cost Tracking (FinOps)

### 9.1 Standardized OpenTelemetry GenAI Telemetry

All four platforms now emit or ingest OpenTelemetry traces, enabling a unified telemetry plane:

* **Baseline Conventions:** Instrument agents using **OpenTelemetry GenAI Semantic Conventions** (`create_agent`, `invoke_agent`, `invoke_workflow`, `execute_tool`, `chat`/`generate_content` spans with `gen_ai.agent.id`, `gen_ai.agent.name`, `gen_ai.agent.version`, `gen_ai.request.model`, `gen_ai.conversation.id`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`).
* **Closing the OTel GenAI Accountability Gap:** Industry audits of the initial OpenTelemetry GenAI `v0.1.0` specification (Nov 2026) highlight that standard GenAI attributes cover only ~10% of strict agentic audit requirements—omitting verified agent identity, delegated user principal, authorization decisions, and prompt/tool-definition hashes. The Orion reference architecture mandates injecting a custom `BaggageSpanProcessor` stamping:
  * `agentops.config.sha256` (exact `AgentSpec` + prompt bundle digest)
  * `agentops.release.version` & `agentops.canary.variant`
  * `agentops.tenant.id` & `agentops.cost_center`
  * `agentops.principal.sub` (pseudonymized user/delegated identity)
  * `agentops.policy.decision` & `agentops.policy.engine_version`
  * `agentops.guardrail.verdict` & `agentops.guardrail.intervention_point`
* **Platform Fan-Out Topology:**
  * *Azure Foundry:* `AIProjectInstrumentor().instrument()` -> Azure Monitor Application Insights + Log Analytics (KQL) + Foundry Monitor.
  * *AWS Bedrock / AgentCore:* ADOT SDK + CloudWatch Log Delivery -> **CloudWatch GenAI Observability** + AgentCore Observability dashboard (correlated traces + online evaluator explanations).
  * *Vertex AI Agent Platform:* ADK default OpenTelemetry -> **Cloud Trace** (includes Agent Gateway `REQUEST_AUTHZ` and Model Armor `CONTENT_AUTHZ` spans) + Cloud Logging sink -> BigQuery chargeback views.
  * *LangGraph / LangSmith:* Native LangSmith SDK or OTLP `/otel` endpoint (fan-out via OTel Collector to both LangSmith and enterprise Datadog/Grafana/Snowflake).

### 9.2 FinOps & Cost Attribution Architecture

Agent workloads incur **four distinct cost layers** that must be tracked separately via telemetry tags:

1. **Inference & Reasoning Tokens:** Input, cached-input, output, and hidden reasoning tokens across primary and fallback models.
2. **Tool & Retrieval Compute:** External API metering, RAG vector queries, sandboxed Code Interpreter / Browser session minutes, and Agent Runtime vCPU/memory duration.
3. **Guardrail & Safety Screening:** Model Armor / Bedrock ApplyGuardrail text-unit charges and Content Safety classification calls.
4. **Evaluation Judge Overhead:** Offline CI/CD eval runs + continuous online LLM-as-judge sampling!
   * *Critical FinOps Guardrail:* Enforce a hard **online evaluation sampling budget** (e.g., `100%` only during active canaries/A-B tests, tapering to `1–5%` in steady-state production) and cap monthly LangSmith/CloudWatch trace ingestion & evaluator spend.

**Runtime Cost Circuit Breakers:** Enforce per-invocation iteration ceilings (max tool-call hops), token ceilings (`max_output_tokens`), per-tenant token quotas at the AI Gateway (Azure APIM / AWS API Gateway / GCP Apigee / Envoy), and automated budget anomaly alerts tied to `agentops.cost_center`.

---

## 10. Secrets, Identity, and Governance / Compliance

### 10.1 CI/CD & Runtime Identity Architecture

* **Zero Long-Lived Credentials in CI/CD:** All GitHub Actions and Azure DevOps pipelines authenticate exclusively via **OIDC Workload Identity Federation** (`id-token: write` -> Entra Federated Identity, AWS IAM OIDC Provider, GCP WIF).
* **Three-Role Least-Privilege Separation:**
  1. `Platform-IaC-Role`: Manages VPCs, KMS, registries, projects, and guardrails (runs only on `infra/` changes).
  2. `Agent-Deployer-Role`: Can push images, create agent versions/revisions, and update endpoints/aliases—cannot modify IAM roles or disable guardrails.
  3. `Agent-Runtime-Role`: Least-privilege Non-Human Identity (NHI) assumed by the running agent (Azure Managed Identity, AWS AgentCore Workload Identity / Execution Role, GCP SPIFFE Agent Identity, K8s IRSA/Workload Identity).
* **2LO vs. 3LO Tool Delegation:**
  * *2-Legged OAuth (2LO) / Machine-to-Machine:* Agent authenticates as itself to internal APIs/databases via short-lived tokens (e.g., AgentCore Token Vault + Secrets Manager, Entra Managed Identity).
  * *3-Legged OAuth (3LO) / On-Behalf-Of (OBO):* For user-scoped tools (CRM, Jira, GitHub, ERP), the agent **never holds standing admin credentials**; user consent/OBO exchange scopes each tool call to the calling user's live RBAC permissions (Foundry Entra OBO, AgentCore 3LO Token Vault, GCP IAP + Agent Identity, LangSmith Auth Service v2).
* **Secrets Handling:** Never embed secrets in prompts, `AgentSpec` YAML, `langgraph.json`, or AgentCore Runtime environment variables (which also hit a hard 4 KB limit). Reference secrets via URI pointers resolved at runtime from Key Vault / AWS Secrets Manager / GCP Secret Manager / External Secrets Operator, encrypted with Customer-Managed Keys (CMK/CMEK).

### 10.2 Governance, Risk & Compliance Controls

| Standard / Framework | Specific Requirement | AgentOps Architectural Control |
| :--- | :--- | :--- |
| **OWASP Top 10 for Agentic Apps (2026)** | `ASI01` Goal Hijack, `ASI02` Tool Misuse, `ASI03` Privilege Abuse, `ASI04` Supply Chain, `ASI05` RCE, `ASI06` Memory Poisoning, `ASI07` Insecure A2A, `ASI08` Cascading Failures, `ASI09` Human Trust, `ASI10` Rogue Agents | Input/RAG indirect-injection shields; deterministic Cedar/Gateway PEP tool policy + schema pinning; 3LO OBO tokens; CycloneDX AIBOM + signed MCP pins; isolated Code Interpreter/Browser sandboxes; memory write validation + TTL; mTLS/SPIFFE A2A; iteration/cost circuit breakers; HITL dry-run diffs; baseline behavioral drift alerts. |
| **EU AI Act (High-Risk Systems)** | **Art. 12** Automatic event logging & traceability; **Art. 14** Human oversight; **Art. 9** Risk management | Immutable WORM/append-only audit trail (separate account/subscription from agent runtime) capturing config SHA-256, tool calls, policy verdicts, and timestamps; mandatory HITL approval for high-impact tools; 2-person CAB approval & kill-switch endpoint disable. |
| **NIST AI RMF & SP 800-53 (Rev 5.2+)** | Audit & Accountability (`AU-2/3/9/12`), Configuration Management (`CM-2/3`), Access Control (`AC-6`) | Baseline `AgentSpec` + drift detection (`CM-2/3`); tamper-evident cryptographic log chaining (`AU-9` High baseline); custom OTel audit fields recording verified agent ID, delegated principal, and policy verdict. |
| **SOC 2 Type II / ISO 42001 / HIPAA / PCI** | Change management segregation of duties, PII minimization, Zero Data Retention (ZDR) | Strict PR -> Eval -> CAB segregation; `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` in Prod (capture metadata/hashes, not raw PHI/PII payloads); PII redaction guardrails; VPC/PrivateLink/PSC private egress. |

---

## 11. Phased Implementation Plan

Implementation is organized into four technical maturity phases defined by subsystem scope, architectural dependencies, and integration complexity rather than calendar timelines.

### Phase 1: Foundation & Config-as-Code Baseline
* **Objective:** Eliminate portal-driven manual deployments and establish deterministic GitOps & keyless CI/CD.
* **Subsystems Changed:** Git repository layout, CI/CD OIDC federation, secured remote state for Terraform where used, Bicep/ARM deployment access where used, `AgentSpec` JSON Schema + CLI validator, base cloud IAM/VPC/Registry modules.
* **Key Deliverables:**
  * Canonical `agent.spec.yaml` + environment overlays (`dev`/`stage`/`prod`) and `SKILL.md` linting.
  * Separation of Platform IaC state from Agent Release pipelines (including `ignore_changes` on Vertex and AzAPI/azd pin patterns on Foundry).
  * Automated build, secret scan, and Dev deployment on merge.
* **Dependencies & Complexity:** Low-to-moderate invasiveness; requires cloud platform team alignment for OIDC federation, remote state backends, and private container registries.

### Phase 2: Automated Quality, Eval & Safety Gates
* **Objective:** Prevent prompt, tool, or model regressions and agentic security vulnerabilities from reaching Stage/Prod.
* **Subsystems Changed:** Test harness (`pytest`/`vitest`), Golden Dataset store, Eval Runner integration (Foundry Evals / AgentCore Batch Eval / Vertex Eval / LangSmith `openevals`+`agentevals`), Red-Team pipeline, OCI signing & CycloneDX AIBOM.
* **Key Deliverables:**
  * Tiered eval gates (fast PR smoke suite + full Stage/Prod golden suite with pinned LLM judge and statistical non-inferiority checks).
  * Automated OWASP ASI 2026 adversarial red-teaming and guardrail dry-run verification.
  * Immutable artifact promotion (`@sha256` + Cosign + AIBOM) from Dev -> Stage.
* **Dependencies & Complexity:** Moderate complexity; primary technical risk is dataset curation quality and judge-model latency/cost management in CI.

### Phase 3: Production Hardening, Canary Rollout & FinOps Observability
* **Objective:** Enable zero-downtime progressive releases, instant automated rollback, 3LO security, and full cost attribution.
* **Subsystems Changed:** Production endpoints/aliases/APIM or Ingress gateways, OTel Collectors + `BaggageSpanProcessor`, Agent Identity & 3LO Token Vaults, private networking (PrivateLink / VNet injection / PSC), FinOps dashboards & circuit breakers.
* **Key Deliverables:**
  * Pinned production endpoints (`N-1` lock) + canary routing (`5% -> 25% -> 100%`) using native capabilities (Vertex/AgentCore) or AI Gateway/Ingress (Foundry/LangGraph).
  * Automated rollback watchdog wired to error rate, P99 latency, guardrail blocks, online eval drops, and token-cost spikes.
  * Unified OTel GenAI + governance attributes and per-tenant/per-agent chargeback views.
* **Dependencies & Complexity:** High architectural invasiveness; requires networking/security sign-off (VNet/VPC-SC/PrivateLink), IdP integration for 3LO OBO flows, and APIM/Gateway routing setup for platforms lacking native percentage splits.

### Phase 4: Multi-Platform Scale, Automated Drift Closure & Compliance Evidence
* **Objective:** Scale self-service AgentOps across all four platforms with continuous drift reconciliation and audit-ready compliance evidence.
* **Subsystems Changed:** Remaining platform adapters in `agentctl`, scheduled/event-driven drift controllers, continuous online evaluation pipelines, WORM/SIEM audit archiving, RAG freshness monitors.
* **Key Deliverables:**
  * Self-service multi-target `agentctl` templates covering Azure Foundry, AWS AgentCore, GCP Agent Runtime, and LangGraph Agent Server.
  * Bi-hourly + audit-log-triggered drift detection comparing live control/data planes against Git `AgentSpec` hashes, model deprecation calendars, and KB SLAs.
  * Automated compliance evidence packs (AIBOM + Eval Report + CAB Approval + Audit Log link) aligned to EU AI Act Art. 12/14, NIST AI RMF, and ISO 42001.
* **Dependencies & Complexity:** Moderate-to-high operational coordination; depends on mature Phase 2/3 telemetry and enterprise GRC sign-off on evidence retention schemas.

---

## 12. Open Risks, Platform Uncertainties & Architectural Mitigations

1. **Rapidly Evolving Preview APIs & Product Rebrands (High Likelihood):**
   * *Flagged Uncertainty:* Several referenced capabilities remain in **Preview / Beta** or active transition as of late 2026: Vertex AI Agent Runtime revision traffic splitting (`v1beta1`) and Agent Gateway; Microsoft Foundry agent-level guardrails (tool call/response inspection), Foundry Skills (`azure.ai.skill`), and `azure.yaml` schema evolution; OpenTelemetry GenAI semantic conventions (status: *Development*, `v0.1.0`). Product naming has also shifted rapidly (Vertex AI Agent Engine -> Gemini Enterprise Agent Platform / Agent Runtime; Azure AI Foundry -> Microsoft Foundry; LangGraph Platform -> LangSmith Deployment / Agent Server).
   * *Mitigation:* Insulate agent code and CI/CD pipelines behind the canonical `AgentSpec` + `agentctl` adapter layer and pin exact provider/CLI versions (`AzAPI >=2.9`, `google >=6.0`, `azure.ai.agents`, `langgraph-cli`) in lockfiles.
2. **Upcoming Feature Retirements Requiring Active Migration:**
   * *Flagged Dates:* **Google Model Armor filter v1/v2 retire December 17, 2026** (pipelines must pin filter v4+ immediately); **Azure OpenAI Groundedness detection (preview) retires April 30, 2027** (standardize on Foundry Evaluations or custom grounding checks); **LangSmith Observability Helm chart is deprecated** (deploy standard OpenTelemetry Collector pipelines instead).
3. **Fail-Open Guardrail Behavior (Critical Security Risk):**
   * *Flagged Risk:* Official Google Cloud documentation explicitly notes that Gemini Enterprise Agent Platform **skips Model Armor sanitization and continues processing** if Model Armor is unavailable in-region or temporarily unreachable—even in `INSPECT_AND_BLOCK` mode.
   * *Mitigation:* Wrap high-risk agents with a deterministic fail-closed policy enforcement point (Gateway/middleware health check or local fallback classifier) rather than relying solely on asynchronous/bypassable platform hooks.
4. **Asymmetric Canary & Rollback Capabilities Across Platforms:**
   * *Flagged Gap:* Microsoft Foundry GA documentation mandates a single active version (`FixedRatio: 100`), conflicting with its Preview `azd` production guide showing multi-rule `FixedRatio` splits; LangSmith Agent Server revisions also lack native percentage traffic splitting, a documented single-click revision rollback API, and published revision-retention caps in Control Plane docs.
   * *Mitigation:* Standardize on an external AI Gateway / Ingress layer (Azure APIM, Envoy/Istio Gateway API, AWS AgentCore Gateway) for deterministic blue/green & weighted canary routing where native GA splitting is unavailable.
5. **Non-Determinism & Cost Escalation in LLM-as-Judge CI Gates:**
   * *Risk:* Judge model drift or stochastic scoring causes flaky CI failures, while running large judge suites on every commit inflates CI spend.
   * *Mitigation:* Split fast PR smoke evals from full Stage/Prod golden gates; pin exact judge model snapshots with `temperature=0`; use deterministic assertions wherever possible; apply paired statistical comparison against the live `prod` baseline.
6. **Runtime Configuration Size & Rate-Limit Bottlenecks:**
   * *Flagged Quotas:* AWS AgentCore Runtime enforces a non-adjustable **4 KB total environment-variable cap**; Vertex AI Agent Platform defaults to **90 `Query`/`StreamQuery` RPM** and caps revisions at **950/agent** with destructive auto-GC if misconfigured; Classic Bedrock Agents cap aliases at **10/agent** and instructions at **20,000 chars**.
   * *Mitigation:* Enforce all quota bounds in Stage 1 (`agentctl validate`), store large prompts/settings in AgentCore Config Bundles rather than env vars, and automate cloud Service Quota increase requests in environment bootstrap IaC before production cutover.
