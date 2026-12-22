# Session lifecycle evolution

Status: proposed design, 2026-09-25. These capabilities are not implemented.

Build efficient sandbox lifecycle management into Airlock, drawing on Agent
Substrate's mechanisms while retaining Kubernetes/Kata. Airlock owns this
implementation; adopting AX or deploying Substrate is not a prerequisite.
Loom continues to own workflows, approvals, budgets, attempt authority and
decisions about uncertain external effects.

## Current implementation

The Kubernetes runner creates one pod, NetworkPolicy and ownership Lease per
session. Its workspace is an emptyDir, lost when the pod is deleted. Attaching
finds an existing pod; it does not restore a saved process image. The Reaper
monitors the caller, renews ownership and stops sessions when callers die.
Gateway tokens can be fenced to the host's current attempt holder.

Dormancy needs an explicit lifecycle contract so suspended sessions are not
mistaken for abandoned sessions. A Kubernetes ownership Lease is not itself an
exclusive distributed claim or a substitute for the host's authority fence.

## Capabilities to adopt

| Mechanism | Airlock direction |
| --- | --- |
| Warm capacity | Bounded pool of ready, unused Kata pods |
| Stable session identity | Resolve a session ID to its current execution or snapshot |
| Workspace suspension | Preserve declared files durably and release compute |
| Full hibernation | Preserve supported VM/process and filesystem state |
| Wake on request | Authorize, resume once, resolve the current endpoint, forward |
| Reclamation | Explicit idle policy, retention, cleanup and resource measurements |

Warm pods reduce startup delay but consume idle resources. Hibernation releases
compute but adds snapshot and restore costs. Measure these benefits separately.

## Phase 1: warm Kata pods

Add an opt-in pool behind the Kubernetes runner, supervised by Airlock. Kubernetes
still places pods and supplies Kata isolation. Start with pristine pods assigned
once and deleted at session end. Cross-session reuse requires a separately
qualified reset mechanism; removing files alone is insufficient.

Match pools on image digest, runtime class, resources, placement, security
configuration, workspace layout and network policy. Bound pool size and idle
expiry. On exhaustion or incompatibility, use ordinary provisioning within the
caller's admission and timeout limits.

Unused pods run a trusted idle entrypoint with restrictive networking, no tenant
data and no session credentials. Claim atomically using Kubernetes object version
preconditions and an assignment generation. Establish ownership and policy before
importing tenant data or admitting execution. Quarantine uncertain assignments
until reconciled; never return a used pod to the pristine pool. Validate actual
CNI enforcement before execution, not merely creation of a NetworkPolicy object.

Acceptance: concurrent claims cannot share a pod; assignment crashes cannot leak
credentials or return used capacity to the pool; incompatible specifications are
rejected; existing cold provisioning and provider contracts still pass. Measure
p50/p95 readiness and pool memory cost against ordinary provisioning.

## Phase 2: durable sessions and workspace suspension

Introduce optional host-backed session repository and snapshot-store contracts.
Airlock defines lifecycle transitions; the host supplies durable storage and
authoritative permission checks through public callbacks. Workflow, billing and
tenancy tables remain host-owned. This is an explicit expansion beyond Airlock's
current dependence on provider state and in-memory monitors.

Retain session/scope identity, immutable runtime specification, lifecycle state,
revision, assignment generation, execution binding, snapshot reference and retention
deadline. Persist operation identities and use compare-and-swap transitions.
Resolve current assignments for commands, streams, exposure and teardown; stale
Session structs must not bypass authority checks.

Proposed states: provisioning, running, suspending, suspended, resuming, stopping,
stopped and reconciling. A timeout with an uncertain remote outcome enters
reconciliation; it is not evidence that the action never happened.

Workspace suspension preserves declared files, not process memory or connections.
Files outside declared retained paths do not survive. Toolchains belong in pinned
images or explicitly retained data. Suspend at a host-approved quiescent boundary
with no active commands, streams or unknown writers. An archive of a concurrently
mutating workspace is not a consistent snapshot.

Suspend blocks new execution, durably commits and verifies a snapshot, then deletes
the pod and confirms compute removal before reporting suspended. Retain recovery
evidence at each step. Resume claims a new assignment, verifies current authority,
provisions compatible capacity, restores files and installs current policy and
credentials before execution. Old assignments must not control new execution.

