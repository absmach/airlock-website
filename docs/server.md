# Airlock standalone server preview

Run one Airlock instance with a dedicated state volume, an Atom tenant and
a Fly Machines organization. Clients call Airlock's [HTTP API](openapi.yaml)
using an Atom bearer token. Atom makes every access decision. Airlock owns
the session lifecycle, tenant-scoped lookups, quotas and recovery.

The preview uses the same Elixir runner and Rust guest as the library.
It supports Fly Machines only. Local tests use a Fly simulator with the real
guest agent. Qualify the provider, image and network in a dedicated environment
before using this with untrusted workloads. The Fly configuration allows
outbound web and DNS traffic. It cannot enforce a destination allowlist.
Keep management, Atom and other privileged services inaccessible to guests.

## Run the checks locally

From the repository root, use the [development toolchain](../README.md#development-and-tests).
The first command runs local test fixtures. The remaining commands need Docker,
curl, jq and openssl. No Atom or Fly account is needed for these checks.

```sh
make test-server
make server-image
./server/smoke.sh
```

The smoke test checks the release over TLS with disposable settings and
redirects Fly endpoints to the container's own loopback interface. It also
checks single-writer locking, offline recovery and a full 8 MiB tmpfs.
It checks the installed applications against the release manifest, verifies
a JSON audit event and uses a pinned Prometheus image to validate
the metrics endpoint and exercise the alert rules.

Run `make test-server-upgrade` to [rehearse adoption and rollback](#upgrade-an-existing-preview)
on disposable Docker volumes. This requires the first server preview commit
in your Git checkout.

For a repeatable local concurrency check, run
`cd server && mix test --only server_load --warnings-as-errors` after
`make test-server`. Eight clients in two simulated tenants make 1,200
requests across eight real local guest agents. The test checks command
results, cross-tenant denials, duplicate creates, quotas, receipt lookup and cleanup.
It reports elapsed time and the 95th percentile of request latency.
Use these measurements for local comparisons only. Provider and Atom
latency in a real deployment still need separate measurement.

## Qualify the service

Use `make qualify-atom` for the local integration check. It requires the
same tools as the container smoke test. It starts a disposable Atom
container pinned by digest, logs in two synthetic tenants and uses a
local Fly simulator with the real guest agent. Only the first tenant can
create a session. The second can read its own tenant's sessions. The check
covers Atom denial, tenant isolation, idempotency, workspace transfer,
execution, receipt lookup and cleanup. It simulates a lost response after
creation for both clients and a failure before admission for the shell
example. The Atom port is bound to host loopback only.

**`make qualify-server` creates one billable Fly Machine.** Run it against
an already deployed, dedicated preview with an empty app prefix reserved
for the test. Use the same build and deployment settings on the client and
server. Keep other callers off the test service. Supply the following to
the test process through a private environment.

| Setting | Test requirement |
| --- | --- |
| `AIRLOCK_URL`, `AIRLOCK_ATOM_URL` | Trusted HTTPS origins of the management API and its Atom instance |
| `ATOM_TOKEN` | Short-lived bearer with all six permissions throughout a disposable tenant |
| `AIRLOCK_OTHER_ATOM_TOKEN` | Short-lived bearer with read access to a different tenant |
| `AIRLOCK_FLY_ORG`, `AIRLOCK_FLY_SANDBOX_PREFIX` | Same dedicated Fly organization and prefix as the target |
| `FLY_API_TOKEN` | Access to list apps and read app and Machine state for the whole test organization |

The client checks the Atom grants and empty prefix before provisioning.
It polls for readiness, checks the Machine's reported size against the
configured default, transfers a workspace and verifies ten command results.
It reads earlier upload and command receipts and checks tenant isolation.
It times 40 status reads at concurrency four and samples guest memory
before and after the requests. These samples describe guest memory at two
instants. Measure peak usage, throttling and sustained load separately.
The final JSON line includes the timings, session ID and cleanup outcome.
Keep run output private. The client saves the creation header in a private
temporary file before the POST and prints its path. It removes the file on
success. Use a private, persistent `TMPDIR` for recovery across client restarts.

After a successful create response the client requests termination even
when a check fails. Success requires both a stopped session and the app's
absence from the provider inventory. If the create response is lost,
use the [creation receipt](#check-a-lost-create-reply) within the retention window. Check
the dedicated prefix and outstanding reservations before another run.
Record the commit, guest image digest, region, provider quota, result and
any cleanup exceptions alongside the report. Never include bearer tokens
or command output in shared evidence.

## Configure Atom

Use an [Atom](https://github.com/absmach/atom) instance that supports
`GET /auth/introspect` and the GraphQL `authzCheck` mutation. Give clients
short-lived Atom tokens. Airlock sends the caller's bearer to both endpoints
and needs no Atom administrative secret. Introspection must return
`active: true`, `entity_id` and `tenant_id` as lowercase UUIDs. The check uses
that entity as `subjectId`, `tenant` as `objectKind`, and the tenant ID as
`objectId`. Routes with an ID in the path include `session_id` in context.
Creation and creation receipt lookup both use an empty context.
There is no local login, role database or cached grant.

Register these capabilities for object kind `tenant` in Atom and assign
only the operations a client needs. A grant applies to sessions throughout
that tenant unless Atom further restricts it. Session IDs alone grant no access.

| Atom action | HTTP operation |
| --- | --- |
| `airlock.create` | `POST /v1/sessions` with an empty JSON object and `GET /v1/sessions/receipt` with its original key |
| `airlock.read` | `GET /v1/sessions/{id}` and `GET /v1/sessions/{id}/receipt` |
| `airlock.stop` | `DELETE /v1/sessions/{id}` |
| `airlock.exec` | `POST /v1/sessions/{id}/exec` with a JSON argv array |
| `airlock.upload` | `PUT /v1/sessions/{id}/workspace` with an uncompressed tar |
| `airlock.download` | `GET /v1/sessions/{id}/workspace` |

For example, this Atom bootstrap fragment grants read access to an existing
entity. Replace the illustrative UUIDs with your tenant, entity and new
policy IDs. Extend the capability list and permission block for other actions.

```yaml
capabilities:
  - name: airlock.read
    description: Inspect sandbox state
    applicability:
      - object_kind: tenant
permission_blocks:
  - id: 44444444-4444-4444-8444-444444444444
    scope:
      mode: tenant
      tenant_id: 33333333-3333-4333-8333-333333333333
    actions: [airlock.read]
    effect: allow
direct_policies:
  - id: 88888888-8888-4888-8888-888888888888
    tenant_id: 33333333-3333-4333-8333-333333333333
    subject: {kind: entity, id: 22222222-2222-4222-8222-222222222222}
    permission_block_id: 44444444-4444-4444-8444-444444444444
```

A missing or invalid bearer returns 401. Atom denials return 403. Once
authorized, a caller looking up a session from a different tenant receives
404. If Atom cannot supply a valid decision the operation is refused.
Revocation affects subsequent requests. Previously admitted work can continue
until cancelled or expired. Expiry and cleanup run even during Atom outages.

## Deploy one instance

Prepare a dedicated [Fly organization and workspace image](../docs/fly-machines.md).
Use a unique prefix reserved for this deployment. The runner sweeps abandoned
resources under that prefix. Avoid overlapping prefixes across deployments.
The reference image needs the guest agent and egress guard. Publishing the
management service and publishing the guest image are separate operations.

Provide these settings at runtime through your deployment's secret manager
or a private environment file outside the repository. Never put tokens in
the image, request logs or URLs.

| Variable | Requirement or default |
| --- | --- |
| `AIRLOCK_ATOM_URL` | Required HTTPS origin. HTTP is accepted only on 127.0.0.1 or ::1 |
| `FLY_API_TOKEN` | Required Fly token scoped to the dedicated organization |
| `AIRLOCK_FLY_ORG` | Required organization slug |
| `AIRLOCK_FLY_SANDBOX_IMAGE` | Required `registry.fly.io/<app>@sha256:<64 lowercase hex characters>` |
| `AIRLOCK_FLY_SANDBOX_PREFIX` | Required unique lowercase app prefix, 1–24 characters, beginning with a letter |
| `AIRLOCK_FLY_REGION` | Optional Fly region |
| `AIRLOCK_AGENT_SECRET` | Required persistent random secret, at least 32 bytes. Generate with `openssl rand -hex 32` |
| `AIRLOCK_SERVER_DATA_DIR` | Dedicated absolute path. Container default `/data/state` |
| `AIRLOCK_SERVER_BIND` | IP address, default 127.0.0.1 or 0.0.0.0 in the container |
| `AIRLOCK_SERVER_PORT` | 8080 |
| `AIRLOCK_METRICS_PORT` | Disabled by default. Choose a separate port on 127.0.0.1 for Prometheus |
| `AIRLOCK_SERVER_CERTFILE`, `AIRLOCK_SERVER_KEYFILE` | PEM paths readable by the server, required together for non-loopback binds |
| `AIRLOCK_SESSION_SECONDS` | 900 from admission, range 10–86400 |
| `AIRLOCK_SERVER_CAPACITY` | 8 concurrent reservations, range 1–128 |
| `AIRLOCK_TENANT_CAPACITY` | 2 concurrent reservations per tenant, range 1–128 |
| `AIRLOCK_SERVER_RETENTION_DAYS` | 0 keeps receipts indefinitely. Set 1–3650 to expire confirmed stops |

On a **new deployment only**, initialize the state directory once. The
maintenance environment file needs only `AIRLOCK_ATOM_URL`, `AIRLOCK_FLY_ORG`
and `AIRLOCK_FLY_SANDBOX_PREFIX`. Use the same values for the server.
The container defaults to `/data/state`. Set `AIRLOCK_SERVER_DATA_DIR`
consistently if you change that location. See [upgrades](#upgrade-an-existing-preview)
for an existing ledger.

```sh
docker volume create airlock-state
docker run --rm --network none --env-file /etc/airlock/deployment.env \
  -v airlock-state:/data airlock-server:preview init
```

Mount TLS files readable by UID 10001, use an exclusive writable volume and
allow at least 45 seconds for shutdown. This example publishes only on the
host's loopback interface. Use a private management network with request rate
limits, body limits and timeouts. Disable logging of bearers, idempotency keys and bodies at proxies.

```sh
docker run --name airlock-server --stop-timeout 45 \
  --env-file /etc/airlock/server.env \
  -e AIRLOCK_SERVER_CERTFILE=/tls/cert.pem -e AIRLOCK_SERVER_KEYFILE=/tls/key.pem \
  -v /etc/airlock/tls:/tls:ro -v airlock-state:/data \
  -p 127.0.0.1:8080:8080 airlock-server:preview
```

For a native Linux release, install `flock`, set the absolute data directory
and run the following from `server/` with the same environment variables.
Use the `bin/airlock` launcher for all operations. It locks the directory
across the lifetime of the process and disables Erlang distribution.

```sh
mix deps.get --check-locked
MIX_ENV=prod mix release
_build/prod/rel/airlock_server/bin/airlock init  # first deployment only
_build/prod/rel/airlock_server/bin/airlock start
```

The warning about disabled port exposure is expected.
The management service publishes no guest preview ports.

Unauthenticated `GET /health/live` checks the HTTP listener.
`GET /health/ready` also checks the controller, ledger and drain state.
Monitor Atom availability, Fly credentials, image availability and quota
separately. Readiness does not contact those dependencies.

The server emits JSON audit events for management decisions and session
transitions. See the [monitoring guide](ops/README.md) for request IDs,
audit retention, local Prometheus scraping, alert rules and troubleshooting.

## Inspect a server release

The native release and container include `releases/<version>/licenses/`.
The directory contains Airlock's license, the license and notice files
for bundled Hex packages and a JSON manifest. To inspect the local image,
run the following from the repository root.

```sh
docker run --rm --network none --entrypoint sh airlock-server:preview \
  -c 'cat /app/releases/*/licenses/manifest.json' | jq .
```

The manifest lists the runtime applications, their versions and origins.
Hex entries also include the archive SHA-256 from the lockfile, declared
licenses and paths relative to the notice directory. The pinned versions of
Mint WebSocket and NimblePool omit standalone license files. They share the
Apache 2.0 text shipped by Mint. The release includes the NimblePool README
attribution. Review both packages again on upgrade.

Before distributing the image, review the exact Erlang/OTP and Elixir
builds, native libraries, operating system packages and additional notices
separately. The manifest covers the BEAM applications. It does not inventory
all software in the image.

## Use the client

Set `AIRLOCK_URL` to the management origin matching the TLS certificate.
Supply a short-lived `ATOM_TOKEN` with all six permissions. Run
`./server/example.sh` from the repository root. **This creates a billable
Fly Machine.** The example polls for readiness, uploads a file, prints it
inside the guest, downloads the workspace and polls for confirmed deletion.

- Send `Authorization: Bearer <token>` on every session request. Include
  `Content-Length` on JSON and tar bodies. Use a fresh `Idempotency-Key`
  for each create, command and upload. Save the key before sending.
- Repeating a create key in the same tenant retrieves the original session,
  including a stopped one while its receipt is retained. Only one operation runs per ready session.
  Commands and uploads share a key namespace per session. A repeated key
  returns 409. Never automatically retry a lost command with a new key.
  The ledger stores mutation statuses and key hashes. It stores no bearer,
  command arguments, exit codes, output or workspace contents.
- Client disconnects leave admitted work running. A completed command can
  have a nonzero exit code. Output is returned once, as base64 of up to
  64 KiB of combined output. A missing executable returns 422 and leaves the
  session available for another command. The response sets `truncated`
  if the runner or HTTP service cut the output.
  JSON bodies are limited to 16 KiB, commands to 128 arguments.
- The server buffers bounded tar bodies and validates them before import
  and after export. Uploads are limited to 4 MiB. Downloads allow 6 MiB
  including headers. Both allow 2048 entries and 4 MiB of file contents.
  Links, unsafe paths and reserved entries are rejected. A download of
  such a tree returns 422. Treat exports as untrusted. Keep temporary
  storage private and bounded.
- The listener accepts up to 16 concurrent connections. Work has a 30-second
  deadline, provisioning a 120-second deadline. A timer checks once a second.
  Work that times out, or a command or upload that fails in the worker,
  stops the session, because its effect inside the guest is unknown.
  Stop cancels work and begins cleanup. A 202 response means cleanup still
  needs confirmation. Poll until the state is `stopped`.

### Check a lost create reply

Send `GET /v1/sessions/receipt` with the original `Idempotency-Key` header
and an Atom bearer for the same tenant with `airlock.create`. This checks
the retained reservation without starting a Machine or extending its lifetime.
The response contains only the session ID. Use `GET /v1/sessions/{id}` with
`airlock.read` to check its current state.

Both clients try the lookup after a lost response. They print the path to
a private creation header file and retain it on failure. For manual recovery,
set `CREATION_HEADER` to that path and `AUTH_HEADER` to a separate private
file containing the current `Authorization: Bearer …` header.

```sh
curl -q --fail --silent --show-error -H "@$AUTH_HEADER" -H "@$CREATION_HEADER" \
  "$AIRLOCK_URL/v1/sessions/receipt"
```

**A 404 does not establish that creation failed.** The POST may still be
pending, the tenant may differ, or the row may have expired or be missing
after a restore. Check the tenant and poll the receipt with backoff.
Reconcile outstanding reservations and provider inventory before starting
another session. Remove the header file once recovery is complete.

### Check a lost command or upload reply

Save the session ID and original operation key before sending a mutation.
Use the same key in the `Idempotency-Key` header of
`GET /v1/sessions/{id}/receipt`. Keep it out of the URL. The read uses
`airlock.read` and never starts work. The response is limited to the kind
and state, for example `{"kind":"exec","state":"completed"}`. Session
`last_operation` still reports only the latest mutation.

| State | Meaning and next step |
| --- | --- |
| `running` | Airlock admitted the operation. Poll the same receipt with backoff. |
| `completed` | The guest returned a result. A command may have exited nonzero. Verify the intended effect separately if the original result was lost. |
| `rejected` | Archive validation failed or the guest could not find the executable. Correct the request and submit it with a fresh key. |
| `unknown` | Airlock cannot establish the outcome. Reconcile any external effects before deciding whether to repeat the operation. |

A 404 can indicate a request still awaiting admission, an unused key, a
different tenant or a missing or expired session. After a restore, newer
operations may also be missing. **A 404 cannot prove that work never ran.**
Do not automatically replay a mutation after a lost response. Queries stay
available through session shutdown until the row is pruned. Keep recovery
records for the full [retention window](#retention-and-retries).

Older ledgers keep the latest receipt and hashes of earlier keys. Earlier
keys with no saved result return `{"kind":"unknown","state":"unknown"}`
and remain reserved. No migration is required for a checkpointed ledger.

## Recovery and preview limits

The controller records the creation intent in a disk-backed Mnesia table
before starting a Machine. It records the provider identity before marking
the session ready. It records command and upload keys before dispatch.
SIGTERM marks the server unready and allows up to 20 seconds to drain.
After a restart the controller closes previously live sessions and marks
interrupted mutations `unknown`. It never replays their effects.

Use a local filesystem with directory locks, atomic rename and file and
directory sync. Use one writer on one host. The server refuses to start
on an empty directory or a ledger bound to a different Atom origin, Fly
organization or app prefix. It verifies the recorded rows against a
separate checksum at startup. A pending transaction can recover at either
complete boundary. A disk write error blocks further writes until restart.
Check the mount, free space and logs before restarting. Preserve the failed
volume for diagnosis. Never initialize over a missing mount or delete a
checkpoint to force a restart.

An `uncertain` creation retains its reservation. An absent Machine can still
appear later. Airlock checks again every 15 seconds and stops the original
instance if observed. A `stopping` session also counts toward capacity while
provider confirmation is pending. Investigate prolonged uncertainty with the
session ID and Fly app name `<prefix>-<id>`. Check provider history, ownership
and delayed requests. Preserve the ledger and avoid deleting a mismatched
resource. The preview has no manual quota-release endpoint.

### Retention and retries

Each session allows 128 mutation keys. The ledger admits 10,000 retained
sessions, including stopped records. At the limit, new creates return 429.
Choose `AIRLOCK_SERVER_RETENTION_DAYS` to cover the longest client retry
window, with enough space for peak daily creates. The default 0 preserves
all receipts. A positive value enables cleanup at startup and once a minute,
in batches of 128. Only the time of a confirmed stop starts the clock.
Expiry, ambiguous creates and pending stops keep their reservations. A
definitive create rejection releases capacity after any original Fly app
has been confirmed gone. The creation receipt stays until retention expires.
Keep the system clock accurate.

**Once a receipt expires, repeating its creation key can start a new
billable Machine.** Use unique creation keys, enforce a retry deadline in
clients and avoid shortening retention while retries may be outstanding.
Removal also deletes the session's operation history. Old backups and
database logs may still contain previous records.

### Upgrade an existing preview

The first preview has no checkpoint. Use `adopt` only for this format.
The launcher refuses adoption of a ledger that already has a checkpoint.

1. Pause clients, drain the service and stop all writers. Check outstanding
   sessions against Fly. Preserve the original image, deployment settings,
   secrets and a consistent offline copy of the entire state volume.
2. Check the original Atom and Fly settings. Mount a writable copy of the
   stopped volume at `/data`. Run the initialization command above with
   `adopt` in place of `init`, then run `verify`. Adoption trusts the
   records and binds them to this deployment. Older confirmed stops receive
   a full retention interval starting at adoption.
3. Before starting a writer, compare the verified session and outstanding
   counts with the original inventory. If this check fails, keep the copy
   for diagnosis. Roll back by pairing the original image with its original
   volume and settings. Keep the two writers mutually exclusive.

**Once the new service can write or reconcile sessions, the old copy may
be stale.** Keep clients paused if a problem arises. Preserve the new
ledger and reconcile provider changes, creation keys and operation receipts
before choosing a recovery point. Returning to an older volume could lose
accepted work or cause a duplicate billable session.

The [upgrade check](test-upgrade.sh) builds the original image from
`5fead22` and the candidate from this checkout. With container networking
disabled, it writes records for two tenants sharing a creation key, adopts
a cold copy and verifies both tenants' records, including an unresolved
creation and older command keys. It then reopens the original volume with
the old image. This exercises rollback before cutover. It does not simulate
live provider changes after cutover.

### Offline backup and restore

Stop the server first. Keep the image, original secrets and deployment
settings available for recovery. The backup destination must be a new
directory on a separate writable mount. Protect it like the state volume.
These commands use illustrative volume names. The launcher holds an
exclusive lock for each operation. No network or provider credentials
are required.

```sh
docker stop -t 45 airlock-server
docker volume create airlock-backups
docker run --rm --network none --user 0:0 --entrypoint install \
  -v airlock-backups:/backups airlock-server:preview \
  -d -m 0700 -o 10001 -g 10001 /backups/airlock
docker run --rm --network none --env-file /etc/airlock/deployment.env \
  -v airlock-state:/data -v airlock-backups:/backups \
  airlock-server:preview backup /backups/airlock/snapshot-001

docker volume create airlock-restored
docker run --rm --network none --env-file /etc/airlock/deployment.env \
  -v airlock-restored:/data -v airlock-backups:/backups:ro \
  airlock-server:preview restore /backups/airlock/snapshot-001
docker run --rm --network none --env-file /etc/airlock/deployment.env \
  -v airlock-restored:/data airlock-server:preview verify
```

Pre-provision the backup mount with a private directory writable by UID
10001. Retain both `sessions.bup` and `airlock.checkpoint`. Copy the
snapshot off the host and periodically test a restore. Restore only trusted
snapshots into empty directories. The checksum detects accidental damage.
It cannot authenticate the backup or detect a rollback to a complete older
copy. A failed restore may leave a partial directory. Preserve the source
and retry on another empty volume.

### Audit before resuming a restore

A restored directory starts with an `airlock.restore-pending` marker.
The management server refuses to start while this marker exists. Keep all
writers and clients stopped. A local `verify` checks the ledger only.
Use `audit` for a provider comparison on a restored or current volume.

The two commands below need network access and a Fly token that can read
the full organization inventory and app and Machine details. They require
no tenant tokens or guest secrets. The token must be set in the invoking
environment. The audit inspects [Fly's organization app listing](https://fly.io/docs/machines/api/apps-resource/)
before and after the per-session checks. It only reads provider state.
It never claims a Machine, renews a lease, deletes an app or frees capacity.

```sh
docker run --rm --env-file /etc/airlock/deployment.env -e FLY_API_TOKEN \
  -v airlock-restored:/data airlock-server:preview audit
```

The JSON report lists only session IDs, local states, Machine counts,
observations and recommended actions. A missing count means the app was
absent from the listing. An unavailable, malformed, incomplete or changing
inventory blocks acceptance. Repeat after resolving access or consistency
issues. A blocked report exits with status 2.

| Action | Operator procedure |
| --- | --- |
| `investigate` | Stop. Check for an app missing from the ledger, changed owner, unexpected Machine count or an inconclusive lookup. Compare the app and Machine histories with the original deployment records. Never force-delete a replacement by name. |
| `hold` | No matching creation has been observed. Preserve the reservation. Inspect delayed requests with the provider. Startup will continue polling even if the app is currently absent. |
| `reconcile` | The service can resume verification and cleanup using its recorded identity. Check the resulting stop status after startup. |

If a creation remains ambiguous, retain its reservation and creation key.
Use the session ID to locate the original request in provider history.
Absence alone cannot establish that a delayed creation will never run.
There is no administrative override to discard that reservation.

**Check for activity after the snapshot.** A stable inventory cannot show
already deleted apps or recover missing idempotency keys. Compare backup
counts, client request logs and Fly history for the entire gap. Recover
a newer backup if necessary. Keep clients paused and do not accept the
restore while a missing request can still be retried or a resource remains
unaccounted for. For an unresolved gap, preserve the volume for investigation.

After this review, run the following command. It repeats the live checks
under the volume lock and removes the marker only on a non-blocked report.
It does not settle any reservations.

```sh
docker run --rm --env-file /etc/airlock/deployment.env -e FLY_API_TOKEN \
  -v airlock-restored:/data airlock-server:preview accept-restore
```

Start exactly one server with the reviewed volume in place of the old one.
Startup reconciles outstanding sessions and closes their original Machines.
Keep the source snapshot until cleanup and client retry behavior are verified.
