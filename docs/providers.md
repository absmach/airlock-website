# Writing an execution provider

A provider controls the environment that runs the workload. It can see host
paths, credentials and session metadata, so install only trusted provider
code. Keep deployment settings under host control. Never let a tenant
select an Elixir module, account, privileged mount or network policy.

## Choose an interface

- Implement the `Airlock.Runner` behaviour when the runtime already supplies
  command execution, cancellation and workspace transfer. The required
  callbacks and result types are defined in that module.
- For a platform that can run the Airlock guest agent, use
  `use Airlock.Runner.Agent` and implement `Airlock.Runner.Agent.Platform`.
  Add `{:mint_web_socket, "~> 1.0"}` to the host. The platform provisions,
  finds and destroys instances, publishes ports and declares capabilities.
  The shared adapter handles the agent protocol. Configure a random
  `:secret` of at least 32 bytes and protect the agent connection. If you
  override `validate_runtime!/0`, call `super()` to retain the transport
  and secret checks.

Select the implementation in the consuming application's configuration.
Set only requirements that the deployment has verified.

```elixir
config :airlock, :env, config_env()
config :airlock, Airlock.Runner,
  adapter: MyApp.Runner,
  required_capabilities: [:isolated, :restricts_egress, :enforces_budgets]
```

Call `Airlock.Runner.validate_configuration!/0` before accepting work and
supervise `Airlock.Supervisor`. Implement `validate_runtime!/0` to check
required clients and settings at boot. Refuse missing prerequisites before
allocating any resources, including when a caller skips boot validation.

## Follow one session

1. **Admission.** Answer `capabilities(nil)` without creating a workload.
   Airlock checks deployment and per-request requirements against this
   declaration. Reject provisioning if a requested guarantee cannot be
   applied. Report the actual instance's features in `capabilities(session)`.
2. **Creation.** Use `Airlock.Runner.session_id(spec)` to preserve a supplied
   ID. Return an `Airlock.Runner.Session` with its adapter, purpose, workspace,
   app ID and enough metadata to identify the provider instance. Keep
   credentials out of visible labels, errors and logs. A create timeout
   needs reconciliation. Never delete an instance merely because its name
   matches a failed create.
3. **Commands.** Preserve argument boundaries and validate working directories.
   Return nonzero exits as `{:ok, %{status: code, output: output}}`. Reserve
   errors for failures to run the command. Bound captured output and time.
   For streams, tag messages with the handle token, send one terminal result
   and support `close/1` even when signals are unavailable.
4. **Transfer.** Keep host staging directories separate from guest paths.
   Apply workspace exclusions in both directions. Check archive paths,
   links and size limits before writing. Advertise replacement imports
   only if stale files really disappear.
5. **Recovery.** For reattachment, verify immutable instance identity and
   ownership, then restore the session's labels. Reject a stale owner before
   it can issue commands or delete the replacement. Scope sweeps to the
   deployment and recheck ownership immediately before deletion.
6. **Termination.** Make repeated stops safe. Return `:ok` only for an
   observed stop, `:pending` for accepted asynchronous deletion, `:unknown`
   for uncertain outcomes and `{:error, reason}` for known failures. Keep
   recovery evidence until outstanding work is reconciled. If the provider
   needs exclusive access across the stop, hook and acknowledgement,
   implement `with_stop_lock/2`. Run the supplied function synchronously
   under the lock and return its result unchanged. Release the lock on
   worker failure. See the [stop contract](../README.md#stopping-sessions).

## Test from a consumer

The script `examples/contract.exs` runs fixed, trusted shell
commands as your local user, creates scratch directories and removes them
afterward. Review it before running. It needs Linux and standard command-line
tools. From a checkout with the toolchain described in the README, run

```sh
cd examples
mix deps.get --check-locked
mix run contract.exs
```

To adapt it, copy the test module into your ExUnit suite and remove the
script's `ExUnit.start()` when your test helper already starts ExUnit.
Use a disposable target. The tests open multiple sessions, so a paid provider
can incur charges.

- Configure your adapter and remove `:allow_host_execution`. Reuse your
  application's supervisor if it is already started.
- Implement `provider_session/0` to open a fresh session and arrange cleanup.
  Its owner must live through the test. The example uses a supervised process
  because ExUnit runs exit callbacks after the test process exits.
- Implement `provider_host_dir/1` with a fresh local staging directory
  for an isolated provider. The example returns the session workspace
  because Host shares the caller's filesystem.

The contract tests common execution semantics. Add provider-specific tests
for limits, network enforcement, lost replies, duplicate creates, owner
loss and interrupted cleanup. Verify those properties on the actual runtime
before accepting untrusted work.
