# Running on Northflank

`Airlock.Runner.Northflank` runs each session as a Northflank deployment
service, created when the session opens and deleted when it closes. Commands
arrive over Northflank's exec websocket, wrapped in the same shell the
Kubernetes provider uses, so a host sees no difference between the two.

## What you need

- A Northflank project to hold the sessions, and an API token that can create,
  read and delete services in it.
- The workspace image somewhere Northflank can pull it. A private registry
  needs saved credentials in Northflank, named by `registry_credentials`.
- `:mint_web_socket` in the host's dependencies.
- This machine's model gateway, and its egress proxy if you use it, reachable
  from the internet. Northflank's sandboxes are on Northflank's network, not
  yours. The proxy asks for no credential, so admit only Northflank's egress
  addresses to it -- a project egress IP gives you one fixed address to name --
  or anyone who finds it can tunnel through it to the allowlisted hosts.

```elixir
config :airlock, Airlock.Runner, adapter: Airlock.Runner.Northflank

config :airlock, Airlock.Runner.Northflank,
  token: System.fetch_env!("NORTHFLANK_TOKEN"),
  project_id: "airlock",
  image: "ghcr.io/absmach/airlock-workspace:1",
  registry_credentials: "ghcr",

  # What bounds a session's CPU and memory. `plans` maps the resources a host
  # asks for per session, as "cpu/memory", to a plan; anything unmapped gets
  # `deployment_plan`.
  deployment_plan: "nf-compute-200",
  plans: %{"1/2Gi" => "nf-compute-100-2"},

  # The container's own disk is the workspace.
  workspace_mib: 2048,

  # Ports a session may serve on. Each is published at creation on a public
  # `code.run` address, which is what `expose/2` returns.
  exposed_ports: [5173],

  # Where this machine's services answer from the internet, keyed by the port
  # each binds here. Put TLS in front of the gateway: a gateway token travels
  # in a header.
  host_services: %{
    4300 => "https://gateway.example.com",
    4301 => "http://egress.example.com:4301"
  },

  # Northflank pauses and then deletes a service once this has passed. It is
  # the ceiling on a session nobody stopped. Clamped to five minutes to seven
  # days.
  max_session_seconds: 86_400
```

### From the environment

A host that configures its runner from the environment gets
these settings from `runtime_config/0`. A variable left unset or empty sets
nothing.

| Variable | Setting |
| --- | --- |
| `NORTHFLANK_TOKEN` | `token` |
| `AIRLOCK_NORTHFLANK_PROJECT_ID` | `project_id` |
| `AIRLOCK_NORTHFLANK_IMAGE` | `image` |
| `AIRLOCK_NORTHFLANK_REGISTRY_CREDENTIALS` | `registry_credentials` |
| `AIRLOCK_NORTHFLANK_PLAN` | `deployment_plan` |
| `AIRLOCK_NORTHFLANK_PORTS` | `exposed_ports`, comma separated |
| `AIRLOCK_SANDBOX_MAX_SESSION_SECONDS` | `max_session_seconds` |
| `AIRLOCK_SANDBOX_WORKSPACE_MIB` | `workspace_mib` |
| `AIRLOCK_SANDBOX_GATEWAY_URL` | `host_services`, keyed by `AIRLOCK_MODEL_GATEWAY_PORT` (4300) |
| `AIRLOCK_SANDBOX_EGRESS_PROXY_URL` | `host_services`, keyed by `AIRLOCK_EGRESS_PORT` (4301) |

## What the image needs

The Kubernetes provider's requirements, `/bin/sh` and `tar`, plus `base64`.
Northflank's exec carries text, so an archive is base64 encoded on its way in
and out. Coreutils and busybox both provide it. The service's own process is
`tail -f /dev/null` unless `entrypoint` and `command` say otherwise; it exists
only to hold the container open.

The reference image in `priv/images/workspace` meets all of this.

## What it reports, and why

