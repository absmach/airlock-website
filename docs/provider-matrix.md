# Provider security matrix

Use this matrix to choose what to test before admitting a workload.
`Runner.capabilities()` describes the configured provider. A session query
can give stronger evidence where the adapter checks the running instance.
A successful start alone cannot establish that a deployment is safe for
untrusted code.

## Isolation and resources

| Provider | Execution boundary | Network enforcement | Meaning of `enforces_budgets` |
| --- | --- | --- | --- |
| [Firecracker](firecracker.md) | KVM guest with its own kernel. The monitor has a private root and PID namespace and shares the worker's network namespace. | An offline guest has no interface. A networked guest relies on worker TAPs, host firewall rules and the proxy. The capability query does not inspect the firewall. | General query checks scope availability. A session query checks live monitor identity, scope membership and the original CPU, memory, swap and task limits. |
| [Kubernetes](kubernetes.md) | Session checks compare the runtime class with configuration. Verify its implementation on each node pool. | Generated NetworkPolicy requires an enforcing CNI. Test denied traffic on the target cluster. | General query checks defaults. A session query compares the original CPU and memory limits with both the admitted Pod and kubelet status. Verify kernel enforcement separately. |
| [Fly Machines](fly-machines.md) | The adapter requests a Machine per session and declares isolation. | `restricts_egress: false`. Port filtering permits destinations outside a host allowlist. Configured preview ports can be public. | Checks the [recorded size](fly-machines.md#verifying-machine-size) against the started Machine’s CPU kind, CPU count and memory, including on handoff. |
| [Northflank](northflank.md) | The adapter uses a service per session and reads the isolation flag from configuration. Confirm the selected infrastructure. | `restricts_egress: false`. Proxy variables are voluntary. Configured preview ports can be public. | Checks the [recorded plan](northflank.md#verifying-the-deployment-plan) against a completed single-instance deployment, including on attachment. |
| Host, RemoteStub and Agent.Local | Commands run as the worker user. Trusted development and test input only. | Shared host network. No egress enforcement. | Always false. |

Custom agent platforms supply their own declarations. Review their
[provider callbacks](providers.md) and qualify each implementation separately.
An application requiring destination restrictions should require
`:restricts_egress` and test the network controls outside the workload.

## Recovery and termination

| Provider | Recovery after worker loss | Evidence to keep |
| --- | --- | --- |
| Firecracker | Sweep the original run directory on the same host. Recovered handles support cleanup and budget inspection, without command reattachment. | Retain the monitor record and [stop receipt](firecracker.md#stop-receipts-and-delivery). The worker observes exit before retiring the workspace. |
| Kubernetes | Transfer the Lease on attachment. Sweeps reclaim expired leases and resume recorded stop intent. | Preserve Pod UID and Lease identity. An accepted DELETE is pending. Use the [retained evidence profile](kubernetes.md) if terminal proof is required. |
| Fly Machines | Attachment changes the holder under a Machine lease. Sweeps reconcile expired holds. | Save the [cloud stop reference](../README.md#recovering-a-cloud-stop) before deletion. Check the original app and Machine identities and confirm app absence. |
| Northflank | Attachment shares an instance. Serialize writers externally. There is no abandoned-service sweep. Configure expiry. | Save the [cloud stop reference](../README.md#recovering-a-cloud-stop) and reconcile the original project and service instance until absence is confirmed. |
| Development adapters | Host and RemoteStub have no attachment. Agent.Local looks up a local session directory. | Local teardown has no durable termination proof. Do not use it to settle usage for untrusted workloads. |

Treat missing evidence, pending requests and ambiguous responses as unresolved.
Keep stop intent outside the worker and make lifecycle delivery idempotent.

## Verification coverage

The local checks used Elixir 1.20.4 and Erlang/OTP 29. The locked optional
clients were `k8s` 2.8.0 and `mint_web_socket` 1.0.6. Client versions identify
the tested build. Record the server runtime, image digests, network policy
and host configuration for each deployment.

| Target | Evidence in this checkout | Remaining deployment checks |
| --- | --- | --- |
| Firecracker 1.16.1, guest Linux 6.1.102, host Linux 7.3.4, relay launch version 3 | Real KVM boots, systemd user scopes, worker loss, quota changes, private TAPs and nftables. [Pressure tests](firecracker.md#resource-pressure-tests) use a bounded tmpfs. | Production storage, external routing, host reboot, sustained contention and launcher review. |
| Kubernetes 1.34.0 | [Disposable kind cluster](kubernetes.md#disposable-local-cluster) with containerd 2.1.3, kindnetd v20250512-df8de77b and BusyBox. Real Pods, workspace transfers, CPU and memory limits across handoff, egress filtering and retained stop receipts. | Verify the isolating runtime, [live budget check](kubernetes.md#live-budget-qualification), network controls and node failures on the intended cluster. |
| Kubernetes with Kata 4.4.0, QEMU 11.1.3 and guest Linux 6.18.62 | [Local KVM check](kubernetes.md#local-kata-check) with the same kind node image. Concurrent sessions had distinct boot IDs and workspaces. Non-root commands ran with guest seccomp enabled and no effective capabilities. | Verify the runtime handler and guest restrictions on each worker pool, including the actual seccomp profile. Test cross-node networking and recovery under load. |
| Fly Machines and Northflank | Local API fixtures cover size and plan changes, recovery, cleanup and transport. No hosted runtime version qualified here. | Use disposable, explicitly authorized accounts to verify isolation, quotas, ownership transfer, expiry and recovery after lost replies. Live tests can incur charges. |
| Development adapters | Local processes and real WebSocket guest agent using protocol 1. Tests cover refusal after permission is revoked. | Keep these adapters out of production. Revocation does not terminate commands already running. |

Run `make check` for the local library and package checks. On a prepared KVM
worker, follow the [qualification instructions](firecracker.md#local-qualification).
The [test targets](../README.md#development-and-tests) describe additional prerequisites.
