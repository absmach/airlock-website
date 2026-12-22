# Airlock release roadmap

Proposed scope for the first public release. The checklists describe work to
verify before making a claim about a release. See the [architecture](docs/ARCHITECTURE.md)
for the current design.

Airlock lets applications run agent workloads in a sandbox, control outbound
access and broker model calls without handing the workload a provider key.
The host decides who may run work, authorizes each attempt and owns billing.
The configured runtime provides isolation. Airlock reports which guarantees
the selected deployment can enforce.

## One implementation, two ways to run it

Keep the Elixir library as the reference implementation. A host can supervise
it directly. The [standalone server](server/README.md) calls the same runner
and uses Atom for identity and access decisions. Both modes must pass the same lifecycle
and policy tests. Keep the Rust guest agent and relay. Keep Firecracker
coordination in Elixir unless a concrete runtime requirement changes that choice.

| Component | Responsibility |
| --- | --- |
| Host application | Identity, entitlements, workflow decisions, pricing and durable business records |
| Airlock library | Session ownership, provider contracts, egress rules, model authorization and usage reports |
| Provider | Provisioning, isolation, resource limits and evidence of termination |
| Optional server | Atom integration, tenant-scoped lookups, durable operation records, recovery and an HTTP API |

## 1. Establish a reproducible baseline

- [x] Reconcile the guest changes (`48cde98`) with main (`8d302f4`) and
      gateway backoff (`031657f`). The Fly machine sizing proposal is separate.
- [x] On a clean Linux checkout, check formatting, compile with warnings as
      errors, run ExUnit and the locked Rust tests, and build the documentation.
      Make the Rust integration tests launch the binary Cargo built for the
      current test profile. Dry-run the documented Make targets.
- [x] Add credential-free [CI](.github/workflows/ci.yml) for the Elixir and Rust suites.
- [x] Audit the Hex, Rust and npm preview lockfiles in CI. Reject RustSec
      warnings and withdrawn crate versions in the guest and relay.
- [ ] Run real providers on dedicated infrastructure with explicit opt-in,
      cleanup checks and spending limits.
- [x] Restrict the Hex package to source, documentation and runtime assets.
      Compare the unpacked inventory with tracked files after building the
      guest agent. Install it in a fresh consumer without optional providers.
- [x] Record consumer contracts and exercise them in the [package
      fixture](scripts/package/smoke.exs) and provider suites.

| Consumer contract | Entry points to preserve | Regression checks |
| --- | --- | --- |
| Embedded execution | `Airlock.Supervisor`, `Runner.validate_configuration!/0`, `with_session/2`, `exec/3`, workspace transfer, streams and exposure | Package fixture and `Runner.ProviderContract` |
| Gateway only | `ModelGateway` as a Plug, `GatewayToken`, `AttemptAuthorizer` | Package fixture and gateway token tests |
| Durable workflows | Caller-supplied session IDs, ownership renewal, `ModelGateway.DurableHost` admission and capture, [observed cleanup](docs/loom-integration.md) | Package fixture, durable gateway and Kubernetes cleanup tests |
| Session networking | `capabilities/1`, start-time egress, `update_egress/2`, `proxy_url/2`, `egress_log/1` | Session egress and proxy tests |

**Exit check** — A new contributor can reproduce the default test run without
cloud credentials, KVM, a cluster or a sibling repository. CI reports which
optional suites ran and which were excluded.

## 2. Make session outcomes reliable

- [x] Add `Runner.request_stop/1` for pending, unknown, failed and completed
      stops while retaining the legacy `Runner.stop_session/1` acknowledgement.
- [x] Share termination handling across explicit stops, owner death and
      sweeps. Notify the host of unresolved stops. Test conditional Pod deletion
      by UID, a delayed Fly deletion and a live Firecracker process at timeout.
- [x] Record Kubernetes stop intent on the bound Lease, fence renewals and
      handoffs by version, and retry delivery after a worker restart. Exercise
      provider outages, conflicts and stale handles against a loopback API.
- [x] Bind Firecracker teardown to the recorded monitor identity, retain
      unresolved launch and stop state and recover a real minimal guest
      after worker loss with `make test-sandbox-recovery`.