| Capability | Value | Because |
| --- | --- | --- |
| `isolated` | `true` | Northflank's cloud runs every workload in a microVM. Set `isolated: false` on a bring-your-own-cloud cluster that does not. |
| `enforces_budgets` | Conditional | The session must pass the [deployment plan check](#verifying-the-deployment-plan). |
| `restricts_egress` | **`false`** | See below. |
| `exposure` | `:public`, or `:none` with no `exposed_ports` | Published ports get a public address of their own. |
| `signals` | `[:term, :kill]` | A streamed command writes its pid down, and a second exec signals it. Closing the socket does not end a command on Northflank. |

## Verifying the deployment plan

Airlock selects a plan once. Unmapped resource requests still use
`deployment_plan`. Changes to the mapping or default affect new services
only. Plan identifiers must start with an ASCII letter or digit and use
only ASCII letters, digits, dots, underscores or hyphens, up to 128 characters.

Before workspace setup, attachment, new commands, file transfers and port
lookups, Airlock checks the [service record](https://northflank.com/docs/v1/api/project/services/get-service).
The deployment must be complete, with exactly one instance and the original
`billing.deploymentPlan`. A changed plan or missing evidence on an otherwise
ready service returns `{:error, :budget_unverified}`, even without a budget
requirement. A failed lookup or verification makes the session's
`enforces_budgets` false. A signal needs a second exec, so after a failed
check, closing a stream can leave its command running. Stop the service and
confirm deletion. Cleanup checks identity independently of the plan.

This verifies the provider's reported plan. Confirm the plan's actual CPU
and memory limits on the target infrastructure. Protect write access to
the service description and deployment settings.

## Recovery and upgrades

Use a dedicated project. Reserve a fresh UUID for each session in the
host's durable store before starting it. Save a
[creation reference](../README.md#recovering-a-cloud-start) with the UUID
to identify the exact service instance after a lost reply. Reconcile it
under the host's ownership lock. Only attach if the host can
establish which attempt owns the service. A lost response can leave the
workspace unprepared. Never repeat a command just because its reply was lost.

Each create writes a new random instance ID alongside the session ID,
purpose, encoded app ID and selected plan in the version 2
[service description](https://northflank.com/docs/v1/api/project/services/create-deployment-service).
The whole record must fit in 200 characters. A UUID app ID and 63-character
purpose fit with the example plans above. Longer plan names leave less room
for the app ID. Oversized records return `{:error, :invalid_app_id}`.
Project readers can decode the app ID. Keep secrets out of it.

Airlock checks that record and the project before setup, each new exec
or transfer, port lookup and deletion. It checks for absence after an
accepted delete. An unreadable service leaves cleanup unresolved.
Drain existing services before upgrading. Version 1 descriptions lack a
plan, so attachment fails. Their saved stop references still work. For
services with no versioned record, verify and remove them manually or
monitor expiry.

The [service lookup](https://northflank.com/docs/v1/api/project/services/get-service)
and [delete](https://northflank.com/docs/v1/api/project/services/delete-service)
are separate operations. Serialize create, attach and stop across all workers
and restrict other writers to the project. Never reuse an ID. Attach shares
the same instance and cannot invalidate another worker's handle. Stop work
and close streams before transferring ownership.

## What it cannot do

**Filter egress.** Northflank's cloud offers no per-service egress policy, so
the proxy variables every command carries are a convention a workload can
ignore: a statically linked binary that never reads `HTTPS_PROXY` reaches the
internet directly. `restricts_egress` says so, and nothing pretends otherwise.
If you need egress enforced, choose a provider that enforces it, or enforce it
where the workload cannot reach.

**Find abandoned sessions.** Nothing on a service can be renewed without
redeploying it, so there is nowhere to keep the ownership evidence
`list_abandoned/0` needs, and it is not implemented. A session a crashed node
leaked runs until `max_session_seconds`, when Northflank expires it. The Reaper
still ends every session whose owner died while the BEAM kept running.

**Publish a port later.** Ports are fixed when the service is created, because
changing them redeploys the service and loses its workspace.

**Keep a preview private.** A published port's `code.run` address answers
anyone who has it. The service name is random, but the address is not a
secret in the way a token is.

## Testing

`test/airlock/runner/northflank_test.exs` runs the full provider contract
against a fake of Northflank's API (`test/support/remote/fake_northflank.ex`),
over real HTTP and a real websocket, executing commands on the test machine. It
is part of `make test`.

`test/airlock/runner/northflank_live_test.exs` runs the same contract against
Northflank itself, plus what a fake cannot settle: that closing a stream ends
the command, that a published port answers from the internet, that an 8 MiB
workspace crosses intact, and how long a session takes to open. It creates
real, billed services, each expiring after five minutes, so it is excluded by
default and fails rather than skips without credentials:

```sh
NORTHFLANK_TOKEN=... AIRLOCK_NORTHFLANK_PROJECT_ID=... make test-northflank
AIRLOCK_TEST_IMAGE=ghcr.io/absmach/airlock-workspace:1 make test-northflank
```
