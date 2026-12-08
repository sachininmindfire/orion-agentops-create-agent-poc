# HR Leave Assistant: deployment and automation

This guide separates the **current POC procedure** from the **target
automation**. The project now includes Dev-only foundation and workload Bicep
pipelines; it does not include an API deployment workflow. The steps marked
**planned** describe work to implement. No Azure deployment has been verified.
For exact GitHub variables, OIDC setup and execution steps, use
[README.md](README.md#deploy-the-dev-poc).

## 1. Decide the deployment boundary

Use the existing Azure platform landing zone when one is available. If there is
none, the platform team must establish an approved foundation before deploying
the workload. For a POC, a governed sandbox with synthetic data may be enough;
do not treat it as a production landing zone.

Before implementing automation, agree on:

* Subscription and resource group ownership, region, environment isolation,
  naming, budget, Azure Policy and required approvals.
* Whether HR SQL already exists or should be provisioned; who owns its schema,
  data, backups, networking and access approvals.
* Foundry account/project ownership, model deployment and quota, API hosting
  platform, and the required networking, private DNS and runner connectivity.
* Bicep or Terraform, repository ownership, and how infrastructure outputs
  and deployment evidence are shared between pipelines.

Production needs a security and privacy assessment before using real employee
data. An API Management AI gateway is optional; adopt it only if required and
after verifying that the intended traffic can actually be routed through it.

## 2. Bootstrap trust and governance

**Administrative prerequisite; automate where the organization permits.**

1. Establish the tenant, subscription, resource ownership, policy and budget,
   or obtain access to the existing platform landing zone.
2. Create or approve separate identities for platform IaC, workload IaC, agent
   deployment and API runtime. Scope permissions to their responsibilities
   and environments; do not give the agent release identity platform-level
   administration.
3. Configure GitHub Actions OIDC federation and protected GitHub environments.
   The environment subjects and configuration for the current agent workflow
   are specified in [README.md](README.md#prerequisites-and-setup).
   Set branch protection, required reviewers and deployment restrictions
   before enabling production releases.
4. If using Terraform, bootstrap an access-controlled remote state backend and
   locking, with separate state boundaries for the platform and each workload
   environment. Bicep uses Azure Resource Manager rather than a Terraform state
   file; control deployment permissions and access to deployment history.

An authorized administrator must establish or approve the initial trust and
permissions. Subsequent changes can be automated through controlled pipelines;
do not put long-lived credentials or sensitive HR data in Git or artifacts.

## 3. Provision the platform foundation

**Implemented for the Dev sandbox:** the foundation workflow creates two
dedicated resource groups and a Log Analytics workspace after what-if and
approval. It does not create enterprise governance, shared networking, DNS or
an enterprise landing zone; do not target existing shared resource groups.
The following describes the **broader platform target**, not the POC's exact
resource set:

1. The platform team maintains version-controlled IaC and environment
   parameters for management-group/subscription governance and approved shared
   services, such as connectivity, DNS, security and monitoring.
2. On a pull request, validate and lint the templates, run security/policy
   checks and generate a reviewable Bicep what-if or Terraform plan using an
   appropriately scoped identity. Handle plan output as potentially sensitive.
3. After review and the required approvals, apply through the platform
   pipeline. Protect production with a separate approval and scope.
4. Verify policy, networking, DNS, identity and monitoring readiness; publish
   approved, non-secret identifiers and configuration for the workload team.
   Record the IaC version, deployment result and ownership.

Use separate deployment boundaries and identities so a routine agent release
cannot change shared foundation resources.

## 4. Provision the HR workload infrastructure

**Implemented for Dev only:** the workload workflow creates Foundry resources,
Azure SQL, a runtime identity, a Container Apps environment and APIM Developer,
with an optional HR API route. It does not create staging or production
infrastructure, deploy the API, apply SQL schema or configure identity roles.
See the README for the actual public-sandbox restrictions and steps. The
following describes the **broader workload target**:

1. Define environment-specific IaC for the Foundry account/project and model
   deployment, the required named project connection, API hosting and managed
   identity, monitoring, and network integrations. Create Azure SQL only if
   agreed; otherwise configure approved connectivity to the existing database.
2. Configure least-privilege role assignments and SQL access through the
   responsible owners. Define the API Entra application and delegated
   `leave.read` scope through an approved identity process. Some directory or
   role-assignment operations may require permissions outside the workload
   pipeline.
3. Validate, scan and produce a plan or what-if on pull requests; review
   destructive changes and policy/network implications. After approval, apply
   to dev, verify it, then apply separately to staging and production with
   environment-specific approvals. Re-plan if the reviewed plan is stale.
4. Publish versioned, non-secret outputs: project endpoint, model deployment
   and connection names, SQL server/database, API hosting target, and relevant
   identity identifiers. Configure the receiving environment securely; never
   put credentials or employee records in outputs.
5. Apply [database/schema.sql](database/schema.sql) through an approved
   database deployment process if the workload owns the database. Seed
   [database/test-seed.sql](database/test-seed.sql) **only** in a synthetic
   test database. Set up employee-to-Entra-ID mapping through a trusted HR
   administration process, not through the model or user input.
6. Check deployment and quota availability, policy compliance, DNS and
   connectivity from the API and CI runners, SQL access, monitoring and
   required connection settings before enabling releases.

Infrastructure drift detection, alerts, and controlled reconciliation must
also be added to this pipeline. Agent-definition drift detection alone does
not cover infrastructure.

## 5. Release the agent and API

### Current POC: agent definitions only

After running the Dev infrastructure pipelines and satisfying the remaining
manual identity and SQL prerequisites in
[README.md](README.md#prerequisites-and-setup):

1. Create a GitHub repository, configure branch protection, the three GitHub
   environments and their OIDC credentials and variables as documented in the
   README. Ensure staging and production approvals are configured.
2. Open a pull request. [ci.yml](.github/workflows/ci.yml) validates the
   manifest and desired-definition plan and runs tests against synthetic data.
   The plan is not a live infrastructure or Foundry diff.
3. Merge to `main`. A successful push-triggered CI run starts
   [release.yml](.github/workflows/release.yml), which checks prerequisites,
   creates and evaluates a Foundry version in dev, staging and production,
   and saves an environment-specific release record. Environment protection
   must be configured separately. The live gate is limited; see the README.
4. Download the approved environment's release record. Deploy the API
   separately on a suitable host and configure `FOUNDRY_AGENT_NAME` and
   `FOUNDRY_AGENT_VERSION` from that record, along with the other settings in
   the README. Verify an authenticated end-to-end request against the intended
   database and verify that another employee's data cannot be retrieved.
   The workflow does not perform these deployment or verification steps.

The same Git SHA is used for each environment's agent definition, but each
environment gets its own Foundry version. The current workflow does not build
and promote an immutable application artifact. Always pin the version: creating
an agent version may move Foundry's `latest` even if evaluation fails.

### Target: automated end-to-end promotion

**Planned:** After workload infrastructure is ready, extend AgentOps to build
and scan the API once, retain an immutable artifact and deploy that same
artifact through dev, staging and production. Deploy each environment's
corresponding agent definition and pin its resulting version in the API
configuration. Use separate release identities, environment approvals and
non-secret infrastructure outputs.

Gate promotion on infrastructure readiness, application and agent tests,
live evaluations and authenticated end-to-end smoke tests against appropriate
environment data. Include failure handling, release evidence and a controlled
activation step. Do not claim automatic promotion or rollback until the
deployment and traffic-switching mechanisms have been implemented and tested.

## 6. Operate, detect drift and recover

**Current:** [drift.yml](.github/workflows/drift.yml) compares Foundry agent
definitions with release records on a schedule or manual run and fails on
detected drift. It does not monitor the infrastructure or deploy remediation.
The README describes the manual rollback to a prior agent version and notes the
90-day artifact retention.

**Planned:** Monitor infrastructure, API, agent, security and costs; alert the
responsible teams without logging employee data or tokens. Retain deployment
and evaluation evidence according to policy. Test restoration of both the API
artifact and the matching pinned agent version; handle database recovery
separately. Review infrastructure drift and destructive plans before applying
changes.

Before production, strengthen employee isolation beyond the POC's
application-level SQL filter, for example with an approved database-enforced
authorization design. The runtime identity currently has table-wide SELECT.
Do not treat prompt instructions, read-only access, or a gateway as substitutes
for employee-level authorization.

## References

* [Azure landing zone overview](https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/ready/landing-zone/)
* [Platform automation and DevOps](https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/ready/landing-zone/design-area/platform-automation-devops)
* [AI gateway capabilities in Azure API Management](https://learn.microsoft.com/en-us/azure/api-management/genai-gateway-capabilities)
* [AgentOps reference architecture](agent-cicd-reference-architecture.md)
