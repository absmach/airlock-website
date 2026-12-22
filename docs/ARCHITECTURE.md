# Airlock — architecture

## Summary

Airlock is a **framework**: it owns a boundary, and delegates running the work to
a **pluggable orchestrator**.

The split is the whole design. Isolation is a commodity — a Kata runtime class,
a Fargate task and a Cloud Run instance each put a workload in its own virtual
machine without being asked. What none of them supplies is the part that decides
whether an *isolated* workload is safe to hand a language model, and that part is
what Airlock is.

```
   ┌── Airlock's, and portable across every orchestrator ──────────┐
   │                                                               │
   │  ModelGateway   a credential the workload cannot spend        │
   │  GatewayToken   a capability that dies when the run does      │
   │  Egress         a hop checked by name and by resolved address │
   │  Reaper         a session that cannot outlive its owner       │
   │  Runner         the seam ─────────────────────────────┐       │
   └───────────────────────────────────────────────────────┼───────┘
                                                           │
   ┌── the orchestrator's, and swappable ──────────────────▼───────┐
   │                                                               │
   │  boot a sandbox · distribute an image · prepare a node        │
   │  bound CPU and memory · decide where work runs · schedule     │
   │                                                               │
   │  Kubernetes   │   Firecracker   │   Host   │   yours          │
   └───────────────────────────────────────────────────────────────┘
```

Read the top box as "what you would have to build yourself on any platform" and
the bottom as "what you should never build yourself if a platform will do it".

| Property | Mechanism | What an orchestrator gives you instead |
| --- | --- | --- |
| A credential it cannot spend | `Airlock.ModelGateway` | A Secret or an environment variable, which the workload can read |
| A capability that expires with the work | `Airlock.GatewayToken` | An expiry chosen in advance, still valid after the run is cancelled |
| Egress narrower than an address | `Airlock.Egress` | L3/L4 rules: VPC egress, security groups, NetworkPolicy |
| A session bound to its owner | `Airlock.Runner.Reaper` | A workload that keeps running, and keeps billing |

## What is untrusted

Treat everything the host runs through `Airlock.Runner` as untrusted.
Examples include a provider CLI directed by a model, `npm install`
executing lifecycle scripts from a generated `package.json`, `npm run build`
executing a generated `vite.config.ts`, a headless browser running generated
JavaScript, and a dev server running for as long as a preview is open.

A model's own permission flags — `--permission-mode`, `--tools`,
`-s workspace-write` — are settings **inside** the process being contained. They
reduce the chance of an accident. They are not a boundary against a process that
decides to ignore them, and nothing here treats them as one. OTP supervision is
not a boundary either: it restarts processes, it does not confine them.

### The adversaries

1. **A workload that is merely wrong.** The common case, and contained by
   verification rather than by isolation.
2. **A prompt-injected model.** The prompt, or content the model reads while
   working, steers it into running commands nobody asked for. This requires no
   vulnerability in the host at all.
3. **A deliberately hostile tenant.** Signs up and submits input written to make
   the run read another tenant's data or the platform's credentials. An `npm`
   lifecycle script is the shortest path: it executes during install, before any
   verification runs.

**Adversary 3 is the design point. Adversary 2 arrives at the same place without
anyone intending it**, which is why a boundary and not a policy is required.

## The three mechanisms

### Credential brokering

The obvious way to let a workload reach a model provider is to put the API key
in its environment. That hands a spendable credential to the exact code the
isolation exists to contain, and no amount of isolation helps: a prompt-injected
model or a hostile lifecycle script reads an environment variable.

So the key stays on the host. `Airlock.ModelGateway` listens on an address the
workload can reach, accepts a token, attaches the real credential and forwards
the call. What a workload can steal is a token that buys model calls for the
remainder of its own run — which it was going to get anyway — rather than an
account.

Responses are streamed rather than buffered. At least one provider CLI gives up
after two minutes of silence, so buffering turns a slow answer into no answer.

### Attempt authorization and revocation

`Airlock.GatewayToken` names a run and can bind to its current holder.
The gateway validates a single token on entry and again after reading the
request and resolving credentials. A durable host must atomically validate
spending authority when it reserves a call. Reusing an active token is
expected. A reservation ID identifies one call and survives capture retries.

