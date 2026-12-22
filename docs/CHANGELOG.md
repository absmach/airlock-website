# Changelog

## Unreleased

The development package is `0.2.0-dev`. The changes below are relative
to the existing [v0.1.0 tag](https://github.com/absmach/airlock/tree/v0.1.0).
The repository now includes a single-node server preview in `server/`.
It uses Atom for tenant access decisions, exposes a versioned HTTP API
and reconciles Fly Machines sessions after restart. The server ships
separately from the Hex library.

### Upgrade notes

- The standalone server supports `GET /v1/sessions/receipt` with
  `airlock.create` and the original `Idempotency-Key`. Both example and
  qualification clients now recover lost create replies through this
  lookup and save the key in a private header file. Upgrade the server
  before using these clients. No ledger migration is required.

- Rebuild the guest agent and relay with the updated Cargo lockfile. The
  minimum versions are now `serde_json` 1.0.157 and `serde` 1.0.230. Rebuild
  guest images and replace pinned image digests before using the update.
  See [RUSTSEC-2026-0650](https://rustsec.org/advisories/RUSTSEC-2026-0650.html),
  [RUSTSEC-2026-0649](https://rustsec.org/advisories/RUSTSEC-2026-0649.html)
  and [RUSTSEC-2026-0659](https://rustsec.org/advisories/RUSTSEC-2026-0659.html).

- The standalone server supports `GET /v1/sessions/{id}/receipt` with
  `airlock.read` and the command or upload's original `Idempotency-Key`.
  Earlier keys without a recorded outcome remain reserved and report
  `unknown`. Existing checkpointed ledgers need no migration.

- The standalone server now holds newly restored backups for operator
  review. Run `audit`, reconcile the snapshot against request history and
  use `accept-restore` before restarting. Both commands require live Fly
  read access. See the recovery procedure in `server/README.md`.

- The standalone server now requires explicit ledger initialization. Use
  `bin/airlock init` once for a new deployment or `bin/airlock adopt` for a
  verified first-preview ledger. Use the same launcher for startup and
  offline backup or restore. See `server/README.md`. Optional retention
  removes confirmed stops and their creation keys after the configured
  number of days. It is disabled by default.

- The library requires Elixir 1.20 or later in the 1.x series and Erlang/OTP 29
  or later. Review [configuration migration](docs/configuration.md) and set
  the environment explicitly. Trusted local execution needs a development
  or test environment and an explicit opt-in.
- Check [provider requirements](docs/provider-matrix.md) before rolling out.
  Production sessions require isolation. Choose optional provider clients
  in the host application.
- Drain existing sessions before changing worker protocols. Preserve stop
  records, deployment scopes and workspace backups. Older Fly Machines
  without recorded sizes and Northflank services without recorded plans
  cannot be reattached. See [Fly upgrades](docs/fly-machines.md#ownership-and-cleanup)
  and [Northflank upgrades](docs/northflank.md#recovery-and-upgrades).
- Review the [guest protocol](docs/guest-protocol.md) and Firecracker host
  identity, networking and storage requirements. Rebuild and qualify
  matching guest and relay binaries before accepting work.

### Session reliability

- Directory transfers now remove the temporary workspace tar when the
  transfer process dies while the BEAM is still running.
- Remote and Kubernetes WebSocket connections close if their owner exits
  during the upgrade handshake.
- Kubernetes commands and workspace transfers now require a top-level
  JSON status of `Success` to confirm completion. Whitespace is accepted,
  and nested fields or malformed JSON cannot signal success.

- `Runner.request_stop/1` distinguishes confirmed termination from pending,
  unknown and failed requests. The existing `stop_session/1` acknowledgement
  remains available. Durable lifecycle hooks can require explicit acknowledgement.
- Kubernetes and Firecracker support retained termination evidence. Fly and
  Northflank support host-persisted creation and stop references.
- Resource checks cover recovered sessions. Archive-backed host exports
  validate inputs, journal installation and support `Runner.recover_export/1`.
- Hosts can use their own session labels and observe lifecycle and usage
  events through telemetry.

### Gateway and egress

- The gateway and proxy can run independently of session ownership. The
  gateway rechecks authorization, bounds transfers and reports partial or
  unknown usage to the reserving host.
- Session-specific egress rules, credential revocation and connection limits
  are available where the provider supports enforcement.

## Compatibility policy

During 0.x, review migration notes before changing minor versions. Document
breaking changes and the upgrade path before release. Keep patch changes
compatible where possible and call out any urgent security restrictions.
Internal modules, test fixtures and provider-specific session metadata can
change. Persist documented recovery records instead of serializing session
structs. The guest protocol has its own version and feature negotiation.

The earlier `ATOMIC_*` environment aliases remain available in this development
build. See the [deprecation policy](docs/configuration.md). No maintenance
window or promise of backports is implied by a Git tag.
