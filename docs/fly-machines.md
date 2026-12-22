# Running on Fly Machines

`Airlock.Runner.Agent.FlyMachines` runs each session as a Fly app holding one
Machine started from the workspace image, created when the session opens and
deleted when it closes. Fly has no exec API worth the name, so nothing here
uses one: the image starts `airlock-guest-agent`, and every command, signal
and transfer is a websocket to it through Fly's proxy. That is
`Airlock.Runner.Agent`, the same on any container platform; this module is
only the part that is Fly's.

## What you need

- A Fly organisation and a token that can create and delete apps in it
  (`fly tokens create org`).
- The workspace image -- the reference one or one built on it -- where Fly can
  pull it: `registry.fly.io/<any app>:<tag>` after `fly auth docker`, or a
  public registry. It must start the agent, which the reference image does
  unless its command is replaced.
- A secret of at least 32 bytes. Each session's agent token is derived from it
  and the session id, so any node holding it can reach a session it finds.
- `:mint_web_socket` in the host's dependencies.
- This machine's model gateway, and its egress proxy if you use it, reachable
  from the internet: Fly's Machines are on Fly's network, not yours.
- A Machine limit to match. Fly caps an organisation at about 50 Machines
  until asked for more (billing@fly.io), and counts stopped ones too.

```elixir
config :airlock, Airlock.Runner, adapter: Airlock.Runner.Agent.FlyMachines

config :airlock, Airlock.Runner.Agent.FlyMachines,
  token: System.fetch_env!("FLY_API_TOKEN"),
  org: "my-org",
  image: "registry.fly.io/my-sandboxes:1",
  region: "fra",
  secret: System.fetch_env!("AIRLOCK_AGENT_SECRET"),

  # App names are global on Fly. Name the deployment, so two of them never
  # meet: a session's app is "<app_prefix>-<session id>".
  app_prefix: "airlock-prod",

  # A Machine's size. The default, shared-cpu-2x with 2 GB, costs about a
  # fifth of performance-2x with 4 GB. Shared CPUs run a build on burst
  # credit; a deployment whose builds outrun it can buy dedicated ones.
  cpu_kind: "shared",
  cpus: 2,
  memory_mb: 2048,

  # Ports a session may serve on, each published on the app's name with TLS
  # on its own number. What `expose/2` returns.
  exposed_ports: [5173],

  # Where this machine's services answer from the internet. See
  # `Airlock.Runner.Remote`.
  host_services: %{4300 => "https://gateway.example.com"}
```

### From the environment

`runtime_config/0` reads `FLY_API_TOKEN`, `AIRLOCK_FLY_ORG`,
`AIRLOCK_FLY_SANDBOX_IMAGE`, `AIRLOCK_FLY_REGION`, `AIRLOCK_FLY_SANDBOX_PREFIX`,
`AIRLOCK_FLY_SANDBOX_PORTS` (comma separated), `AIRLOCK_FLY_SANDBOX_CPU_KIND`,
`AIRLOCK_FLY_SANDBOX_CPUS`, `AIRLOCK_FLY_SANDBOX_MEMORY_MB` and
`AIRLOCK_AGENT_SECRET`, with
`AIRLOCK_SANDBOX_GATEWAY_URL` and `AIRLOCK_SANDBOX_EGRESS_PROXY_URL` as every
remote provider does. A variable left unset or empty sets nothing.

## What a session is

1. An app named `<app_prefix>-<session id>`, on a private network of its own,
   so nothing else in the organisation is reachable from it over Fly's
   private network. A name already taken is `{:session_exists, id}`, and
   nothing is deleted.
2. A shared IPv4 and an IPv6 address, both free, so Fly's proxy routes
   `<app>.fly.dev` to it.
3. An egress policy: TCP 80 and 443 and DNS, nothing else
   (`egress_ports: :any` lifts it).
4. One Machine from the image, with the session's agent token in its
   environment, the agent published on 443 and each exposed port on its own.
   It never restarts: a restarted Machine has a fresh root filesystem, which is
   a session that lost its workspace.

The session is ready once the agent answers through Fly's proxy. Stopping it
deletes the Machine first, then removes its empty app.

## Sessions left behind

The Machine's `airlock_held_at` metadata says when its holder last claimed it:
set at creation, and moved on by `renew_ownership/1`, which
`Airlock.Runner.Reaper` calls for every session its node holds. A session not
renewed for `lease_duration_seconds` (600 unless configured) is returned by
`list_abandoned/0`, whatever it was opened for -- a node that died, or a delete
Fly refused, which `stop_session/1` reports as an error. A Machine created
before the key existed is judged from when it was created.