During response streaming, authorization checks run every 30 seconds by
default. The gateway cancels its upstream request on revocation, timeout,
client write failure or response limit. Checks may be delayed while waiting
for response headers, blocked on I/O or running a host callback. Providers
may continue processing after disconnection. Keep reservations for partial
and unknown usage until reconciled.

Provider requests use an explicit header allowlist. The gateway removes
connection-specific fields on each hop following
[HTTP connection semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-7.6.1).
It never follows upstream redirects. A setup or named service must enforce
its own authorization.

### Egress by name and by resolved address

`Airlock.Egress` is a CONNECT proxy, and it has three properties that L3/L4
controls cannot express:

1. **The workload resolves nothing.** It asks for a hostname and the proxy
   resolves it. That closes DNS as an exfiltration channel as well as a lookup
   one — data smuggled in query names has nowhere to go.
2. **The name is checked, and so is the address behind it.** A destination must
   be on the allowlist *and* the address it resolved to must be one a workload
   may reach at all. The name alone is not enough: a permitted hostname
   resolving to `10.x`, to `127.0.0.1`, or to a cloud metadata endpoint would
   otherwise be a clean route in. On managed platforms this matters most,
   because the metadata endpoint is how workload identity is issued.
3. **An allowlist, not a denylist.** A denylist leaves the whole public internet
   open, which is enough to post a tenant's source to an attacker's server.

Every allowlist entry is an intentional exfiltration destination for untrusted
code. Keep the list as short as the toolchain permits.

A deployment can also bind each session to **its own rules** instead of the
shared list (`Airlock.Egress.Sessions`), for a host serving many tenants whose
apps each need different services -- one tenant's auth provider, another's
payment sandbox or private registry -- and nothing the session next to them
may reach:

- **The rules.** `start_session(%{egress: rule})` takes one of `:none`, an
  exact origin, or `%{hosts: [...]}`: exact names, with a port where it is not
  443, and `*.domain` spelled out for the names under a domain (never the
  domain itself).
