# Running Airlock on Kubernetes

`Airlock.Runner.Kubernetes` starts one Pod per session. A cluster operator
supplies the runtime, image, resource controls and policy enforcement.
Airlock can also host the model gateway and outbound proxy. The sandbox
needs a restricted route back to each enabled listener.

## Deployment checklist

Use a disposable cluster and trusted test inputs until you have verified
the deployment. A runtime class name or an accepted policy object alone
cannot demonstrate isolation.

1. Add `{:k8s, "~> 2.8"}` to the host alongside Airlock. Provision a
   dedicated namespace, a [scoped service account](#rbac) for the worker,
   a tested isolating runtime class and a reviewed, digest-pinned workspace
   image. Keep worker credentials out of the sandbox.
2. Configure [Pod security and resources](#hardening-the-pod). Verify
   the runtime that actually launched the Pod, the guest user and the
   effective CPU and memory limits. Restrict placement and enforce
   deployment limits through cluster admission policy.
3. Configure the [private host address](#host_service_address) and
   [outbound policy](#egress_policy). Use a dedicated private address
   without guest DNS where possible. Restrict ingress separately. If
   enabling the gateway, configure the [attempt authorizer and signing
   key](../README.md#what-the-host-supplies).
4. Set `config :airlock, :env, config_env()` and require the capabilities
   below when isolation, outbound filtering and budgets are mandatory.
   Call `Airlock.Runner.validate_configuration!/0` before starting workers
   and include `Airlock.Supervisor` in the host's supervision tree.
5. Run the [provider and network tests](#your-cni-has-to-implement-networkpolicy)
   with an explicit test kubeconfig. They create cluster resources. Verify
   that an allowed destination works through the proxy and a direct
   connection to a controlled, otherwise reachable destination fails.
   Check the effective policy in the presence of other namespace rules.
6. Stop a test session, confirm the original Pod has terminated and inspect
   [retained cleanup evidence](#retained-cleanup-evidence). Exercise worker
   restart and reconciliation before admitting real workloads.

```elixir
config :airlock, Airlock.Runner,
  required_capabilities: [:isolated, :restricts_egress, :enforces_budgets]
```

## Disposable local cluster

Run `make test-kubernetes-local` after `make deps` on a Linux Docker host
with cgroup v2, Bash, kind and kubectl. The local run used kind 0.30.0 and
kubectl 1.34.0. The [script](../scripts/test-kubernetes-local.sh) pins
the Kubernetes 1.34.0 node and BusyBox images by digest. It creates a
single-node cluster with a temporary kubeconfig and a dedicated Docker
network. It removes the cluster and network on exit. Docker may cache the
images. If the script is killed before cleanup, use the cluster name from
the log to identify and remove only those test resources.

The tests cover the provider contract, a 40 MiB workspace import, a long
stream under concurrent API traffic, Lease handoff, cgroup limits and
NetworkPolicy enforcement. They check that ordinary Pods, Leases and
NetworkPolicies disappear. In a separate namespace, one worker requests
deletion and exits. A fresh worker verifies the retained receipt, retries
a failed callback and checks that acknowledgement prevents redelivery.
The evidence Pod and Lease stay in that namespace until cluster removal.

Use only trusted fixtures. These Pods share the node kernel. Verify the
isolating runtime and the actual policies on the intended deployment
separately before admitting untrusted work.

### Local Kata check

Run `make test-kubernetes-kata` to repeat the checks above with the
`kata-qemu` runtime. Use a Linux x86_64 Docker host with KVM,
`/dev/vhost-vsock` and the tools listed above, plus curl, sha256sum and
zstd. The host needs enough memory for concurrent guests. The script sets
the default guest memory to 512 MiB and the disposable node's private
`/dev/shm` limit to 4 GiB for QEMU.

The script downloads the 1.35 GB Go runtime archive from the
[Kata 4.4.0 release](https://github.com/kata-containers/kata-containers/releases/tag/4.4.0)
and checks its SHA-256 before extraction. To reuse a local copy, set
`AIRLOCK_KATA_ARCHIVE` to the path of `kata-go-static-4.4.0-amd64.tar.zst`.
The same checksum applies. The script installs Kata and restarts containerd
inside the disposable node only.

One test opens two sessions concurrently. It checks that both Linux boot
IDs differ from each other and from the node, then writes a different
marker at the same workspace path in each session. It runs commands as UID
and GID 1000, checks for zero effective capabilities and verifies
`NoNewPrivs` and seccomp filter mode in the guest. The non-root settings
apply specifically to this test. The separate budget test checks actual
CPU and memory limits before and after ownership changes.

**Check seccomp inside the guest.** With the pinned archive's default
`disable_guest_seccomp = true`, a test command reported `Seccomp: 0`
despite the Pod requesting `RuntimeDefault`. The local Kata setup sets
`disable_guest_seccomp = false` and requires `Seccomp: 2`. This checks
that a filter runs. Review its rules and verify the runtime, guest image
and network configuration on each deployment.

## The short version

```elixir
config :airlock, Airlock.Runner.Kubernetes,
  namespace: "airlock",
  image: "ghcr.io/absmach/airlock-workspace:1",
  # Only when the cluster's name differs from the default, `kata-qemu`.
  runtime_class: "kata-vm-isolation",

  resources: %{"limits" => %{"cpu" => "2", "memory" => "4Gi"}},

  # What a pod calls this machine. Without it the gateway is unreachable from
  # a pod and a production boot is refused.
  host_service_address: "airlock.airlock.svc.cluster.local",

  # What makes the proxy a boundary rather than a convention. Without it the
  # proxy variables are still set, and `restricts_egress` reports false.
  egress_policy: %{
    proxy_cidr: "10.43.0.7/32",
    dns: %{namespace: "kube-system", selector: %{"k8s-app" => "kube-dns"}}
  }
```

## Where the gateway and the proxy bind

Both default to `172.31.0.1`, which is the dummy device the microVM provider's
setup script creates. Nothing in a cluster can reach it. Bind them somewhere a
pod can:

```elixir
config :airlock, Airlock.ModelGateway, enabled: true, address: "0.0.0.0", port: 4300
config :airlock, Airlock.Egress, enabled: true, address: "0.0.0.0", port: 4301
```

`0.0.0.0` listens on every IPv4 interface. Restrict ingress to intended
clients before enabling these listeners. A Service alone does not restrict
access to the backing Pod. Outside the cluster, bind the private interface
that sandbox traffic arrives on. Keep both ports off the public internet.

Neither is part of the host's public endpoint. That endpoint answers the
internet; these answer sandboxes.

## `host_service_address`

The address a pod uses, which is not the address either service binds. It is
what `host_url/2` rewrites into, and what the proxy variables every command
carries are pointed at.

- **Airlock in the cluster**: the DNS name of a Service in front of its pod —
  `airlock.airlock.svc.cluster.local`.
- **Airlock outside the cluster**: an address the pod network routes to. On a
  managed cluster that usually means a private load balancer or a VPC address,
  not a public one.

```yaml
apiVersion: v1
kind: Service
metadata:
  name: airlock
  namespace: airlock
spec:
  selector:
    app: airlock          # your own deployment's pods, not the sandboxes
  ports:
    - name: gateway
      port: 4300
      targetPort: 4300
    - name: egress
      port: 4301
      targetPort: 4301
```

Unset, `capabilities/1` reports `reaches_host_services: false`, no proxy
variables are set, and `Airlock.Runner.validate_configuration!/0` refuses a
production boot while the gateway is enabled. That refusal is deliberate: a
pod with no route to the gateway fails every turn one command at a time, with
nothing saying why.

## `egress_policy`

Every command a pod runs carries `HTTP_PROXY`, `HTTPS_PROXY`,
`npm_config_proxy` and their lowercase spellings, plus a `NO_PROXY` exempting
this machine's services and the pod's own address. Every tool that reads those
variables goes through `Airlock.Egress`, which tunnels `CONNECT` only to
allowlisted names and checks the address behind each one.

**A tool that does not read them goes straight out.** A statically linked Go
binary, a curl built without proxy support, anything a model decided to
`npm install` and run. That is why the variables alone leave
`restricts_egress: false`: what a workload chose to honour is not a boundary.

Given `egress_policy`, the adapter creates one NetworkPolicy per session,
selected by that session's own label and deleted with its pod. It is
default-deny egress with two holes: the host services, and the resolver.

```
egress:
  - to:    [ipBlock: <proxy_cidr>]
    ports: [4301/TCP, 4300/TCP]     # only those actually enabled
  - to:    [<dns namespace + selector>]
    ports: [53/UDP, 53/TCP]
```

### Finding `proxy_cidr`

A NetworkPolicy cannot name a DNS name, so this is the address behind
`host_service_address` as a CIDR:

```sh
kubectl get svc airlock -n airlock -o jsonpath='{.spec.clusterIP}'
```

A ClusterIP is stable for the life of the Service, so `10.43.0.7/32` is a
durable setting rather than something to chase. Outside the cluster, it is the
address or range Airlock answers on.

The ports are narrowed to the two services that are actually enabled. A CIDR
alone would also permit whatever else the machine running Airlock happens to
serve — its database, its internal endpoints.

### DNS

Omit `dns` when `host_service_address` is an IP. A pod that never resolves
anything needs no resolver, and permitting one reopens the channel the proxy
closes: the proxy resolves every destination itself, so a pod with no DNS has
nowhere to smuggle data out in a query name.

### Your CNI has to implement NetworkPolicy

An API server can accept a NetworkPolicy even when the cluster has no
controller enforcing it. Check enforcement on the intended cluster.
The provider's `restricts_egress` flag describes its configuration.
It cannot establish that traffic was filtered.

On a dedicated IPv4 test cluster, select a BusyBox image with `httpd`
and `wget` and the runtime you want to test. Run the network check with
an explicit test kubeconfig.

```sh
KUBECONFIG=/path/to/test-config AIRLOCK_TEST_IMAGE=busybox:1.36 \
  mix test --only network_policy test/airlock/runner/kubernetes_test.exs
```

The test starts a peer serving two ports in `airlock-test`. An unrestricted
Pod must reach port 4302 before and after the probe. A Pod selected by
the policy must reach port 4301 and fail to reach 4302 with proxies
disabled. The requests stay inside the cluster. Test actual proxy access,
DNS and external routes separately.

## Hardening the pod

Airlock requests the following security settings by default. Check their
effect inside the workload, including when a runtime class is selected.

```yaml
securityContext:                     # container
  allowPrivilegeEscalation: false
  capabilities: { drop: ["ALL"] }
securityContext:                     # pod
  seccompProfile: { type: RuntimeDefault }
```

`sh`, `tar` and a package manager want no capabilities, and dropping them is
the difference between an escape needing a kernel bug and one needing a setuid
binary. Sandbox pods also set `automountServiceAccountToken: false`, so the
workload holds no token for the API server running it.

**`runAsNonRoot` is deliberately not a default.** It is the one setting the
image has to cooperate with, and a pod whose image has no `USER` simply fails
to start — which would make this adapter unusable with most images rather than
safer. The reference image runs as a non-root user, so with it, say so:

```elixir
config :airlock, Airlock.Runner.Kubernetes,
  security_context: %{"runAsNonRoot" => true, "runAsUser" => 1000},
  pod_security_context: %{"fsGroup" => 1000}
```

Both are merged over the defaults rather than replacing them.

**Two ceilings have no default, because only the deployment knows the number:**

```elixir
config :airlock, Airlock.Runner.Kubernetes,
  # An emptyDir with no bound is the workload's share of the node's whole disk,
  # and filling it evicts whatever else the node runs -- so the blast radius is
  # other tenants rather than this one.
  workspace_size_limit: "8Gi",

  # A ceiling on a session's whole life, applied by the cluster. The reaper
  # ends a session with its owner and the boot sweep reclaims what no live node
  # holds; both need something of Airlock's to still be running. This does not.
  max_session_seconds: 3_600
```

Set `max_session_seconds` only if every session is bounded. A `:preview`
session lives as long as somebody keeps the preview open, so a deployment
serving previews wants this high or unset.

`ephemeral-storage` in `resources` is the other half of the disk question:

```elixir
resources: %{
  "limits" => %{"cpu" => "2", "memory" => "4Gi", "ephemeral-storage" => "8Gi"}
}
```

## Session settings

The host controls scheduling. In a session spec, `:placement` accepts
`nodeSelector`, `tolerations`, `affinity` and `topologySpreadConstraints`.
Use a map with atom or string keys. Unknown fields, duplicate spellings
of the same key and non-map values other than `nil` return
`{:error, :invalid_placement}` before the adapter creates any objects.
Move any other Pod settings previously sent through placement to deployment
configuration where supported. Review affected callers before upgrading.

A session's `:resources` map overrides individual limits. For example,
`%{cpu: "500m"}` preserves deployment memory and storage limits and all
requests. Only a trusted host should choose overrides. Use cluster admission
policy to enforce absolute ceilings.

### Verifying a session budget

`Runner.capabilities()` checks the deployment defaults without contacting
the API. A required budget needs both CPU and memory limits. Airlock compares
[Kubernetes resource quantities](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
as positive whole millicores and bytes. For example, `0.5` CPU matches
`500m`, and `1Gi` matches `1024Mi`. A malformed override, a fractional
base unit or conflicting atom and string keys returns
`{:error, :invalid_resource_limits}` before provisioning.

Airlock records the original effective limits, runtime class and mandatory
checks in the `airlock.absmach.io/admission` annotation on the Pod and its
Lease. Keep these annotations intact. Restrict permission to modify either
object or write Pod status. These records assume a trusted API and kubelet.

`Runner.capabilities(session)` reads the current Pod and Lease. It checks the
Pod UID, Lease binding and holder. The isolation flag requires a matching
runtime class. Test the actual isolation that class provides on each node
pool. The budget flag requires a single running `workload` container with
matching CPU and memory limits in three places.

- The original record held by the session, Pod and Lease
- The admitted container's `spec.containers[].resources.limits`
- The kubelet's [applied resources](https://kubernetes.io/docs/tasks/configure-pod-container/resize-container-resources/)
  in `status.containerStatuses[].resources.limits`

An API outage, stale handle or missing evidence cannot establish a budget.
Clusters that omit applied limits and Pods with injected containers cannot
pass the strict check. A legacy Pod with no admission record can still be
cleaned up. It cannot satisfy a required budget. Drain workers using the
previous implementation before relying on these checks.

When required, Airlock verifies the budget at startup, before transferring
the Lease and before new work. A mismatch returns `{:error, :budget_unverified}`.
Runtime class mismatches return `{:error, :isolation_unverified}` when isolation
is mandatory. Inconsistent admission records return
`{:error, :admission_unverified}`. A failed startup requests cleanup of the
original Pod. A refused attachment leaves the holder unchanged. Stop and
reconcile the original session even if a check fails. Checks do not interrupt
an existing stream or prove enforcement by the node kernel.

### Live budget qualification

Use an existing disposable `airlock-test` namespace, a single test kubeconfig
and an image with `sh`, `sleep` and `cat`. The chosen runtime must
expose the workload's cgroup v2 files at `/sys/fs/cgroup`. The target creates
a Pod and Lease and can incur infrastructure charges.

```sh
KUBECONFIG=/path/to/test-config AIRLOCK_TEST_RUNTIME_CLASS=kata-qemu \
  AIRLOCK_TEST_IMAGE=airlock-workspace:dev make qualify-kubernetes-budgets
```

The test checks a 250m CPU quota and 256 MiB memory limit inside the workload,
changes the worker defaults and attaches again. It checks that the original
UID and limits survive, the old handle loses access and both resources
disappear after stop. This cleanup check does not provide a retained
termination receipt. Inspect the namespace after any interrupted run.

## RBAC

Airlock needs to manage pods in its namespace, exec into them, and — only with
`egress_policy` set — manage NetworkPolicies.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: airlock
  namespace: airlock
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: airlock
  namespace: airlock
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["create", "get", "list", "delete"]
  # exec/3 and stream/3, and both directions of a workspace transfer.
  - apiGroups: [""]
    resources: ["pods/exec"]
    verbs: ["create", "get"]
  # One Lease per session, renewed while this node holds it. Without these,
  # start_session fails and list_abandoned/0 can prove nothing.
  - apiGroups: ["coordination.k8s.io"]
    resources: ["leases"]
    verbs: ["create", "get", "list", "patch", "delete"]
  # Only with egress_policy set. Patched once, to make the session's pod its
  # owner, so it is removed only once the pod is.
  - apiGroups: ["networking.k8s.io"]
    resources: ["networkpolicies"]
    verbs: ["create", "patch", "delete"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: airlock
  namespace: airlock
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: airlock
subjects:
  - kind: ServiceAccount
    name: airlock
    namespace: airlock
```

A Role rather than a ClusterRole, and `list` scoped to one namespace, because
`list_abandoned/0` sweeps what it finds. Pointing Airlock at a namespace
holding anything else is how a boot ends someone else's work.

## Ownership, and what a sweep may end

Airlock creates a Lease before each Pod and records the Lease UID on the
Pod. The Lease and NetworkPolicy also receive Pod owner references. Keep the
namespace exclusive to trusted Airlock workers and keep their clocks in sync.

```elixir
config :airlock, Airlock.Runner, sweep_interval_ms: 60_000
config :airlock, Airlock.Runner.Kubernetes, lease_duration_seconds: 60
config :airlock, Airlock.Runner.Reaper, renewal_interval_ms: 20_000
```

The periodic sweeper is opt-in. The host can run
`Airlock.Runner.sweep_abandoned/0` on boot or on demand. A scan selects
expired Leases and interrupted stops. Before acting, the worker rereads the
Pod and Lease and checks the binding. A [conditional
patch](https://kubernetes.io/docs/reference/using-api/api-concepts/#updates-to-existing-resources)
uses the Lease UID and observed `resourceVersion`. If renewal wins the race,
the cleanup attempt cannot commit its decision against the old version.

**Handoff changes ownership.** Authorize `Runner.attach/1` in the host.
Each attachment writes a new holder identity. Retire the original handle
and use the returned one for all work and cleanup. An old holder cannot
renew or initiate a stop. New exec, stream and transfer requests check
ownership before opening their connection. The check and opening a Kubernetes
exec connection are separate calls. Quiesce in-flight commands and transfers
before handoff. Airlock cannot recall an already submitted operation.

**Upgrades** require draining older writers before enabling recovery. Older
handles without a holder identity must be replaced through an authorized
attachment after verifying the original Pod identity. For older Pods without
a Lease UID annotation, Airlock requires an owner reference matching the Pod
UID. A missing or mismatched Lease requires operator investigation.

Sandbox pods themselves get none of this: every manifest sets
`automountServiceAccountToken: false`, so the workload holds no token for the
API server that is running it.

Outside the cluster, `kubeconfig:` names a file instead and the same verbs
apply to whatever identity it carries.

## What this still does not do

- **The operator supplies isolation.** Airlock requests `kata-qemu` by
  default. With `runtime_class: nil`, Airlock reports `isolated: false`
  and refuses a production boot. A session check compares the admitted
  runtime class to the configured name. It cannot verify the handler
  behind that name or attest to a running guest kernel.
- **Ingress is not filtered.** The policy names `Egress` only. What may reach a
  sandbox pod is the deployment's own question, and a library that answered it
  here would silently cut off an ingress controller somebody meant to have.
- **`expose/2` returns the pod's address**, which routes from inside the
  cluster. Serving that to a browser is the host's own proxy's job.


## Retained cleanup evidence

Airlock records the Pod UID returned at creation or attachment and includes
it as a precondition on deletion. A mismatched UID, an unavailable API or
a legacy session handle without a UID returns `:unknown` from
`Airlock.Runner.request_stop/1`. Reconcile legacy sessions with the original
workload identity before reattaching. A name alone can refer to a replacement.

An accepted deletion returns `:pending`. Normal Pods can disappear before
their terminal status is observed. In this profile the lifecycle hook can
receive an unresolved stop with no subsequent confirmed event. Use retained
evidence if the host must prove termination.

Before issuing a UID-conditional DELETE, Airlock writes the Pod UID to
`airlock.absmach.io/stopping` on the Lease. A worker restart after this write
leaves cleanup discoverable even if the DELETE never reached the API. No
renewal or attachment can reopen that session. Sweeps resume deletion or
wait for a Pod already terminating. Failure before the write leaves the
Lease eligible for normal expiry. Keep host intent for ambiguous creation,
lost Leases and outages.

Use `Airlock.Runner.Kubernetes.cleanup_status(session)` for a read-only
check against the original UID. It returns `:active`, `:pending`,
`:unknown` or `{:ok, receipt}`. Active describes the Lease state and does
not attest to guest health. Never release capacity on a missing object.

After observing a retained receipt, the runner invokes the stopped hook.
On success it marks `airlock.absmach.io/stop-delivered` on the Lease to
suppress further delivery on sweeps and explicit retries. With no hook configured the runner
acknowledges immediately. A hook that raises or returns `:error` or
`{:error, reason}` leaves the event pending. A crash between host commit
and acknowledgement or concurrent workers can cause
redelivery. Deduplicate by cluster, namespace and Pod UID in the same
transaction as the host's accounting update. Use the same hook configuration
on all workers. The retained Pod, Lease and any NetworkPolicy share the
tombstone lifetime. Budget storage for all three.

For an independently scheduled session, pass `cleanup_evidence: true` to
`Runner.start_session/1`. The Pod then carries the
`airlock.absmach.io/cleanup-evidence` finalizer. `Kubernetes.stopped(session_id)`
returns `{:ok, receipt}` only after graceful deletion has a retained terminal
phase and termination observations for every declared regular, init and ephemeral
container. Deletion acceptance, a missing Pod, lost node, synthetic unknown
termination or incomplete status returns `:unknown`. Network policy remains while
an evidence Pod is still terminating.

The receipt binds the namespace and Pod UID. Airlock retains the finalizer and
Pod as an identity tombstone, so a delayed create cannot reuse that session name.
This profile requires Kubernetes 1.27+, trusted status writers and durable
namespace authority. Do not force-remove evidence finalizers or apply Pod GC to
them. Retire the namespace's creation authority before externally archiving or
removing tombstones; plan for their control-plane storage. An unstarted Pod with
no authoritative termination observation remains uncertain.

The [local cluster check](#disposable-local-cluster) exercises the receipt
across worker restart. Repeat the check on a dedicated deployment and test
paused writers and node partitions before relying on its cleanup evidence.