- [x] Fence Fly handoffs, mark interrupted stops and bind Northflank
      cleanup to the created instance. Exercise JSON stop records, lost
      replies and replacement workers against local provider fixtures.
      See [cloud stop recovery](README.md#recovering-a-cloud-stop).
- [ ] Qualify termination evidence for each provider, tie it to the original
      instance and verify duplicate-safe delivery. Retain enough information
      to recover after worker loss. Document how to revoke existing connections.
- [x] Observe [delayed cloud creates](README.md#recovering-a-cloud-start)
      without claiming a resource or replaying a request. Recover interrupted
      [workspace installs](README.md#workspace-transfers) after worker death
      at each rename boundary. Exercise both paths locally.
- [x] Reclaim temporary archives after transfer process death. Interrupt a
      partial export locally and a live [Firecracker import](docs/firecracker.md#resource-pressure-tests)
      on owner death and explicit stop. Verify cleanup and peer isolation.
- [ ] Cover delayed creates, duplicate requests, lost responses, stale owners,
      provider outages, worker restarts and shutdown during workspace transfer.
      Make uncertain outcomes queryable. Never replay a command or model call
      solely because its reply was lost.
- [x] Verify that a timed-out Firecracker exit check retains the disk and TAP.
      Exercise [receipt recovery](docs/firecracker.md#stop-receipts-and-delivery)
      after worker loss on KVM. Simulate an unavailable Kubernetes API and
      lost stop, delete and acknowledgement replies against a loopback API.
- [x] Require explicit stop acknowledgement for opt-in durable hooks. Exercise
      [a local host ledger](docs/host-ledger.md) across abrupt VM exit, concurrent
      delivery, account changes, conflicting reports and missing usage.
- [ ] Verify idempotent usage settlement with a durable host ledger under
      concurrent delivery and crashes on real deployments.

**Exit check** — Provider contract tests demonstrate that a failed or ambiguous
stop cannot produce a confirmed-stop event. Recovery converges when the
provider becomes observable again or reports what still needs operator action.

## 3. Qualify deployment profiles

- [x] Check declared isolation, egress and budget requirements at boot and
      before provisioning. Restrict Kubernetes placement to scheduling fields.
- [x] Run the Kubernetes contract on a [disposable local cluster](docs/kubernetes.md#disposable-local-cluster).
      Verify cgroup limits across handoff, in-cluster egress filtering,
      workspace transfers, cleanup and stop receipt recovery after restart.
- [x] Exercise [Kata on a local KVM host](docs/kubernetes.md#local-kata-check).
      Check distinct guest boot IDs, non-root execution, process restrictions
      and workspace separation across concurrent sessions.
- [x] Verify Firecracker monitor membership and exact CPU, memory and task
      ceilings at boot. Run [local KVM qualification](docs/firecracker.md#local-qualification)
      with temporary TAPs, firewall counters, live tunnel revocation, owner
      loss and competing stops. Record the [launcher review](docs/firecracker.md#production-review).
- [x] Check launcher path ownership, isolate writable mounts, clear monitor
      capabilities and limit descriptors, file growth and swap. Inspect live
      networked and offline monitors in the KVM qualification suite.
- [x] Detach the host root in the monitor mount namespace. Qualify
      [dedicated host identities](docs/firecracker.md#dedicated-monitor-identities)
      for offline monitors, including worker loss, pool exhaustion and reuse.
- [x] Qualify [networked monitors with dedicated TAPs](docs/firecracker.md#networked-monitors-with-dedicated-taps)
      in a disposable namespace. Verify ownership, cross-session separation,
      credential revocation and cleanup after worker loss.
- [x] Isolate Firecracker PIDs, record the child before exec, bound diagnostic
      processing and support a shared session limit across worker restarts.
- [x] [Exercise Firecracker under resource pressure](docs/firecracker.md#resource-pressure-tests).
      Verify CPU throttling, concurrent admission, guest disk isolation and
      stop recovery with no free bytes or inodes on an isolated tmpfs.
- [x] Recheck the original Firecracker limits after worker loss and reject
      live quota changes. Gate local command providers in development and test.
- [x] Compare Kubernetes admission records, Pod specifications and applied
      limits on startup and handoff. Test drift and missing evidence through
      a loopback API and provide a [live budget check](docs/kubernetes.md#live-budget-qualification).
- [x] Verify Fly Machine sizes and Northflank deployment plans against provider
      records before work and recovery. Test drift, changed worker defaults
      and cleanup with older stop references against loopback APIs.
- [ ] Verify actual enforcement on deployed Kubernetes, Fly and Northflank
      sessions, including exact resource limits and recovered instances.
- [x] Publish a [provider matrix](docs/provider-matrix.md) with runtime versions, isolation, network
      enforcement, budgets, recovery and stop evidence. Distinguish tests
      against fixtures from tests run on actual infrastructure.
- [ ] Qualify one real deployment end to end before recommending it for
      untrusted work. Verify network enforcement, resource limits, credential
      revocation, cross-session separation, owner loss and cleanup under load.
      For Firecracker, close the gaps in the launcher review and verify the
      deployed network and resource controls on a dedicated host.
- [x] Bound local proxy connections, revoke open tunnels on policy changes
      and test gateway authorization, header filtering, byte limits, stream
      cancellation and partial usage against loopback services.
- [x] Exercise gateway and proxy limits under concurrent loopback traffic with
      `make test-network-load`. Check synthetic credentials in local logs and
      the full refusal and usage event payloads. Verify independent policy
      changes from two [Firecracker guests](docs/firecracker.md#local-qualification).
- [x] Stage and validate workspace exports before installation. Bound archive
      transfers, test rollback, and verify transfers with the minimal KVM guest.
- [x] Test provider diagnostics and logs with synthetic secrets, block literal
      credential echoes in gateway fixtures and check the host relay's process
      arguments and environment with the minimal KVM guest.
- [ ] Qualify archive transfers and secret redaction on live providers. Test
      gateway and proxy limits under sustained load on real infrastructure.
- [x] Emit startup latency, stop outcomes, refusals and usage events. Measure
      local ownership and publish host-supplied cleanup counts, oldest request
      age and unsettled usage. Test event payloads with synthetic secrets.
- [ ] Check the deployment's exported logs and traces for credentials and
      workspace content, including HTTP instrumentation and host callbacks.

**Exit check** — For each recommended profile, publish reproducible test steps,
the tested configuration, results, limitations and a recovery runbook. Mark
unqualified providers experimental.

## 4. Prepare the library for outside users

- [x] Preserve existing entry points and allow gateway and egress listeners
      to run without the runner. Verify the [gateway example](examples/gateway.exs)
      with no optional clients and test separate WebSocket and Kubernetes
      installations against the unpacked package.
- [x] Support host-defined session labels and preserve them on reattachment.
- [x] Replace product-specific defaults,
      private paths and stale examples. Provide migration notes and a
      deprecation window for existing configuration keys.
- [x] Separate [Firecracker boot, networking, storage and cleanup](docs/firecracker.md)
      behind the provider contract. Share [guest protocol negotiation](docs/guest-protocol.md)
      and document version compatibility, feature checks and upgrade combinations.
- [x] Ship [trusted local and gateway examples](README.md#try-the-library-locally),
      an [isolated deployment checklist](docs/kubernetes.md#deployment-checklist)
      and a [provider authoring guide](docs/providers.md). Check the examples
      from a fresh checkout and explain their trust assumptions before use.

**Exit check** — An external developer can install the candidate package, run
the examples and determine which guarantees their chosen provider offers.
Existing consumer fixtures pass or have a tested migration path.

## 5. Review the public release

Run the [local release checks](MAINTAINING.md#prepare-a-library-candidate)
on the proposed revision while the repository is private. The standalone
server can be published as a preview. Qualify each deployment on real
infrastructure before recommending it for production.

- [x] Add [contribution](CONTRIBUTING.md), [maintenance](MAINTAINING.md),
      [support](SUPPORT.md) and [private reporting](SECURITY.md) instructions.
      Document changes and compatibility in the [changelog](CHANGELOG.md).
- [ ] Confirm a private reporting channel with a harmless test and verify
      that maintainers can receive and triage it.
- [x] Provide a local Hex artifact and dependency inventory with
      `make release-inventory`. Check the package contents against source.
- [x] Include Airlock and Hex package notices in the standalone release
      and compare its application manifest with the container contents.
- [ ] Review Apache-2.0 licensing, authorship, notices and redistribution terms
      for dependencies, guest images, kernels and bundled tools. Record the
      origin and digest of shipped artifacts.
- [ ] Review every branch and tag, commit metadata, issues, pull requests,
      release assets, CI logs and artifacts for private material. Scan the
      full history for credentials and rotate any exposed credentials. Keep
      sensitive findings in a private tracker. Review any history changes
      separately with maintainers and consumers using pinned revisions.
- [ ] Build release artifacts from a clean, reviewed revision. Verify checksums,
      dependency inventory, installation and rollback. Review release credentials
      and permissions separately from pull request automation.
- [ ] Review the final diff and rerun checks on the merge candidate. Obtain
      maintainer approval for the merge and separately for making the
      reviewed repository public.
- [ ] Once public, run [CI](.github/workflows/ci.yml) and verify that the
      release checks pass on the approved revision. Review packages and
      images separately before publishing them.

GitHub documents the [visibility of Actions history and logs](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility)
and the [scope of secret scanning](https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning).
The [Hex build guide](https://hex.hexdocs.pm/Mix.Tasks.Hex.Build.html) describes
how to inspect package contents locally.

## Standalone server preview

The [single-node preview](server/README.md) targets Fly Machines.
Local tests use a provider fixture and the real Rust guest agent.

- [x] Define the [v1 HTTP interface](server/openapi.yaml) for sessions,
      workspace transfer, commands and bounded output.
- [x] Use Atom for tenant authentication and authorization, enforce quotas,
      and reserve provider and listener configuration for the operator.
- [x] Supervise session owners independently of HTTP connections and persist
      admission, ownership and mutation records before their associated effects.
- [x] Test duplicate creation, denial, tenant isolation, interrupted commands,
      stalled downloads, expiry and restart reconciliation locally.
- [x] Look up [command and upload receipts](server/README.md#check-a-lost-command-or-upload-reply)
      by key. Exercise lost replies, a drain during upload, restart, backup
      and expiry while keeping command output out of the ledger.
- [x] Recover a [lost creation reply](server/README.md#check-a-lost-create-reply)
      by key without a second POST. Exercise both clients with real Atom
      and simulated Fly, including a lost reply after admission.
- [x] Build a separate container with health checks, drain on shutdown,
      a configuration guide and an [HTTP client example](server/example.sh).
- [x] Run a real Atom instance with two disposable tenants and simulated Fly.
      Provide a [live qualification command](server/README.md#qualify-the-service).
- [x] Add [structured audit events and optional Prometheus metrics](server/ops/README.md).
      Test alert rules, log redaction and cleanup age across restarts.
- [ ] Qualify the service against a dedicated live Fly deployment with Atom.
      Record provider limits, cleanup evidence and resource usage during load.
- [x] Require explicit initialization and a single writer. Test recovery from
      interrupted writes, missing records, full storage and offline backups.
      Offer configurable retention for confirmed stops.
- [x] Rehearse [first-preview adoption and rollback](server/README.md#upgrade-an-existing-preview)
      on disposable volumes. Preserve tenant reservations, unresolved starts
      and command receipts across the offline upgrade.
- [x] Block startup of restored ledgers until operator review. Compare Fly
      inventory and ownership without mutating resources. Test stale snapshots,
      changed owners and delayed creates locally.
- [ ] Qualify the operator procedure for a permanently ambiguous create and
      a stale backup against actual provider evidence before recommending
      unattended production use.

Defer more SDKs, warm pools, snapshots and multi-node service coordination
until the relevant use cases and measurements justify them. The existing
[session lifecycle proposal](docs/session-lifecycle.md) covers those runtime options.
