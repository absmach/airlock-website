# Recovering usage and lifecycle events

Airlock calls the host to reserve and record model usage and to report
session events. The host owns the durable state. The ledger in `examples/ledger.exs`
uses a single Erlang node with a private Mnesia directory. It models one
fixed local request, a limit of ten demo units and a single deployment.
Use the host's own authorization, provider limits and accounting rules in
production.

## Run the example

From a trusted checkout, run the gateway example with Elixir, OTP including
Mnesia and the example project's dependencies.

```sh
cd examples
mix deps.get --check-locked
mix run gateway.exs
```

The example sends one request to a loopback provider, verifies the balance
after capture and rejects a second request after the attempt finishes.
It removes the temporary database on normal exit. The Airlock library starts
no database. Run this example in its own VM.

## Model calls

Configure `Airlock.ModelGateway` with a `:durable_host` implementing
`Airlock.ModelGateway.DurableHost`. Keep that module and its store available
until outstanding calls drain. The gateway uses the same module for
reservation and capture even if configuration changes while streaming.

1. In `prepare_call/1`, validate spending authority and request bounds. Lock
   the account and reserve the maximum allowed usage under the gateway's
   `call_id` before returning success. Bind the account and attempt to the
   reservation. Refuse duplicate admission. Never persist the request body,
   credentials or raw response.
2. In `capture_call/1`, look up the reservation by call ID and check the
   recorded attribution. Use the original account even if the application
   or attempt is gone. Commit the report and balance change in one transaction.
   Return `:ok` for an identical committed report. Quarantine conflicting
   reports for investigation without changing the prior settlement.
3. Reconcile unresolved reservations against independent provider evidence.
   Retry delivery of the original report only. Replaying a model request
   can incur another charge. A new gateway request receives a new call ID.

| Observation | Example ledger action |
|---|---|
| Reservation without a report | Keep the entire hold, including after a worker crash. |
| Partial or unknown usage | Persist the report and keep the hold. A successful capture confirms storage only. |
| Complete response with both expected counts within the demo limit | Apply the counts once and release the unused amount. |
| Incomplete counts or unexpected totals | Keep the hold for investigation. |
| Different attribution or conflicting report | Reject delivery and preserve the original state. |

The example uses a disk-backed table, write locks and
[Mnesia transactions and log synchronization](https://www.erlang.org/doc/apps/mnesia/mnesia.html#sync_log/0).
It retains the original report during redelivery. A real host also needs a
reconciliation worker for held calls, a retention policy and a durable
record of conflicts. A gateway worker that dies before committing capture
may leave only the reservation. Monitor unresolved usage separately from
request success.

## Session events

Configure explicit acknowledgement for hosts that persist stop events.

```elixir
config :airlock, Airlock.Runner, lifecycle: {:durable, MyHost.Lifecycle}
```

With this setting, only `:ok` acknowledges a callback. Return it after the
event commits or an identical prior commit has been verified. A timeout,
exception or unexpected return leaves retained stop evidence available to
retry. The original `lifecycle: MyHost.Lifecycle` form keeps its existing
return conventions. During migration, update every worker that can
acknowledge stops for a deployment.

Persist stop intent before deletion. Key the lifecycle record by deployment,
provider and session, and verify the immutable provider instance. The example
adapter supplies `metadata.instance_id` in one deployment. Real adapters
have different evidence, such as a Kubernetes Pod UID or a Fly app and
Machine ID. See the [provider matrix](provider-matrix.md).

Keep the first observed stop time. A repeated stop may have a later
observation time, and a delayed start must never reopen the record.
Only confirmed termination can release capacity. Commit any associated
release or durable outbox entry in the same transaction. The example
records timestamps and leaves capacity management to the host.

`Runner.request_stop/1` reports the provider outcome even when the hook
fails. Explicit acknowledgement adds no queue. Firecracker and Kubernetes
can retry with retained evidence. For Fly Machines and Northflank, retain
the [cloud stop reference](../README.md#recovering-a-cloud-stop) until the
terminal record commits. Start and unconfirmed notifications remain best
effort.

## Crash and concurrency check

Run `mix test test/airlock/host_ledger_test.exs` from the repository root.
A child VM halts after the lifecycle hook commits and before it acknowledges
the provider. A fresh VM reopens the ledger. Sixteen workers redeliver the
stop, a previously committed capture and a capture for an outstanding
reservation. They also compete for the last available reservation.
The test checks account reassignment, removal, duplicate admission, late
starts, conflicting reports and replacement instances.

This exercises local process loss and concurrent transactions. It does
not qualify power failure, storage loss, a multi-node database, real
provider receipts or a deployment's financial settlement.