```elixir
config :airlock, Airlock.Runner.Agent.FlyMachines, lease_duration_seconds: 600
config :airlock, Airlock.Runner, sweep_interval_ms: 600_000
```

## What it reports, and why

| Capability | Value | Because |
| --- | --- | --- |
| `isolated` | `true` | A Firecracker microVM per Machine. |
| `enforces_budgets` | Conditional | The session must pass the [Machine size check](#verifying-machine-size). |
| `restricts_egress` | **`false`** | Fly filters by port, not by name: anything that answers on 443 is reachable. |
| `exposure` | `:public`, or `:none` with no `exposed_ports` | Published ports answer on the app's public name. |
| `signals` | `[:term, :kill]` | The agent signals the command's process group. Closing the stream ends the command too. |
| `provisioning_ms` | `20000` | A Machine is created per session, which pulls the image onto a host. |

## Verifying Machine size

Airlock records the original CPU kind, CPU count and memory in MB in
`airlock_size`. It checks that the [Machines API](https://docs.fly.io/machines/api/machines-resource)
reports a started Machine with matching `config.guest` values before returning
a new session, transferring the holder, opening an agent channel or looking
up a port. A change to worker defaults applies only to new Machines.
Lifecycle hooks use the recorded size after recovery.

Missing or changed size evidence returns `{:error, :budget_unverified}`
even when the caller supplied no capability requirements. For an existing
session, `Runner.capabilities(session).enforces_budgets` also requires a
successful lookup with the current holder. These checks rely on Fly's
control plane and trusted metadata writers. They do not measure CPU time
or guest memory pressure, and they do not interrupt existing work.
Keep the original stop reference so cleanup can proceed after a resize.

## Paying for a session's Machine

A host that charges for sandboxes by how long their Machines run sets a
lifecycle hook (`config :airlock, Airlock.Runner, lifecycle: MyHost.Machines`,
see `Airlock.Runner.Lifecycle`). It is told when a session starts -- with when
its start was asked for, provisioning included, and its size as
`fly:<cpu kind>:<cpus>:<memory MB>` -- and when its Machine is gone, whichever
way it went: stopped by its owner, reaped after its owner died, or swept from
another node once its hold lapsed.

## Ownership and cleanup

Each Machine records `airlock_held_at`. The reaper renews held sessions in a
single pass with at most eight requests in progress; another pass starts only
after that pass completes and the renewal interval elapses. Registrations are
kept in supervisor-owned memory so restarting the reaper restores its monitors.
This is not durable node storage: a dead node's sessions still rely on sweeping.

`Runner.attach/1` is a handoff. It refreshes the timestamp and replaces
`airlock_holder` under a [Machine lease](https://docs.fly.io/machines/api/machines-resource).
Renewal and deletion take that same lock and check the holder again.
New agent channels and port lookups check ownership before use. A handoff
does not disconnect open channels or cancel work already admitted. Close
streams before transfer. Restrict permission to attach to trusted workers.

Listing expired Machines never claims them. Under the lock, cleanup verifies
the holder again, checks expiry for sweeps, writes `airlock_stopping`, then
deletes the Machine with the lease nonce. A marked Machine rejects attach,
renewal and new work. The next sweep can retry immediately after the lock
expires. A lost create reply may also leave a Machine. Save a
[creation reference](../README.md#recovering-a-cloud-start) before provisioning.
It identifies the initial holder and allows a read-only lookup without
claiming the Machine. An empty app can still receive a delayed Machine.
Airlock disables automatic retries on mutations.

Airlock checks the organization, app ID and empty Machine list before
[deleting an app](https://docs.fly.io/machines/api/apps-resource) without
force. A sweep tracks empty apps by ID and waits a full hold interval
before removal. Reserve the prefix for Airlock and never reuse session IDs.
The final app delete uses a name, so serialize changes to the namespace.
An unresolved stop remains open until the app is observed absent.

Drain existing sessions before upgrading workers. Machines without
`airlock_size` cannot be attached. Saved stop references with the original
app, Machine and holder identities still work without the size field.

These control-plane locks add API calls. Qualify request latency, rate limits
and renewal age under the deployment's actual concurrency before raising limits.
The fake-provider suite tests the protocol; it does not establish live Fly
metadata behavior, capacity or outage recovery.

## What it cannot do yet

- **Start fast.** Creating a Machine takes seconds to tens of seconds. A pool
  of stopped Machines, claimed with Fly's lease API, would start in under one.

## Testing

`test/airlock/runner/fly_machines_test.exs` runs the provider contract against
a fake of the Machines API whose Machines are real agents on this machine.
`make test-fly` runs it against Fly itself; see that lane's moduledoc.
