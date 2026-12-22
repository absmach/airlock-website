# Airlock

**Airlock runs AI agent workloads in sandboxes you control.** It manages
sandbox sessions, brokers model calls and applies outbound access policies.
Isolation depends on the configured provider and the environment it runs in.
Use only trusted inputs with the local Host and Agent.Local adapters.

## Deployment status

**Standalone service preview.** The repository includes an independent
Elixir application in `server/`. It manages Fly Machines sessions over
HTTP, delegates tenant authentication and authorization to Atom, and
keeps a durable single-node ledger. See `server/README.md` for the
container, permissions, limits and recovery procedure, and
`server/openapi.yaml` for the API. The workspace image runs guest code.
Keep management traffic separate from guest traffic.

**Embedded library.** Add `Airlock.Supervisor` to an application's supervision
tree and call `Airlock.Runner`. The host supplies identity, policy and
durable state. The [gateway and egress listeners](#choose-services-and-dependencies)
can run in a separate Elixir application with `runner: false`.
The Hex package keeps this interface and starts no management listener.

See the [changelog](CHANGELOG.md) for upgrades and the [security policy](SECURITY.md)
for private reports. The repository includes `CONTRIBUTING.md`, `SUPPORT.md`
and `MAINTAINING.md`.

## In one picture

```
     your application  ──────────────────────────────────────────┐
             │                                                   │
             │  Airlock.Runner.start_session / exec / stream     │
             ▼                                                   │
   ┌───────────────────────────────────────────────────────┐     │
   │  Airlock                                              │     │
   │                                                       │     │
   │   ModelGateway ──── holds the provider credential     │     │
   │   GatewayToken ──── checks the active attempt         │     │
   │   Egress       ──── resolves and re-checks every hop  │     │
   │   Reaper       ──── requests cleanup on owner exit    │     │
   │                                                       │     │
   │   Runner  ── a pluggable orchestrator ────────────┐   │     │
   └───────────────────────────────────────────────────┼───┘     │
                                                       │         │
        Kubernetes  │  Firecracker  │  Host  │  yours  │         │
                    ▼                                            │
              the untrusted workload ─── model calls ────────────┘
                                          (through the gateway,
                                           never with a key)
```

## Responsibilities

| Component | Responsibility |
| --- | --- |
| Host application | Authenticates users, authorizes work and records unresolved cleanup |
| Runner | Starts sessions, tracks ownership and requests cleanup when the owner exits |
| Provider | Implements the isolation, network controls and resource limits it advertises |
| Model gateway | Checks attempt authorization and calls model providers with server-side credentials |
| Egress proxy | Checks destinations for traffic routed through the proxy |

Verify isolation and network policy on the actual deployment before running
untrusted work. A proxy variable alone cannot force a workload to use a proxy.
See `ROADMAP.md` in the repository for provider qualification and recovery work.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the threat model, what each
layer stops and what it does not, and the residual exposure.

## Configuration upgrades

Use `AIRLOCK_*` for provider and sandbox settings. The previous `ATOMIC_*`
names remain available in this development build. A present new name takes precedence,
including when blank. See the [migration guide](docs/configuration.md) for
aliases, runtime configuration and Firecracker recovery.

## Quick start

Airlock requires Elixir 1.20 or later in the 1.x series and Erlang/OTP 29
or later.

### Try the library locally

The examples use a separate Mix project with Airlock as its only
direct dependency. No cluster, cloud account or model key is needed. Use a
trusted checkout on Linux. The local example executes a fixed command with
your user account's permissions. **Never pass generated code or untrusted
files to the Host adapter.**

From the repository root, run either example after fetching dependencies.

```sh
cd examples
mix deps.get --check-locked
mix run local.exs
mix run gateway.exs
```

- `examples/local.exs` opens a disposable workspace, prints
  `Hello from Airlock!` and requests cleanup.
- `examples/gateway.exs` starts two temporary HTTP listeners
  on loopback. A local provider answers once and the [example ledger](docs/host-ledger.md)
  settles five demo units using OTP's Mnesia in a temporary directory.
  The gateway refuses the same token with HTTP 401 after the attempt ends.
  The signing key and attempt state last only for this process. Use a
  host-managed signing key and authoritative attempt state for a real
  deployment.

### Choose services and dependencies

Airlock starts no listeners automatically. The package includes its HTTP
stack. Add provider clients to the consuming application's dependencies
only for the adapters it uses.

| Use | Extra Mix dependency | Supervision |
| --- | --- | --- |
| Local Host or Firecracker | None | `Airlock.Supervisor` |
| Kubernetes (default runner) | `{:k8s, "~> 2.8"}` | `Airlock.Supervisor` |
| Fly Machines, Northflank or an agent platform | `{:mint_web_socket, "~> 1.0"}` | `Airlock.Supervisor` |
| Gateway, egress proxy or both without sessions | None | `{Airlock.Supervisor, runner: false}` |

Each listener requires its own `enabled: true` setting and an address
reachable only by intended clients. With `runner: false`, the supervisor
omits the reaper and sweeper. Use this only on nodes that never open or
attach sessions. A host with an existing HTTP server can mount
`Airlock.ModelGateway` as a Plug without starting another listener.

Hosts running sessions should validate the provider at startup. Missing
clients raise an actionable error during validation. Opening or attaching
a session without the required client returns
`{:error, {:missing_dependency, app}}` before any provider request.

### Run a build on Kubernetes

Read the [isolated deployment checklist](docs/kubernetes.md#deployment-checklist)
before using this path with untrusted work.

This example uses the development branch. Pin a reviewed commit in your
application. Configure a Kubernetes cluster, a suitable runtime class, a
workspace image with npm and [provider permissions](docs/kubernetes.md#rbac).
Use a disposable workspace. Export replaces files in the destination.

```elixir
def deps do
  [
    {:airlock, github: "absmach/airlock", branch: "open-source-readiness"},
    {:k8s, "~> 2.8"}
  ]
end
```

```elixir
# config/config.exs in the host application
config :airlock, :env, config_env()
config :airlock, Airlock.Runner, required_capabilities: [:isolated]
```

```elixir
# In the host application's start/2, before accepting work
:ok = Airlock.Runner.validate_configuration!()
children = [MyApp.Repo, Airlock.Supervisor, MyAppWeb.Endpoint]
```

```elixir
alias Airlock.Runner

Runner.with_session(%{app_id: "example", purpose: "build"}, fn session ->
  with :ok <- Runner.import_workspace(session, "/path/to/workspace"),
       {:ok, %{status: 0} = result} <- Runner.exec(session, ["npm", "run", "build"]),
       :ok <- Runner.export_workspace(session, "/path/to/workspace") do
    {:ok, result}
  else
    {:ok, %{status: status}} -> {:error, {:build_failed, status}}
    {:error, _} = error -> error
  end
end)
```

`with_session/2` requests cleanup when the callback returns or raises. Use
`start_session/1` and `request_stop/1` directly to inspect the stop result.

### Admission requirements

Set `required_capabilities` in the host's runner config to any combination
of `:isolated`, `:restricts_egress` and `:enforces_budgets`. The default list
is empty. The host must call `validate_configuration!/0` to run startup checks.
Setting `config :airlock, :env, :prod` enables additional production checks.
Production also requires isolation on every start and attachment, including
when the caller skipped startup validation.

The runner checks deployment requirements again before starting or attaching.
A session spec can add requirements. For example, with the configuration
above, requiring `[:restricts_egress]` in the spec requires both isolation and
egress filtering. A refusal returns `{:error, {:missing_capabilities, flags}}`
before provisioning. Invalid lists return `{:error, :invalid_required_capabilities}`.
These initial checks use the provider's general capability report. Firecracker
and [Kubernetes](docs/kubernetes.md#verifying-a-session-budget) also verify
required budgets against the specific session. [Fly Machines](docs/fly-machines.md#verifying-machine-size)
and [Northflank](docs/northflank.md#verifying-the-deployment-plan) check
the provider-reported size or plan at startup, on attachment and before new
work, even without an explicit budget requirement. See the [provider security
matrix](docs/provider-matrix.md) for what each check establishes.

### Session labels

Use a string for a custom `:purpose`. Labels contain 1–63 ASCII letters,
digits, dots, underscores or hyphens and must start and end with a letter
or digit. Invalid input returns `{:error, :invalid_purpose}`. The built-in
labels `generation`, `preview` and `publish` map to their original atoms.
Existing custom atoms remain atoms on creation and become strings on
reattachment. Migrate those callers to strings for consistent results.
The default remains `:generation`. Keep secrets out of provider metadata.

## Stopping sessions

`Runner.stop_session/1` preserves the original acknowledgement for callers
that only need to request cleanup. Use `Airlock.Runner.request_stop/1` when
the outcome affects billing, capacity or recovery.

| Result | Meaning | Host action |
|---|---|---|
| `:ok` | The adapter reports completion | Verify any additional evidence required by the workflow |
| `:pending` | The provider is still processing the stop | Keep the reservation and check again |
| `:unknown` | The provider could not establish the outcome | Reconcile against the original session identity |
| `{:error, reason}` | The adapter reported a failure | Retain the recovery record and investigate |

Explicit stops and owner death revoke local proxy credentials and terminate
the workers that own the session's open tunnels before requesting provider
cleanup. A rule change closes local tunnels to destinations the updated role
can no longer reach. Other permitted connections stay open. Bytes already
delivered or buffered may still arrive. This applies to the local session
proxy. The host controls model access through its attempt authorizer.

The proxy accepts up to 1,024 concurrent connections by default. Set
`max_connections` under `Airlock.Egress` to tune this per node. A full
proxy returns HTTP 503. Each CONNECT handshake has 10 seconds, an 8 KiB
line limit and a 32 KiB header budget across at most 64 headers.

Applications using `Airlock.Runner.Lifecycle` can implement the optional
`stop_unconfirmed/2` hook for unresolved stops. The host must persist cleanup
intent before requesting termination if it needs to recover from a crash.
Hook delivery is best effort and may repeat. Key records by immutable session
identity. The sweep count includes accepted asynchronous requests.

For [explicit acknowledgement](docs/host-ledger.md#session-events), configure
`lifecycle: {:durable, MyHost.Lifecycle}`. Return `:ok` only after committing
the event or confirming a prior commit. Other results leave retained stop
evidence unacknowledged. The host still needs a recovery path.

For Firecracker, use `Airlock.Runner.Firecracker.cleanup_status(session)`
to check for a [retained stop receipt](docs/firecracker.md#stop-receipts-and-delivery).
Workers sharing a run directory must share the same Linux PID and network
namespaces. Schedule sweeps to retry delivery and prune acknowledged records
after 24 hours.

### Recovering a cloud start

Fly Machines and Northflank can complete a create after the worker loses
the reply. Generate one session ID and save the creation reference in the
host's trusted store **before** sending the request. Serialize operations
for the session across workers. The host supplies `MyStore`.

```elixir
alias Airlock.Runner.CloudCreation

id = Airlock.UUID.generate()
{:ok, intent} = CloudCreation.new(id)
:ok = MyStore.save_creation_once(id, Jason.encode!(intent))
Runner.start_session(%{session_id: id, creation_reference: intent})
```

If the outcome is uncertain, load the saved intent on a replacement worker
and call `CloudCreation.status/1`. This only reads provider state.

| Result | Host action |
|---|---|
| `{:present, stop}` | Save the stop reference. For an abandoned attempt, use [stop recovery](#recovering-a-cloud-stop) to remove that instance and confirm absence. |
| `:unobserved` | Keep the reservation. A resource may still appear, including in an empty Fly app. |
| `:unknown` | Retry observation with backoff after provider errors. |
| `{:error, reason}` | Check the deployment, reference and ownership history before taking action. |

A match identifies the original attempt. Setup can still be incomplete.
Never replay a create or command based on a missing response. Reconcile
delayed execution with provider evidence before releasing capacity.
The reference binds the original Fly holder or Northflank instance.
After a Fly handoff, keep the new holder's stop reference. Keep creation
and stop records private and integrity protected. They are separate records.

### Recovering a cloud stop

For [Fly Machines](docs/fly-machines.md#ownership-and-cleanup) and
[Northflank](docs/northflank.md#recovery-and-upgrades), persist a stop
reference with the host's intent to end the session. The host supplies
`MyStore` in this example.

```elixir
alias Airlock.Runner.CloudCleanup

{:ok, reference} = CloudCleanup.reference(session)
:ok = MyStore.save_stop(session.id, Jason.encode!(reference))
Runner.request_stop(session)
```

A replacement worker can load the record and inspect the original deployment
without taking ownership. Use `CloudCleanup.status(reference)` for a read-only
check. Use `CloudCleanup.resume(reference)` to retry the stop and deliver
lifecycle hooks, including when a previous worker died after deletion.

```elixir
reference = session_id |> MyStore.load_stop!() |> Jason.decode!()
CloudCleanup.resume(reference)
```

Fly and Northflank HTTP errors carry the status as
`{:http, status, :redacted}`. Airlock omits the response body because a
provider may echo credentials from a failed request.
Transport and control failures can return a category such as `:timeout` or
`:provider_failed`. Handle these categories without relying on exception
text. Treat command output and workspace files as sensitive.

Keep these records in trusted storage. Never accept them from clients.
Retain pending or uncertain records and retry with backoff. Investigate
ownership changes and invalid references before proceeding. Commit terminal
events idempotently. Fly transfers require a fresh reference. Northflank
requires the host to serialize operations. An absent resource after an
ambiguous create cannot rule out a delayed create.

Custom adapters should return `:ok` only for completed stops. Update any
adapter that currently acknowledges queued deletions with `:ok` to return
`:pending`. The development Host adapter owns no isolated machine.
For Kubernetes, see [retained cleanup evidence](docs/kubernetes.md#retained-cleanup-evidence).

## Operational metrics

Airlock emits standard Erlang telemetry events. Attach a handler once at
host startup. The handler runs in the caller's process, so keep it fast.

```elixir
:ok = :telemetry.attach_many(
  "airlock-metrics",
  Airlock.Telemetry.events(),
  &MyApp.Metrics.handle_event/4,
  nil
)
```

Track startup latency with a histogram of
`[:airlock, :runner, :start_session]` durations in native time units.
Count stop outcomes by source. Alert on repeated unknown stops, failed
lifecycle hooks and pending usage captures. A pending stop can appear on
several sweeps. Use the host's records to count distinct outstanding work.

```elixir
# Poll once per worker node.
Airlock.Telemetry.measure_sessions()

# Poll once per durable store, including when both counts reach zero.
{count, oldest_requested_at} = MyApp.Store.pending_stops()
Airlock.Telemetry.report_cleanup(count, oldest_requested_at)
Airlock.Telemetry.report_unresolved_usage(MyApp.Store.unsettled_call_count())
```

The live gauge counts local ownership registrations. Cleanup age starts at
the first stop request and continues across retries. Pass a `DateTime` for
the oldest request or `nil` for an empty queue. Skip failed reads so they
cannot clear an alert. See `Airlock.Telemetry` for all events and labels.
Review host tracing separately before enabling request or command capture.

## Choosing an orchestrator

The [provider security matrix](docs/provider-matrix.md) compares isolation,
network controls, budget checks and recovery evidence. It identifies which
tests ran on real infrastructure and which used fixtures.

`Airlock.Runner` is an adapter interface. Which one runs the work is
configuration, and nothing above changes when it does.

| Orchestrator | Use it for | Isolation |
| --- | --- | --- |
| `Airlock.Runner.Kubernetes` | **The default.** AKS, GKE, EKS, or k3s locally | The cluster's, via `runtimeClassName` |
| `Airlock.Runner.Firecracker` | A deployment with no cluster | A microVM per session, arranged by hand |
| `Airlock.Runner.Northflank` | No infrastructure of your own: a service per session on Northflank | Northflank's, a microVM per workload on its cloud |
| `Airlock.Runner.Agent.FlyMachines` | No infrastructure of your own: a Fly.io Machine per session, from your image, reached through its agent | Fly's, a Firecracker microVM per Machine |
| `Airlock.Runner.Host` | Development only | **None.** Not a weaker boundary; no boundary |

Kubernetes is the default because a cluster supplies the isolation, the image
distribution and the scheduling that the microVM path asks you to build
yourself — and because it is the portable choice: on Cloud Run and Fargate,
which permit no nested virtualisation and no privileged containers, driving
Firecracker is not slower but impossible.

Firecracker is kept and supported for the deployment that has no cluster: a
single machine, an air-gapped installation, a developer who wants the real
boundary without standing one up. It arranges its own isolation and asks more of
the host in return — a built guest image, and `priv/sandbox/host-setup.sh`.
Check the [launcher prerequisites](docs/firecracker.md#launcher-prerequisites),
including the private worker directory and scoped swap limit. [Upgrade the
host relay](docs/firecracker.md#monitor-recovery-and-upgrades) with the library.
[PID isolation](docs/firecracker.md#pid-isolation-and-diagnostics) requires relay
launch version 3 and a host kernel with `CONFIG_PROC_CHILDREN`. The [local qualification target](docs/firecracker.md#local-qualification)
checks guest isolation, host limits, firewall enforcement and credential
revocation in a disposable network namespace. Networked and offline workers can opt into
[dedicated host identities per monitor](docs/firecracker.md#dedicated-monitor-identities).
Firecracker remains experimental
for untrusted workloads. The [guest protocol guide](docs/guest-protocol.md)
covers compatible versions, optional features and rollback for Firecracker
and WebSocket agents.

```elixir
# Kubernetes needs no `adapter:` line; it is the default.
config :airlock, Airlock.Runner.Kubernetes,
  namespace: "airlock",
  image: "ghcr.io/absmach/airlock-workspace:1",
  # Defaults to `kata-qemu`, the name upstream kata-deploy installs, so a
  # cluster with Kata needs no line here at all. Name the cluster's own when it
  # differs -- `kata-vm-isolation` on AKS, `gvisor` on GKE, which is a
  # user-space kernel rather than a VM -- or nil to say these pods deliberately
  # share the node's kernel, which no production release will boot with.
  runtime_class: "kata-vm-isolation",
  resources: %{"limits" => %{"cpu" => "2", "memory" => "4Gi"}},

  # The gateway and the proxy run beside Airlock, on this machine; a pod is on
  # the cluster's network. This is what a pod calls this machine.
  host_service_address: "airlock.airlock.svc.cluster.local",

  # What turns the proxy from a convention into a boundary: one NetworkPolicy
  # per session, denying everything these two rules do not permit.
  egress_policy: %{
    proxy_cidr: "10.43.0.7/32",
    dns: %{namespace: "kube-system", selector: %{"k8s-app" => "kube-dns"}}
  }
```

[docs/kubernetes.md](docs/kubernetes.md) has the rest: the Service, the RBAC,
where to find that CIDR, and which CNIs enforce a NetworkPolicy at all.

A managed sandbox API needs no cluster and no host preparation, and is paid
for by the second while a session runs. What it asks instead is that this
machine's gateway and proxy be reachable from the provider's network, because
its sandboxes are not on yours. [docs/northflank.md](docs/northflank.md) covers
Northflank, including the one thing it cannot do: filter a session's egress.
[docs/fly-machines.md](docs/fly-machines.md) covers Fly Machines, which boot
your image and are reached through the agent the image starts -- the way any container
platform can be (`Airlock.Runner.Agent`).

Kubernetes reports isolation when a runtime class is configured. Verify
that the selected class provides the intended boundary. For egress, verify
that the cluster enforces the generated NetworkPolicy. Configure the host
to choose resource limits and placement from trusted settings.

```elixir
Airlock.Runner.start_session(%{
  app_id: id,
  purpose: :publish,
  resources: %{cpu: "2", memory: "4Gi"},
  placement: %{"nodeSelector" => %{"workload" => "sandboxed"}}
})
```

If a session still exists and the provider supports reattachment, another
node can take ownership after the host verifies the session identity.
Kubernetes attachment transfers the Lease to the new handle. Stop using
the old handle and drain in-flight work before the transfer.

```elixir
{:ok, session} = Airlock.Runner.attach(session_id)
```

`{:error, :not_supported}` from a provider whose sessions are local process
state is an honest answer — `Runner.Host` cannot look one up, and inventing a
session would be worse than refusing.

### Writing a provider

The [provider authoring guide](docs/providers.md) covers adapter callbacks,
session ownership and cleanup. The script `examples/contract.exs`
runs the shared test suite from a consuming application.

`Airlock.Runner.Stub`, `Airlock.Runner.Recording` and
`Airlock.Runner.RemoteStub` are available for testing applications that
use a runner. Host, RemoteStub and Agent.Local execute local commands.
They require both an explicit `:dev` or `:test` environment and
`allow_host_execution: true`. See [local configuration](docs/configuration.md#local-commands).

## Workspace transfers

Pass a relative subdirectory in `:path`. Airlock rejects absolute paths and
`..` components. Keep the host directory and its parents under your control
and allow only one writer at a time. Use a case-sensitive filesystem.

Archive-backed providers validate directory exports in a private staging
directory before installing them. A rejected archive leaves existing files
alone. A successful export removes files deleted by the session and preserves
excluded paths. Passing `:excludes` replaces the defaults, including `./.git`.
Use literal paths relative to the exported root. Keep secrets outside the
workspace.

Reserve **`.airlock-export`** at the workspace root. If a transfer returns
`{:error, :workspace_busy}`, check for an active export. After worker loss,
stop all writers, hold the host's exclusive workspace lock and take a backup.
Run `Airlock.Runner.recover_export(host_dir)` only under that lock. The
function cannot distinguish an active worker from a dead one.

- Before commit, recovery reverses any completed moves. After commit, it
  keeps the new tree and finishes staging cleanup. A clean directory returns
  `:ok`. Recovery can itself be retried under the same lock.
- On `{:error, :export_recovery_required}`, preserve the workspace and the
  staging directory. Inspect `previous/`, `incoming/` and the destination.
  Older workspaces without a journal need manual reconciliation.
- This covers process loss during archive-backed host installation. It
  does not repair partially imported guest files, provide atomic visibility
  to readers or guarantee recovery after power loss. See the
  [installation protocol](docs/ARCHITECTURE.md#workspace-installation).

Directory transfers use bounded temporary disk space. Airlock removes the
temporary tar if the transfer process dies while the BEAM stays up. Use a
private temporary directory per worker and reclaim it after worker shutdown.
For trusted inputs that must stay off host disk, use `Runner.import_archive/3`. A failed streaming
merge may already have written guest files. Treat `Runner.export_archive/2`
as untrusted tar bytes. Use `Runner.export_workspace/3` for host extraction.
See [transfer limits and failure handling](docs/ARCHITECTURE.md#workspace-archives).

## The workspace image

Airlock asks very little of an image: **`/bin/sh`**, because every command is
wrapped to carry a working directory and an environment; **`tar`**, because that
is how a workspace crosses the boundary; and a process that stays alive so the
pod can be exec'd into, which Airlock supplies unless `pod_command` says
otherwise.

Left to its own command, the reference image starts `airlock-guest-agent`, the
agent the microVM guest runs, listening for websockets on port 7000. That is how
a container platform with no exec API of its own is reached. It lets in only a
caller showing the token in `AIRLOCK_AGENT_TOKEN` (`Authorization: Bearer …`),
refuses to start without one of at least 32 bytes, and removes it from the
environment before running anything. TLS is the platform's to terminate in
front of it.

`ghcr.io/absmach/airlock-workspace:1` is a reference image meeting that contract
with a web toolchain on top — pinned Node, Playwright and its Chromium, and the
agent CLIs, running as a non-root user, with versions recorded at
`/etc/airlock-workspace-versions`. It is built from
`priv/images/workspace/Dockerfile`:

```sh
make image        # build it locally as airlock-workspace:dev
make image-load   # and load it into the local k3d cluster
```

Review redistribution terms for all installed components before publishing
an image. The full builds install third-party provider CLIs by default.
Image publication and library releases are separate decisions. For a
workspace without the CLIs, pass `--build-arg AGENT_CLIS=` to Docker.

Extend the reference image or replace it with a custom workspace.

```dockerfile
FROM ghcr.io/absmach/airlock-workspace:1
COPY my-harness /opt/my-harness
RUN cd /opt/my-harness && npm ci
```

Which agent CLIs it carries is a build argument, `AGENT_CLIS`: pinned npm
package specs separated by spaces, all three by default. A deployment that runs
one names just that one and saves several hundred megabytes:

```sh
docker build --build-context agent=priv/sandbox/agent \
  --build-arg AGENT_CLIS=opencode-ai@1.18.29 -t my-workspace priv/images/workspace
```

The browser is Playwright's headless shell, installed with only the system
libraries it needs.

No credential of any kind is baked in. What authorises a run is issued per run.

## What the host supplies

Airlock has no accounts, no users and no database. A run's lifecycle is
transactional with your billing, your tenancy and your authority to act, and a
library that brought its own tables would force its schema on you in exchange
for a proxy and a token. So it asks.

### Who holds a run — the other half of the boundary

This one is not configuration. **"A capability that dies with the run" is true
only as far as this answer is honest**, and Airlock cannot check it for you:

```elixir
defmodule MyApp.Jobs do
  @behaviour Airlock.AttemptAuthorizer

  # Asked on every gateway call, not once per run. `fence` is whatever already
  # tells one holder of an attempt from the next -- a lease generation, an
  # epoch counter. Airlock only compares it.
  def attempt_status(attempt_id) do
    case MyApp.Repo.get(Attempt, attempt_id) do
      %{state: "running", lease_epoch: epoch} -> {:running, epoch}
      %{state: "superseded"} -> :superseded
      %{} -> :finished
      nil -> :unknown
    end
  end
end
```

```elixir
config :airlock, Airlock.GatewayToken,
  attempt_authorizer: MyApp.Jobs,
  require_fence: true,
  secret_key_base: System.fetch_env!("AIRLOCK_SECRET")
```

A token carries the fence its run was held under when it was minted, so a run
that changed hands refuses the previous holder's token *while still running*.
That window — a worker that lost its lease, an attempt row no reconciler has
caught up with yet — is the one a boolean cannot see. The older
`attempt_runnable?/1` is still supported and gives exactly the behaviour it
always did, unfenced.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the seam in full: what a host
must guarantee, and what breaks silently if it does not.

### Gateway limits and revocation

Use a private, randomly generated signing key of at least 32 bytes. Rotating
the key invalidates outstanding tokens. The example requires a fence.
Hosts with only the boolean callback must omit `require_fence` and return
exactly `true` for runnable attempts. Tokens authorize multiple requests
while the attempt remains live. Reserve each call against the host's limits.
Never replay a model request solely because its reply was lost.

The inference gateway forwards only content type, cache policy, request IDs,
retry and rate-limit headers. It refuses encoded responses and drops headers
containing the literal provider key. If the key appears in the response body,
even across chunks, delivery stops. The guest may already have the HTTP
status and earlier bytes. Use trusted providers. This check cannot detect
transformed credentials. See [sensitive data](docs/ARCHITECTURE.md#sensitive-data).

| Setting | Default | Scope |
|---|---|---|
| `Airlock.GatewayToken.max_age` | 14,400 seconds | Maximum signed token age, a positive integer |
| `Airlock.ModelGateway.max_request_bytes` | 8,000,000 | Provider, setup and named service request bodies |
| `Airlock.ModelGateway.max_response_bytes` | 67,108,864 | Each upstream response, including streamed model output |
| `Airlock.ModelGateway.reauthorize_interval_ms` | 30,000 | Time between authorization checks while relaying model responses |
| `Airlock.ModelGateway.receive_timeout` | 600,000 ms | Upstream inactivity timeout |

The gateway checks authorization at entry and again before reservation.
Once response headers arrive it also rechecks during streaming, even when
the provider is quiet. Revocation, expiry, an unavailable authorizer or
a response over the limit stops the relay. Already delivered data and costs
may remain. A response whose headers have reached the client can end early
with its original HTTP status. Hosts using durable accounting must reconcile
partial and unknown usage, including a missing provider status.

Send a single `Authorization: Bearer` or `x-api-key` header and an uncompressed
model request. The gateway rejects provider redirects and disables automatic
retries. The default guest header allowlist is `accept`, `content-type`,
`user-agent`, `anthropic-version`, `anthropic-beta` and `openai-beta`.
A provider definition can replace this list with `:request_headers` using
lowercase names. The host retains control of the credential header.
Setup and named services authenticate their own requests and receive the
guest's service credentials. Configure trusted destinations for these routes.

### The rest, which is configuration

```elixir
# What a model call is attributed to, whether the run may pay for it, where it
# is recorded, and where a refusal is shown. Omit it and the gateway still
# forwards calls, recording nothing.
config :airlock, Airlock.ModelGateway, host: MyApp.Gateway

# Anything you keep inside the workspace directory. See
# `Airlock.Runner.workspace_excludes/0` -- this one is not tidiness.
config :airlock, Airlock.Runner, workspace_excludes: ["./.myapp"]

# Environment variables that must not reach a command on the host provider.
config :airlock, Airlock.Runner.Host, withheld_env: ~w(MY_OBJECT_STORE_TOKEN)
```

See `Airlock.AttemptAuthorizer` and `Airlock.ModelGateway.Host` for the
behaviours.

### Metering and limiting model spend

The gateway holds the credential, so it is the only place that sees what a
workload spent — and the only place that can refuse a call *before* it costs
anything:

```elixir
defmodule MyApp.Gateway do
  @behaviour Airlock.ModelGateway.Host

  # Asked before anything is forwarded. Once a request reaches a provider the
  # credential has been spent, whatever the answer turns out to be.
  def reserve(%{account: account}) do
    if Billing.within_allowance?(account),
      do: :ok,
      else: {:error, %{status: 402, message: "out of credit"}}
  end

  def attribution_for_attempt(id), do: MyApp.Jobs.attribution_for_attempt(id)
  def record_model_call(call), do: Billing.settle(call)
end
```

`reserve/1` is a gate, not an amount: the gateway cannot know what a call will
cost before making it. A host doing true reservation reserves a worst case here
and settles the difference in `record_model_call/1`, which carries whatever
token counts the provider reported.

It also carries what the call cost, where the provider says so: `cost_micros`
is what was charged, and `upstream_cost_micros` what an upstream provider
charged for a call made with the caller's own key — both as whole micro-units
of the provider's currency. Aggregators report these; Anthropic and OpenAI
called directly report nothing, and the field is then `nil` rather than a zero
neither of them claimed. Tokens are what a host bills for; these are what it
paid.

For a harder limit still, `c:Airlock.AttemptAuthorizer.attempt_status/1` is
consulted on **every** gateway call when its token is verified — so a host that
makes that answer entitlement-aware stops a run's calls without the gateway
knowing anything about billing.

## Development and tests

To reproduce CI, use Linux with Elixir 1.20.4, Erlang/OTP 29 and Rust 1.95.0
(including Cargo, rustfmt and Clippy). The checks also need GNU Make, tar,
gzip and `mke2fs` from e2fsprogs for the workspace disk test.

Start from a fresh checkout. The tests launch the guest agent locally on Unix
and loopback sockets. They require no VM, provider account or model key.

```sh
mix local.hex --force
mix local.rebar --force
make deps
make check
```

`make check` checks formatting, runs Clippy, compiles the library, runs the
Rust, Elixir and standalone HTTP suites, builds the docs, verifies the Hex package and runs
`mix hex.audit`. The package check compares the unpacked file list with
tracked sources. It runs the examples and consumer checks without optional
clients, then validates separate installations with the remote WebSocket
client and the Kubernetes client. These checks make no live provider calls.

`make check` also runs `make test-network-load` in a separate BEAM instance.
Eight concurrent clients send 1,152 model requests through the gateway.
The test checks both sides of the byte limits, retires the token and compares
upstream requests with host reservations, usage records and telemetry.
The proxy test fills 16 tunnels, checks 128 excess connections and revokes
one session. It then mixes 1,024 allowed, denied and stale CONNECT requests
and checks that the workers exit. Both tests use loopback and synthetic
credentials. The [Firecracker suite](docs/firecracker.md#local-qualification)
also drives both listeners from separate guests.

CI also runs `make audit-guest` for the Cargo and npm lockfiles. To run it
locally, install npm and `cargo install cargo-audit --version 0.23.0 --locked`.
This check contacts the RustSec database, crates.io and your npm registry.
It does not install preview packages or run their lifecycle scripts.

Use individual targets during development.

```sh
make test              # ExUnit with local fixtures
make test-network-load # concurrent gateway and proxy traffic on loopback
make test-server       # HTTP service with local Atom and Fly fixtures
make server-image      # build the management service container
make sandbox-test      # Rust guest protocol and WebSocket tests
make lint              # check formatting, Clippy and compilation
make check-package     # inspect and install the candidate locally
make test-kubernetes-local # create a disposable kind cluster, test it and remove it
make test-kubernetes-kata  # repeat with separate Kata guests on Linux x86_64 with KVM
make test-kubernetes   # against your selected disposable kubectl context
make qualify-kubernetes-budgets # disposable test cluster, explicit kubeconfig and image
make sandbox-image     # build the reference guest with its browser check
make test-sandbox      # boot the reference guest on KVM
make qualify-firecracker # exercise the firewall and two concurrent guests locally
make qualify-firecracker-pressure # check CPU throttling, full disks and recovery on private tmpfs
make sandbox-image-minimal
make test-sandbox-users # check multi-user isolation with the minimal guest
```

`make help` lists the rest.

ExUnit lists excluded suites in its output. Run live tests only on dedicated
infrastructure. The Fly and Northflank targets provision billable resources.
Use `make format` to apply the formatters locally.

For a [local Kubernetes check](docs/kubernetes.md#disposable-local-cluster),
use `make test-kubernetes-local`. It runs trusted BusyBox fixtures with the
node's default runtime. It does not require Kata or an existing kubeconfig.
With KVM available, [test the Kata runtime](docs/kubernetes.md#local-kata-check)
to check guest kernels, workspace separation and process restrictions.

To exercise the reference workspace image separately on a disposable k3d
cluster with the default container runtime, run the following commands.

```sh
make cluster       # a local k3d cluster, if you have none
make image-load    # build the reference image and load it in
AIRLOCK_TEST_RUNTIME_CLASS=none AIRLOCK_TEST_IMAGE=airlock-workspace:dev make test-kubernetes
```

## Letting a model choose

`Runner.exec/3` means "run this command" — right when the host decides what to
run, wrong when a model does. `Airlock.Tool` and `Airlock.Tools` are the other
arrangement: the model names something from a list, and four things are checked
before the tool's own code is reached.

```elixir
registry =
  Airlock.Tools.new([
    %Airlock.Tool{
      name: "fetch_allowed_source",
      version: "1",
      risk: :external,
      input: %{url: [type: :string, required: true]},
      run: &MyApp.Tools.fetch/2
    }
  ])

Airlock.Tools.call(registry, "fetch_allowed_source",
  %{"url" => "https://example.com"}, session: session)
```

1. **The name is on the list** — an undeclared one is refused, never guessed at.
2. **The registry is scoped** — a caller sees the tools the host allowed *that*
   caller, so a tenant cannot name somebody else's.
3. **The input is the declared shape** — and an **undeclared field is refused,
   not ignored**, which closes the gap where a model adds `"tenant_id"` and
   something downstream reads it.
4. **What the tool declared it needs, it has** — a tool wanting a sandbox is not
   run without one, and a `:destructive` tool is not run without approval.

Risk decides what a call *needs* rather than how bad it is: `:read`, `:analyze`,
`:reversible`, `:external`, `:destructive`. Airlock has no users to ask for
approval, so it refuses rather than pretends — the host asks, then calls again
with `approved: true`.

This is not a protocol. MCP and function-calling schemas are shapes a host puts
in front of it, and they change; what does not change is that the thing behind
them must refuse an undeclared name, an undeclared field, and a tool whose
stated requirements were not met.

## Known gaps

- **Firecracker needs a prepared Linux host.** Verify TAP networking, KVM
  access, resource limits and recovery on the actual worker.
- **The host owns the billing ledger.** The [local recovery test](docs/host-ledger.md#crash-and-concurrency-check)
  covers duplicate delivery and worker crashes. Verify settlement across
  account changes, interrupted calls and deleted applications in your deployment.
- **Egress enforcement on Kubernetes is the CNI's.** Airlock creates the
  NetworkPolicy; a CNI that does not implement one accepts it and enforces
  nothing, and no API says which you have. `restricts_egress: true` means a
  policy was created.

## License

Apache-2.0. See [LICENSE](https://github.com/absmach/airlock/blob/main/LICENSE).

For the optional Loom worker and durable gateway bridge, see the [integration contract](docs/loom-integration.md).
