# Migrating to Airlock environment variables

Airlock ships its own guest agent, browser check and test application.
A checkout of the original host product is unnecessary. The Elixir
application name remains `:airlock`. Provider tokens and stored session
identities are unchanged.

## Upgrade a deployment

1. Rename the variables below from `ATOMIC_` to `AIRLOCK_`, keeping their
   values. Keep both names during a rolling upgrade if older workers still
   read the old names. Update any direct `System.fetch_env!/1` calls in your
   host application too.
2. Keep the same worker directory, Fly prefix, provider account and project.
   Changing these while sessions exist can prevent discovery or cleanup.
   Drain Firecracker guests before upgrading the host relay. See the
   [relay upgrade instructions](firecracker.md#monitor-recovery-and-upgrades).
3. Confirm that each worker can find its sessions and resolve host service
   addresses. Remove the old names once all workers have upgraded. Check
   standard error for deprecation messages.

The aliases remain available throughout 0.1.x and in this development build.
Removal will be
announced in release notes before a later minor or major release. The new name
wins whenever present, even when blank. A blank selects the setting's default
or leaves the option absent. A malformed integer fails configuration. A
nonempty legacy value is used only when the corresponding new name is absent.
Deprecation messages contain variable names only.

## Local commands

Host, RemoteStub and Agent.Local run commands as the local account. For
trusted development and test inputs set `config :airlock, :env, config_env()`
in the consuming application and enable `allow_host_execution: true` only
in the corresponding development or test runner configuration. An unset
environment or any value outside `:dev` and `:test` now refuses local work.
Remove the opt-in from production. Stop existing commands before changing
policy. Cleanup remains available after revocation.

## Read settings in the host

Airlock leaves deployment configuration to the host. For example, a host
using Fly Machines can put the following in `config/runtime.exs`.

```elixir
import Config
alias Airlock.Runner.Agent.FlyMachines

config :airlock, Airlock.Runner, adapter: FlyMachines
config :airlock, FlyMachines, FlyMachines.runtime_config()
```

Use the equivalent adapter module for Northflank or Firecracker. Configure
the gateway and proxy listeners separately. Their actual ports must match
the ports used for routing and host networking.

## Supported aliases

Each entry is a suffix. For example, `AGENT_SECRET` maps
`ATOMIC_AGENT_SECRET` to `AIRLOCK_AGENT_SECRET`.

| Reader | Suffixes |
| --- | --- |
| Agent platforms | `AGENT_SECRET` |
| Fly Machines | `FLY_ORG`, `FLY_REGION`, `FLY_SANDBOX_IMAGE`, `FLY_SANDBOX_PREFIX`, `FLY_SANDBOX_PORTS` |
| Fly sizing | `FLY_SANDBOX_CPU_KIND`, `FLY_SANDBOX_CPUS`, `FLY_SANDBOX_MEMORY_MB` |
| Northflank | `NORTHFLANK_PROJECT_ID`, `NORTHFLANK_IMAGE`, `NORTHFLANK_REGISTRY_CREDENTIALS`, `NORTHFLANK_PLAN`, `NORTHFLANK_PORTS`, `SANDBOX_MAX_SESSION_SECONDS` |
| Northflank and Firecracker | `SANDBOX_WORKSPACE_MIB` |
| Remote service addresses | `SANDBOX_GATEWAY_URL`, `SANDBOX_EGRESS_PROXY_URL` |
| Remote routing and host setup | `MODEL_GATEWAY_PORT`, `EGRESS_PORT` |
| Firecracker | `SANDBOX_VCPUS`, `SANDBOX_MEMORY_MIB`, `SANDBOX_MAX_SESSIONS`, `SANDBOX_RUN_DIR`, `WORKER_ROOT` |
| Firecracker and host setup | `SANDBOX_TAPS`, `SANDBOX_TAP_PREFIX`, `SANDBOX_SUBNET`, `SANDBOX_HOST_ADDRESS` |
| Guest image build | `SANDBOX_ROOTFS_SIZE` |

`FLY_API_TOKEN` and `NORTHFLANK_TOKEN` keep their vendor names.
`AIRLOCK_AGENT_SECRET` is the host secret. The short-lived guest credential
continues to use `AIRLOCK_AGENT_TOKEN`.

## Firecracker state

An explicit run directory takes priority over the `sandbox` subdirectory of
the worker root. Without either, the default is `airlock` under the system
temporary directory. Use a persistent private directory for recovery.

Set [`max_sessions`](firecracker.md#resource-enforcement) to a positive integer
to cap active and pending Firecracker sessions in the run directory.
Networked and offline workers can opt into [dedicated monitor identities](firecracker.md#dedicated-monitor-identities)
through the Firecracker adapter setting `monitor_identity`. The default shares
the worker identity. An integer count selects offline mode. The
[`:per_tap` option](firecracker.md#networked-monitors-with-dedicated-taps)
requires matching host setup. Reserve separate ranges and run directories for separate pools.

New systemd scopes use `airlock-<session-id>.scope`. Recovery also accepts
an existing `atomic-<session-id>.scope` for the same session. Network setup
manages `airlock-gateway`. On older hosts, check for a retired `atomic-broker`
interface holding the gateway address before reprovisioning. The script
leaves that interface alone. Supply the same network settings to the worker
and the setup script, including through any privileged invocation.

The agent retains private-file exclusions for legacy archive requests that
omit an exclusion list. Current hosts must configure their own
`workspace_excludes` for private files stored inside a workspace.
