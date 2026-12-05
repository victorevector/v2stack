# DigitalOcean managed application path

Read this when DigitalOcean App Platform or Managed PostgreSQL is selected. Support the project's chosen architecture; do not provision this stack simply because this reference exists.

## Fit and resource ownership

App Platform is a managed application runtime. For a Python service, derive the build artifact, start command, port, health endpoint, environment variables, and database requirements from the repository. FastAPI uses an ASGI server; do not substitute a WSGI command because another Python application uses one. Let the managed platform provide its routing and HTTPS unless the application has a demonstrated need for an additional proxy. Ansible is relevant when configuring owned machines, not a prerequisite for this path.

App Platform's local filesystem is ephemeral and does not provide persistent volumes. A local SQLite file is therefore not a durable deployment design here. If the project currently uses SQLite, make the persistence choice explicit: migrate and verify a supported external database, or choose hosting that supports its required disk semantics. Do not silently convert persistence or deploy a disposable copy of live data.

For Managed PostgreSQL, inspect the selected plan's storage, connection limits, backup/recovery capabilities, region, and networking requirements. A development database is not interchangeable with a managed database offering backups. Verify current pricing and limits when selecting resources; do not encode them as permanent skill defaults.

- [App Platform storage](https://docs.digitalocean.com/products/app-platform/how-to/store-data/)
- [Managed PostgreSQL features](https://docs.digitalocean.com/products/databases/postgresql/details/features/)

## Provision and release

Map repository environments to verified account/project, app, and database IDs. Inspect existing resources and the app specification before creating anything. Validate the selected infrastructure tool/provider against the requested app and database fields, and import existing resources deliberately when bringing them under management.

DigitalOcean documents Terraform resources for [App Platform apps](https://docs.digitalocean.com/reference/terraform/reference/resources/app/) and [database clusters](https://docs.digitalocean.com/reference/terraform/reference/resources/database_cluster/). Confirm the pinned provider's schema and OpenTofu compatibility; these references do not constitute a tested OpenTofu deployment.

Choose one owner for app-spec fields and image revisions. Coordinate App Platform source auto-deployment, an application release workflow, and infrastructure applies so a resource update cannot redeploy an unintended image. Preserve an immutable artifact identity and run database migrations through the project's declared, serialized migration path. Verify schema compatibility with clients still in use before releasing dependent changes.

Prefer managed secret bindings and documented connection settings. Avoid exposing credentials through app-spec dumps, command output, plans, or CI artifacts. Record secret references and resource IDs in the runbook, not secret values.

## Access and diagnosis

Use only tools actually available and authenticated for the target account. DigitalOcean's [MCP configuration](https://docs.digitalocean.com/reference/mcp/configure-mcp/) describes a remote integration, but its existence does not establish that this session can access it or that it supports every operation. Use the provider API or CLI for a required capability missing from the connected MCP tools.

For an incident, correlate the selected app's deployment/build/runtime events, image revision, health checks, requests, resource metrics, and database status. The provider's [log-access documentation](https://docs.digitalocean.com/products/app-platform/how-to/view-logs/) can guide a CLI or console fallback when logs are unavailable through MCP. Missing log access is an evidence gap, not evidence that the application is healthy.

Use an authenticated application check for availability and inspect relevant persistence after deployment. For database recovery, restore to an isolated target, verify data and compatible application behavior, then perform an authorized cutover. Configure ongoing alerts through deployed monitoring and the user's chosen destination; do not claim that installing this skill creates a monitor.

Consult DigitalOcean's [agent deployment guidance](https://docs.digitalocean.com/reference/mcp/agent-deploy-guidelines/) for current provider-specific validation requirements when preparing a deployment. Keep the project's declared configuration as the durable source of truth after any authorized provider-side repair.