- **One credential per role.** A session can carry a credential per role --
  `%{credentials: %{"app" => rule, "agent" => :none}}` -- and each command is
  given one (`exec`'s `:egress`). A program in the same guest that must reach
  nothing gets a credential that permits nothing. Keeping it from reading
  another role's credential (separate users) is the guest's job.
- **Rules change while the session runs** (`Airlock.Runner.update_egress/2`):
  package registries while installing, then only what the run needs.
  Registration and policy changes run through the same local registry.
  Removed permissions terminate the affected socket owners. Forgetting a
  session terminates all its proxy workers. Registry loss closes established
  authenticated tunnels. Other nodes must revoke their own connections.
- **What the proxy does.** Each credential is held only in memory and
  forgotten with its session. The proxy applies that credential's rule: the
  name, then the same check on the address behind it. Each decision is kept
  per session, with the credential, for `Airlock.Runner.egress_log/1`.
- **Admitted only where enforceable.** The provider must report
  `session_egress` (its guests reach nothing but the proxy and the host's
  services). The proxy must run with `require_session: true`, so a guest that
  leaves its credential out is challenged rather than judged by the shared
  list.
- **No network for `:none`.** A Firecracker session started with `egress:
  :none` boots with no network interface at all.

## The attempt seam

Airlock has a boundary above it as well as below it, and it is the less obvious
one. The orchestrator seam answers *where work runs*. This one answers *what a
run is* — and Airlock defines just enough of that to be useful while owning
none of it.

A run's lifecycle is transactional with things Airlock has no business holding:
a host's billing, its tenancy, its authority to act at all. A library that
brought its own tables would force its schema and its migrations on every
consumer, in exchange for a proxy and a token. So Airlock has no accounts, no
users and no database, and asks.

What it asks is `Airlock.AttemptAuthorizer`, and it asks on **every gateway
call** rather than once per run:

    @callback attempt_status(attempt_id) ::
                {:running, fence} | :superseded | :finished | :unknown

### Why a boolean was not enough

The original question was "is this attempt still the run in progress", and it
covers the cases that motivated the token: cancelled, finished, retried onto a
successor. What it cannot see is *who* is carrying the attempt out.

Those come apart in one window. A worker loses its lease — a partition, a pause
long enough for a heartbeat to be declared stale — and a successor takes the
attempt over. Until the reconciler catches up, the ledger still reads running.
The boolean says yes. The orphaned worker's sandbox keeps spending the
credential on work that now belongs to somebody else.

The fence closes it. It is whatever the host already uses to tell one holder of
an attempt from the next — a lease generation, an epoch counter, a monotonic
token. Airlock never interprets it; a token carries the fence its attempt was
held under when it was minted, and every verification compares that against the
fence the attempt is held under now.

This is a narrower gap than a cancelled run, and worth being exact about rather
than overselling: a cancelled attempt is refused without any of this.

### What a host must guarantee

| | Why |
| --- | --- |
| Answered from the state that decides whether work may proceed | An authorizer reading a cache, or a second copy of the truth, permits exactly the calls the real answer would have refused |
| The fence changes when the holder changes, and never otherwise | One that changes on its own refuses a worker that is doing fine; one that survives a handover is a boolean wearing a new shape |
| Cheap | Every gateway call asks it |

A host that implements only the older `attempt_runnable?/1` keeps exactly the
behaviour it had, unfenced. `require_fence: true` refuses tokens that name no
holder, and is the statement that a deployment has finished moving.

### What breaks if the host gets it wrong

This is the one place where Airlock's central claim is not Airlock's to keep.
"A capability that dies with the run" is true only as far as the authorizer is
honest: an answer served from a stale cache, or a fence that never changes,
leaves a token working after the run behind it stopped — and the failure is
silent, because a token that verifies looks exactly like a token that should
have.

## The orchestrator seam

`Airlock.Runner` gives the host one interface for session ownership, command
execution, workspace transfer and cleanup. The configured adapter translates
these operations into calls to a provider. Run `Airlock.Runner.ProviderContract`
against each adapter and verify its deployment separately.

### How adapters share command handling

- `CommandEnv` formats proxy variables, applies caller overrides by variable
  name and encodes environment pairs for the guest agent. The adapter chooses
  the reachable proxy URL, credential and destinations that bypass the proxy.
  Network policy determines what the workload can actually reach.
- `WebSocketTransport` handles the Mint connection, HTTP upgrade and frame
  encoding and decoding in the socket process. It monitors the caller during
  the upgrade and preserves frames that arrive with the HTTP response.
  Kubernetes negotiates its exec protocol and maps numbered channels.
  Remote adapters pass frames to their provider's decoder.
- `StreamOutput` turns stdout and stderr into runner messages in arrival order.
  Each relay supplies the command status or transport failure. A disconnect
  without an exit status reports `:stream_closed`. The caller can distinguish
  a lost result from a command that ran and returned a nonzero exit code.

### What a provider must guarantee

Choose required capabilities for the workload and check them at startup.
Use the [provider security matrix](provider-matrix.md) for the evidence
behind each adapter's isolation, resource limits and network controls.
A session check can supply additional evidence about the running instance.
Test the actual infrastructure before admitting untrusted workloads.

### Providers today, and where this is going

Kubernetes is the default adapter. The standalone preview selects Fly
Machines explicitly. Other choices include Northflank, Firecracker on a
prepared host and local adapters for trusted development. See the
[provider guide](providers.md) for implementing a new adapter.

**`Runner.Host` provides no isolation.** Under it every execution runs as an
ordinary host process, as the worker user, in the same operating system as the
application. Such a process can read every other workspace, the worker's home
directory and any credentials in it, the host's own configuration and therefore
its database URL, and can connect to the control-plane database, to internal
services and to the cloud metadata endpoint. It refuses to run unless a
deployment sets both `allow_host_execution: true` and an explicit `:dev` or
`:test` environment. The local agent and remote test double have the same
requirement. See the [provider security matrix](provider-matrix.md) for
the evidence each adapter supplies.

**`Runner.Firecracker` runs on a prepared Linux host.** The operator
distributes pinned images, makes KVM available and provisions TAP devices
and firewall policy for networked sessions. Each networked guest needs a
free TAP. The default pool has eight devices. See [Firecracker host
operations](firecracker.md) and the [guest protocol](guest-protocol.md)
for resource ownership, recovery and upgrade requirements.

### What each layer stops

Under the Firecracker provider:

| Layer | Stops | Does not stop |
| --- | --- | --- |
| A VM with its own kernel | Escape through the breadth of the Linux syscall surface | Hypervisor and device-emulation bugs; CPU side channels between guests on one host |
| Read-only shared root filesystem | Anything a run does from reaching the image the next one boots | Writes to its own workspace, which is the point |
| Per-session workspace | Reaching another workspace, and persistence past the session | Anything within the run's own workspace |
| Network isolation plus the proxy | Guest-to-guest traffic, DNS, metadata endpoints, private networks, the open internet | What the allowlist names — a hostile package on a permitted registry is reachable by definition |
| Gateway plus run token | Obtaining a reusable account credential | Spending within its own run, which it was going to get anyway |

Under Kubernetes the top three rows are the cluster's, and the fourth is where
the two providers genuinely differ:

| Layer | Stops | Does not stop |
| --- | --- | --- |
| `runtimeClassName` | What that runtime class stops — a VM's kernel under Kata, a user-space kernel under gVisor | Everything, when it is unset: `capabilities/1` then reports `isolated: false` and a production boot is refused |
| A pod per session, `emptyDir` workspace | Reaching another session's tree, and persistence past the session | Anything within the run's own workspace |
| Proxy variables on every command | Every tool that reads them from reaching anything but the allowlist | A statically linked binary that ignores them — which is why this alone leaves `restricts_egress: false` |
| Per-session NetworkPolicy | What ignored the variables, given a CNI that enforces one | A CNI that does not implement NetworkPolicy, which accepts the object silently |
| Gateway plus run token | Obtaining a reusable account credential | Spending within its own run, as above |

### Sensitive data

The built-in provider adapters turn transport failures and control messages
into known categories and status codes. Provider error bodies, WebSocket close
text and arbitrary exceptions can contain request data. Keep them out of
logs and user-facing diagnostics. Custom adapters and host callbacks must
apply the same rule, including to telemetry and any refusal text they return
to the gateway.

Session and handle inspection hides metadata. Several processes that handle
credentials also redact OTP status reports. These safeguards affect diagnostics
only. Code running in the host can still read fields, serialize records and
access process memory. Protect stored records and crash dumps. Command output
and workspace transfers preserve application data, including any secrets a
workload writes.

The inference gateway checks for the exact provider key in response headers
and streamed bytes. It holds a possible prefix until it can rule out a match
or the response ends cleanly. A match in the body cancels the upstream call
and triggers accounting for an interrupted response. This catches accidental
echoes. A provider can still disclose a key in fragments or another encoding.
Choose trusted upstreams and keep service routes under their own authentication
and response policy.

### Workspace archives

The built-in archive providers pack host directories into private temporary
files, validate them, then upload in chunks. The remote WebSocket transport
waits for queued writes to drain after roughly 1 MiB. Directory exports require
space for a bounded tar file and a staged copy of the incoming workspace
alongside the current tree. The shared-filesystem development adapter copies
subdirectories directly and provides no isolation.

For each temporary tar, a separate process monitors the transfer caller
before creating its private directory. The caller still owns the sockets
and consumes the stream. Normal returns and exceptions wait for cleanup.
If the caller dies, the monitor removes that directory asynchronously.
The monitor never scans for other transfers or removes the installation
journal. If the entire VM exits or cleanup fails, the tar can remain.
Use a private `TMPDIR` per worker and reclaim it after all its writers exit.

`Airlock.Limits` defaults to 2 GiB of expanded file data, 250,000 entries
and 120 seconds per packing or validation pass. Each implicit parent directory
counts once. Hard links must reference earlier regular files and each copy
counts toward the byte budget. The wire allowance adds 1 KiB per permitted
entry to the file data allowance for tar headers and padding. Raw archive
streams have this byte bound. They bypass host content validation and must
come from a trusted source on import. Provider storage quotas and limits on
concurrent sessions remain necessary.

The reader accepts UTF-8 paths up to 4096 bytes and 128 components. It
limits link resolution to 40 hops, tar metadata to 64 KiB per record and
64 MiB total, and checks end blocks and gzip integrity. A protected path
cannot be replaced through a new file, symlink or an ancestor. Validation
finishes before workspace installation. The low-level `Airlock.Archive.unpack/3`
itself writes incrementally and requires a disposable destination.

### Workspace installation

The host must own the workspace and its parents and serialize writers.
Airlock claims `.airlock-export` with an exclusive directory creation, stages
the incoming tree there and saves replaced entries under `previous/` using
their relative paths. Ordinary rename errors trigger rollback. A failed
rollback returns `{:error, {:rollback_failed, path}}` and leaves the directory
for recovery.

Before the first move, Airlock publishes a checksummed journal of relative
paths, move directions and source device and inode numbers. A plan above
64 MiB fails before installation. After the last move a single rename
replaces that journal with a completion marker. Recovery under the host's
exclusive lock reverses incomplete plans in reverse order. It recognizes
moves already undone and refuses mismatched identities and linked parent
directories. A completed install needs only staging cleanup.

The checksum detects corruption. Protect the journal from other writers,
including guest processes. Never edit the trees between a crash and recovery.
In-place edits can retain the same inode. A crash before the first marker or
during final marker removal can leave an unrecognized staging directory.
Follow [workspace recovery](../README.md#workspace-transfers) and keep
independent backups for data that must survive a host failure.

### Ownership

`Airlock.Runner.Reaper` ends a session when the process that opened it goes
away, *however* it goes away. Every caller already releases its own session —
a `try/after`, a `terminate/2` — and all of those depend on the caller getting a
chance to run code. The interesting deaths are the ones where it does not:
`Task.shutdown(task, :brutal_kill)` runs no `after` block, and
`Process.exit(pid, :kill)` cannot be intercepted at all.

On a managed runtime this matters more, not less: an orphaned task is a running
bill, not only a leak.

## Residual exposure

Stated rather than implied:

- The hypervisor and device-emulation surface, rather than the full Linux
  syscall surface. Smaller, but not nothing.
- CPU side channels between workloads sharing a physical host.
- The host-side control plane itself: the gateway, the proxy, the workspace
  archives the host packs and unpacks, and the runner process.
- Whatever the allowlist names. A workload reaches the package registry, so a
  malicious package published to that registry is reachable by definition.
- Under a remote provider, the gateway and the proxy published to the internet
  so its sandboxes can reach them. The proxy asks for no credential and has to
  be fenced to the provider's egress addresses by whatever fronts it.
- Under `Runner.Host`, everything in the section above. It is not a weaker
  boundary; it is no boundary.

## Known gaps

- **Firecracker requires host qualification.** Test the host network, resource
  ceilings and cleanup on each worker profile before accepting untrusted jobs.
- **Egress enforcement under Kubernetes is the CNI's.** The adapter creates a
  per-session NetworkPolicy when `egress_policy` is configured, and a CNI that
  does not implement NetworkPolicy accepts the object and enforces nothing.
  Airlock cannot detect that, so `restricts_egress: true` means "a policy was
  created" and the operator owns the rest. See `docs/kubernetes.md`.
- **A Lease that cannot be renewed eventually looks like an abandoned session.**
  Both providers now prove ownership before sweeping — the microVM one with an
  OS pid, the Kubernetes one with a `coordination.k8s.io/v1` Lease its holder
  renews. The pid needs nobody to maintain it; the Lease does, so a node cut
  off from the API server for longer than `lease_duration_seconds` has its live
  sessions become sweepable. The default renews three times per lease, and the
  failure needs a second replica booting inside that window to do any harm.
- **Gateway forwarding is tested against stand-in upstreams**, not a real
  provider account. Each deployed provider endpoint still needs one manual
  compatibility check.
- **Cgroup enforcement depends on a usable user systemd manager.** A misprepared
  worker can boot isolated guests without host CPU, memory and process ceilings;
  `capabilities/1` reports this as false rather than hiding it.

## Planned session lifecycle extensions

[Session lifecycle evolution](session-lifecycle.md) proposes warm Kata capacity,
workspace suspension, full checkpoint/restore and wake-on-request routing inside
Airlock. It describes future work, not current provider capabilities.
