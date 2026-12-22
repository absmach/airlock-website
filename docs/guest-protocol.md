# Guest protocol and upgrades

Firecracker and WebSocket agent platforms use the same Rust guest agent.
The guest image, host library and Firecracker relay can be built separately.
The current agent advertises **protocol 1**. The host accepts a legacy
empty greeting as **protocol 0**. Agent release numbers are diagnostic.
A host decides whether to request an extension from the feature list.

## Connection and framing

Firecracker uses a Unix socket on the host. The host sends
`CONNECT <port>\n` and waits for an `OK ` line before sending a frame.
The default guest port is 1024. The host and relay may retry an early
disconnect before sending a guest request. Once the request starts,
a connection failure can leave the outcome unknown. Reconcile any effects
before deciding whether to repeat a command.

WebSocket platforms authenticate during the HTTP upgrade using a
session-specific bearer token. Use a protected connection and keep the
token out of guest commands and logs. A binary WebSocket message contains
exactly one frame. WebSocket control pings are independent of protocol PING.

Each frame has a one-byte kind, a four-byte unsigned big-endian payload
length and that many bytes of payload. The payload limit is 16 MiB per
frame. The host rejects malformed WebSocket lengths and oversized guest
frames. Command output and archive data are binary. Structured control
payloads use JSON.

| Operation | Host sends | Guest replies |
| --- | --- | --- |
| Identify agent | PING (5) with no payload | PONG (22) |
| Run a command | EXEC (1) with argv and options | STARTED (16), OUT (17) chunks and EXIT (18) with status |
| Signal a command | SIGNAL (2) with PID and signal | OK (23) |
| Import workspace | IMPORT (3), DATA (8) chunks and END (9) | OK (23) |
| Export workspace | EXPORT (4) | DATA (8) chunks and END (9) |

ERROR (19) indicates an operation failure. A nonzero command exit remains
an EXIT status. A transport failure cannot establish that a command exited.
Treat guest diagnostics and archive bytes as untrusted.

## Negotiation

The host sends PING when opening a session. Firecracker uses the remaining
`boot_timeout_ms` budget for the greeting, including the PONG payload.
WebSocket platforms check the advertised features again when an attached
session needs an extension and has no cached feature list.

A current PONG has this shape.

```json
{
  "protocol": 1,
  "agent": "0.1.0",
  "features": ["exec", "signal", "import", "export", "import-gzip", "import-replace", "exec-user"]
}
```

| Guest response | Current host behavior |
| --- | --- |
| Empty PONG or protocol 0 | Baseline operations only. No extensions enabled. |
| Protocol 1 | Use supported extensions advertised by the guest. Missing features default to an empty list. |
| Higher protocol number | Accepted under the assumption that baseline operations remain compatible. Unknown features and extra fields have no effect. Test the actual image before rollout. |
| Negative protocol, invalid JSON, missing or noninteger protocol, malformed agent version or feature list | Refuse the greeting on session creation. |

A nonempty greeting must have an integer `protocol`. The optional `agent`
is a string or null. When present, `features` must be a list of strings.
An incompatible change to a baseline operation needs a coordinated host
and image upgrade. A higher number alone cannot negotiate such a change.

| Requested behavior | Firecracker | WebSocket agent |
| --- | --- | --- |
| Ordinary import | Plain tar, merged | Gzip when `import-gzip` is present, otherwise plain tar |
| Replace import | Returns `:replace_not_supported` | Requires `import-replace`, otherwise returns `:replace_not_supported` |
| Named user on `exec` | Requires `exec-user` | Requires `exec-user` |
| Named user on `stream` | Returns `:user_not_supported` | Requires `exec-user` |

A missing named-user feature returns `{:error, :user_not_supported}`
before execution. The guest still checks the requested name against its
configured users. A guest that advertises the feature may have no additional
users configured. The reference guest runs as a single user.

## Rollout and rollback

1. Record the host revision, relay build and image digest. Retain the previous
   combination. Check the [Firecracker relay requirements](firecracker.md#monitor-recovery-and-upgrades)
   before deploying. New microVM sessions require `exec-stdin`, monitor
   identity support and a relay reporting `3` for `--launch-version`.
2. Drain existing Firecracker guests. Upgrade the library and relay together.
   A legacy guest can remain in service for baseline operations. Workloads
   requiring an extension must wait for an image advertising it.
3. On a disposable target, check the guest's advertised features and the
   operations the deployment needs. Run the provider contract and verify
   stop and recovery. The [provider guide](providers.md) explains the
   contract and its limits.
4. To roll back, drain work and restore the previous tested combination.
   Retain unresolved session records and reserved resources for a worker
   capable of interpreting those records. Do not retry commands on the
   strength of a missing reply.

For local verification, `make check` exercises both transports with fixtures
and a real local WebSocket agent. On a prepared KVM worker, run
`make test-sandbox` with the reference guest. Use `make test-sandbox-users`
and `make test-sandbox-recovery` with the minimal guest. See the
[development instructions](../README.md#development-and-tests) for prerequisites.
