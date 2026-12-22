# Loom integration contract

The Loom adapter uses Airlock as a worker library. Airlock continues
to own provider/session mechanics; Loom owns workflow identity, admission, usage
reservations, recovery decisions and capacity. Products own entitlements, receipt
verification, pricing and business effects.

Configure `Airlock.ModelGateway` with a `durable_host` implementing
`Airlock.ModelGateway.DurableHost`. The gateway creates a stable call ID before
forwarding and supplies the transient request body for reservation policy. A
successful `prepare_call/1` must mean a durable, currently authorized worst-case
reservation exists. Credential resolution and reservation precede forwarding.
`capture_call/1` must save the report or enqueue it durably before acknowledging it.
Missing usage is explicitly `:unknown`, not zero. Capture failures are logged;
streamed bytes cannot be recalled, so the pre-call liability remains for recovery.
The legacy `Host.record_model_call/1` behavior is unchanged.
See the [host ledger example](host-ledger.md) for reservation and replay tests
and the optional explicit acknowledgement mode for lifecycle hooks.

Loom's `Loom.Airlock.GatewayHost` supplies the common host and fenced attempt
callbacks. Configure both `host` and `durable_host` to that module, and enable
`require_fence` on gateway tokens. The bridge journals reports before acknowledgement
and retries only capture, never provider requests. Host policy still validates
request/output bounds and authenticates provider usage.

`Runner.start_session/1` accepts an optional canonical lowercase UUID `session_id`.
Host, Kubernetes and Firecracker preserve it. Loom commits that identity before
provisioning. It is immutable, and callers must not retry ambiguous creation as a
fresh effect. Firecracker creates its session directory exclusively. Kubernetes
never purges a session after a failed/conflicting create whose ownership is unknown;
retained resources require reconciliation. Other runner adapters must honor this
identity contract to work with Loom's execution adapter.

A stop request alone is not proof of termination. `Runner.stop_session/1`
retains the legacy acknowledgement. `Runner.request_stop/1` distinguishes
pending or unknown outcomes. Neither replaces a receipt for the original
workload. Host execution supplies no isolation. The Loom integration requires a deployment's
provider-specific observed-stop evidence before capacity is released. An ambiguous
create followed by an absent session also needs evidence that a delayed create
cannot still arrive. No production Kubernetes/Firecracker qualification is implied
by the deterministic local fixtures.

The companion `loom_airlock` package is a separate client. Airlock builds
and runs without Loom engine modules or a sibling checkout.