Transfer ownership explicitly to a durable lifecycle custodian for suspension.
Keep caller-death cleanup as the default for ordinary sessions. Absence from the
Reaper or expiry of a pod Lease alone must not delete retained state. Make snapshot
cleanup retryable, bounded by retention and observable.

Acceptance: restart during each transition; concurrent resume; cancellation racing
with restore; missing/corrupt snapshots; old-owner commands; owner death during
handover; retention cleanup. Outcomes must be authoritative or explicitly unresolved.
Cancellation requires observed cleanup, not just acceptance of a stop request.

## Phase 3: full memory checkpoint and restore

Qualify a specific Kata/hypervisor/runtime combination first. Selecting a Kata
RuntimeClass does not give the Kubernetes adapter a generic VM snapshot API.
Kata's limitations document lists missing generic checkpoint/restore commands.
Substrate documents a dedicated microVM helper using Kata and Cloud Hypervisor.

Use an optional runtime helper/backend where necessary. Establish one owner of
the VM lifecycle; do not manipulate VMs behind containerd/kubelet's back. Pin and
validate runtime, guest kernel, image, CPU compatibility and snapshot format.
Keep any node privileges explicit in this deployment profile, without imposing
them on users of the ordinary Kubernetes adapter.

Coordinate memory with writable filesystem and volume state. Protect snapshots
as tenant data, validate integrity before restore and bound size and retention.
The sandbox must not select arbitrary storage paths. Template snapshots precede
tenant data and credential injection.

Restoring memory does not restore authority. Revalidate host attempt ownership,
keep superseded tokens invalid and define how current credentials reach the
restored process before it can issue requests. Apply policy before unfreezing.

Do not promise transparent survival of sockets, streaming responses, wall-clock
deadlines or external effects. Qualify reconnect behavior. A restored process
does not establish whether an external publication already happened; Loom/host
reconciliation retains that responsibility.

Acceptance: memory/filesystem preservation; demonstrated compute release; supported
cross-worker restoration; rejection of incompatible snapshots; revoked credentials
after restore; helper/node failure recovery. Compare with workspace-only restore
before enabling this mode in production.

## Phase 4: wake on request and idle policy

Route by stable session ID through the lifecycle service. Authorize before waking,
coalesce simultaneous wakeups, bound queued bytes/count/time and revalidate the
assignment before forwarding. Never automatically replay a request whose delivery
may already have caused an effect. Recheck authority after waiting for restoration.

Integrate with the host's preview/proxy boundary and Runner.expose/2; public
authentication remains host-owned. Dormant sessions remain cancellable and expire
under retention policy.

Start with explicit suspension requests. Automatic idle detection later considers
commands, streams, browser sessions, network activity and host intent. Low CPU use
does not prove safe suspension. Waiting for a model response is not automatically
a safe checkpoint boundary.

## API and delivery

Expose separate optional capabilities for warm provisioning, workspace suspension
and full memory hibernation. Suspend, resume and state-query operations must report
unsupported modes explicitly. Define final signatures alongside the first working
implementation rather than shipping placeholder APIs.

Deliver each phase with failure-path tests and a real Kata integration profile.
Measure startup/restore latency, active/dormant counts, retained bytes, idle memory,
failed transitions and cleanup lag. Substrate's scale targets are not Airlock
guarantees.

First implementation milestone: warm, single-assignment Kata pods with claim and
recovery tests. Durable workspace suspension follows. Full hibernation depends on
runtime qualification. Update the main architecture's thin-provider description
as these optional lifecycle responsibilities ship.

## References

Reviewed 2026-09-25; upstream main branches may change. Substrate labels parts of
its architecture aspirational. Pin revisions when evaluating or reusing code and
retain applicable license and attribution notices. This proposal copies no code.

- [Substrate architecture](https://github.com/agent-substrate/substrate/blob/main/docs/architecture.md)
- [Substrate microVM helper](https://github.com/agent-substrate/substrate/tree/main/cmd/ateom-microvm)
- [Substrate threat model](https://github.com/agent-substrate/substrate/blob/main/docs/threat-model.md)
- [Kata limitations](https://github.com/kata-containers/kata-containers/blob/main/docs/Limitations.md#checkpoint-and-restore)
- [Airlock architecture](ARCHITECTURE.md)
- [Kubernetes provider](kubernetes.md)
