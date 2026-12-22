# Firecracker host operations

Use a dedicated Linux worker with KVM. The host manages the microVM,
its storage and any TAP devices. Review the guest build inputs in
`priv/sandbox/README.md` before building or upgrading. Verify isolation,
limits and network controls on the target worker before running untrusted
work. The recovery test below covers monitor cleanup only.

## Session lifecycle

The public entry point remains `Airlock.Runner.Firecracker`. The host
implementation splits launch and cleanup across these modules.

| Module | Responsibility |
| --- | --- |
| `Paths` | Check the worker identity, private run directory, manifest and host files before launch. |
| `Storage` | Reserve the session directory exclusively, persist the worker and purpose, and create the workspace disk and mount targets. |
| `Identity` | Reserve a host UID and GID when configured, grant file access and verify the live credentials. |
| `TapPool` | Verify kernel device attributes and ownership for dedicated networked monitors. |
| `Network` | Allocate a TAP, construct guest network settings and provide proxy and preview addresses. |
| `Launch` | Identify the waiting namespace child and persist its host PID before authorizing exec. |
| `Boot` | Prepare the jail, start the relay and verify the [guest greeting](guest-protocol.md) and resource limits. |
| `Cleanup` | Recheck ownership, stop the recorded monitor and reclaim resources only after confirming exit. |

Use one local filesystem supporting hard links for the run directory and
its `taps` subdirectory. A worker publishes a complete TAP owner record by
linking it into the pool. Reclamation checks that the original session
directory is gone. An unreadable owner, an empty lock or an interrupted
`.reclaim` guard can leave a TAP unavailable. Drain the affected worker
pool and verify the original monitor has exited before repairing records.

## Local qualification

Run these checks as the unprivileged worker account on a disposable Linux
KVM worker. The qualification target needs the reference image, including
Node.js and curl. It also needs the [launcher prerequisites](#launcher-prerequisites),
cgroup v2 with swap control, a reachable systemd user manager,
writable workspace storage, access to `/dev/kvm` and `/dev/net/tun`,
unprivileged user and network namespaces, `unshare` with `--keep-caps`,
`setpriv`, `ip`, `nft` and curl. Build the image first. The qualification
run itself needs no cloud credentials or external network route.

```sh
make deps
make sandbox-image
make qualify-firecracker
```

The target runs with worker-owned TAPs. To repeat the suite with dedicated
identities, follow [the per-TAP qualification instructions](#verify-dedicated-identities).

Each target creates a fresh network namespace, two TAPs, a gateway and a
dummy uplink. It loads the same nftables policy as `host-setup.sh` twice
to test replacement. Before entering the namespace the script records the
device and inode of root-owned image inputs and parent directories. The test
worker uses those identities because the namespace maps the worker account
and any delegated IDs. Other unmapped owners remain untrusted. The test process starts
with no effective capabilities.
The script leaves the worker's interfaces, host firewall, NetworkManager
configuration and installed services alone. Its temporary proxy permits
a loopback test service inside the namespace. Keep the normal restriction
on internal destinations in deployments.

Each suite starts 22 guests across eight scenarios with at most two guests
running together. The target fails if a prerequisite is missing, a test
fails or any expected firewall drop counter stays at zero.

| Check | Evidence required |
| --- | --- |
| Monitor isolation | Inspect live networked and offline monitors through procfs. Check namespaces, capability sets, seccomp, process limits, mount flags, file modes and access to the TUN device. |
| Host limits | Monitor PID in the session scope, 125% CPU, 640 MiB memory, zero swap and 64 tasks. Lower the live CPU limit to 75% and observe that the session no longer reports the agreed limits. |
| Guest network | No default route for a networkless guest. A networked guest reaches the permitted gateway port. The host can reach a live guest server. Firewall counters confirm denied connections to that server from a peer, to a private host port and through the dummy uplink. |
| Credential revocation | Two guests open real CONNECT tunnels. Denying one session closes its tunnel and a new connection receives HTTP 403. The second tunnel remains open until its session stops. |
| Concurrent requests | One guest calls the model gateway while another uses CONNECT. Each sends 256 requests per round with up to four transfers in flight. Allow both, deny the second guest, then restore its rule and retire the first guest's token. Verify every status, the IDs that reached the loopback upstream, and 512 model usage reports. |
| Mixed sessions | Hold an offline guest open during a second launch. Only the networked session claims a TAP. In dedicated mode both sessions reserve distinct IDs. |
| Mismatched pool | Request dedicated IDs that do not match the TAPs. Verify that admission fails and the pending egress credential is removed. |
| Worker restart | Halt an independent BEAM with a live guest. Verify its original limits under different worker defaults, change the live task limit and observe the failed budget check. Sweep the orphan and reclaim its TAP while a second guest still runs. |
| Cleanup under contention | Fill both TAP slots and reject a third request. Kill an owner and race six stop requests while the other guest still runs. Repeat five times. Check exit receipts, credentials, workspaces and TAP claims. |

Record the revision, image manifest and worker versions with each run.
The local run used Firecracker 1.16.1, guest kernel 6.1.102, host Linux
7.3.4, systemd 262 and nftables 1.1.7. Both ownership modes passed all eight scenarios. This is
a bounded local test. A deployment still needs checks for real routing,
firewall conflicts, host reboot, sustained load, production storage and
host-side accounting. The separate recovery test also covers interrupted stop delivery.

### Resource pressure tests

Run `make qualify-firecracker-pressure` as the unprivileged worker with a
built guest image, KVM and the systemd user scopes described above. This
target needs `unshare`, `setpriv`, `findmnt`, `mount`, GNU coreutils and
permission to mount tmpfs in a private user and mount namespace. It uses
an empty network namespace and needs no TAP devices or firewall setup.

The test verifies the mount source and its limits of 96 MiB and 256 inodes
before applying pressure. A run boots 17 real guests across five scenarios.

- Race six starts for two slots in four rounds. Hold both owners until the
  other four requests are refused. Write and hash data in each guest,
  verify the session's own data and observe an increase in the cgroup's
  `nr_throttled` counter under a 50% CPU quota.
- Fill a 64 MiB guest workspace. Verify its peer can still write and that
  removing the large file restores writes in the first guest.
- Pause an import after the first 256 KiB and verify extraction has begun.
  Kill the owner in one run and stop the guest in another. Check that the
  temporary archive disappears, teardown produces a delivered receipt and
  the peer stays usable with its own workspace.
- Exhaust host tmpfs space. Check that a new reservation rolls back and the
  live guest can still stop with a delivered receipt.
- Halt a separate BEAM with a live guest, exhaust tmpfs inodes and sweep
  the orphan. Confirm exit, a single delivered receipt and capacity reuse.

These are bounded regression tests. Repeat the workload on a disposable
worker with the intended filesystem and quotas before deployment.

## Resource enforcement

Set `max_sessions` on the Firecracker adapter to limit concurrent sessions
across workers sharing one run directory and network namespace. The runtime
setting is `AIRLOCK_SANDBOX_MAX_SESSIONS`. Use a positive integer and the same
limit on every worker. The default `:infinity` preserves existing behavior.

Airlock serializes directory reservation and counts UUID entries, including
boots in progress and uncertain shutdowns. At capacity, startup returns
`{:error, :session_limit_reached}` before allocating a disk, identity or TAP.
A failed launch that rolls back its reservation or a verified teardown frees
the slot. Retained stop receipts do not consume slots. Reconcile abandoned
sessions before raising the limit. Size it for aggregate memory, CPU and
workspace growth. The limit cannot reserve free disk space or account for
other applications on the host.

Set `required_capabilities: [:enforces_budgets]` on the runner or in the
session request when a host scope is mandatory. A worker without a user
manager may otherwise run a guest without host limits. A systemd scope
that fails verification prevents the guest from being handed to a caller.
Airlock attempts teardown and retains unresolved cleanup evidence.

`Runner.capabilities()` reports whether the launcher can request a scope.
`Runner.capabilities(session).enforces_budgets` checks the recorded monitor
and rereads the scope. It requires the exact PID in `cgroup.procs`, the
configured quota-to-period ratio in `cpu.max`, the memory ceiling in bytes
in `memory.max`, zero in `memory.swap.max` and the task ceiling in `pids.max`. Missing or changed
values fail the check. See the [Linux cgroup v2 controller definitions](https://docs.kernel.org/admin-guide/cgroup-v2.html).
These are host monitor limits. The guest has its own vCPU count and RAM.
Ancestor constraints may further reduce available resources.

Both the relay and Firecracker consume resources in the same scope. Include
the relay when sizing memory and task limits. The worker verifies the
child's scope before authorizing exec, again after the guest greeting and
on a capability query. It does not continuously monitor the guest. If a
later check fails, stop admitting work, request termination and check the
receipt before releasing capacity.

The worker stores the original limits with the monitor identity before
authorizing launch. A replacement worker can call `Runner.capabilities(session)`
on an entry from `Firecracker.list_abandoned/0`. The check uses those recorded
limits even when the new worker has different defaults. It also checks the
exact scope path for this user and asks the relay to identify the live
process again. An old record without limits, malformed budget data, a
changed identity or a stopped guest returns `enforces_budgets: false`.
The original identity still governs cleanup. A recovered handle does not
grant ownership or allow work to resume.

## Launcher prerequisites

Use a dedicated worker account with a nonzero UID and primary GID. Give
it only the group memberships it needs, including access to KVM. Keep
the worker environment, PATH and deployment configuration trusted.

- Give the worker its own local `run_dir`. Airlock creates missing directories
  with mode `0700`. It refuses an existing run directory with another owner
  or mode and rejects symlinks in this path. Check existing installations
  before upgrading. Workspace disks start with mode `0600`.
- Use regular files owned by root or the worker for the manifest, kernel,
  root disk, Firecracker executable and relay. Group or other write access,
  set-ID bits and file symlinks are refused. Manifest paths must be relative
  and cannot contain parent traversal. Store inputs under root or worker-owned
  directories protected against replacement. A sticky directory such as
  `/tmp` is allowed. Directory links in an image path are checked along
  with their targets. These ownership checks assume root and the worker
  cooperate. Deploy trusted builds and verify image digests separately.
- Allow user, mount, IPC, UTS and PID namespaces. The relay needs Linux
  [close_range with CLOSE_RANGE_CLOEXEC](https://man7.org/linux/man-pages/man2/close_range.2.html)
  (Linux 5.11 or later), [pivot_root](https://man7.org/linux/man-pages/man2/pivot_root.2.html),
  `umount2` and capability operations. A failed
  restriction aborts launch. A systemd scope also requires swap control.

The worker prepares a read-only jail, kernel, root disk and monitor executable.
Only the workspace disk and socket directory need writable file mounts.
The jail exposes KVM and adds the TUN device only for a networked guest.
The relay checks the user namespace mappings, applies a restrictive
umask, sets no-new-privileges and closes inherited descriptors above standard
error on exec. It switches the mount namespace root to the jail, detaches
the old root and clears all five
[capability sets](https://man7.org/linux/man-pages/man7/capabilities.7.html)
before executing Firecracker. The [process limits](https://man7.org/linux/man-pages/man2/getrlimit.2.html)
cap open descriptors at 1,024 and bound individual file growth by the
workspace size. Core file size, locked memory and POSIX message queue
limits are zero. Lower inherited limits
remain in force. Check the host core dump handler separately.

## Dedicated monitor identities

The default `monitor_identity: :worker` uses the worker's host UID, GID and
supplementary groups for every monitor. Offline and networked workers can
allocate a distinct host UID and GID to each live monitor. This follows the
[Firecracker recommendation for concurrent VMs](https://github.com/firecracker-microvm/firecracker/blob/v1.16.1/docs/prod-host-setup.md).
The guest's own users are independent of these IDs.

An integer pair count selects **offline** mode. For example, the following
pool supports up to eight guests without network interfaces.

```elixir
config :airlock, Airlock.Runner.Firecracker,
  run_dir: "/var/lib/airlock/offline",
  monitor_identity: {:subordinate, 100_000, 200_000, 8}
```

The numbers are an example first host UID, first host GID and pair count.
Use ranges delegated to the worker through
[newuidmap](https://man7.org/linux/man-pages/man1/newuidmap.1.html) and
[newgidmap](https://man7.org/linux/man-pages/man1/newgidmap.1.html).
Reserve these IDs for one Airlock pool. Avoid overlap with login accounts,
rootless container tools or other workers using a different run directory.
All workers in the pool must share the same run directory, host and network
and PID namespaces. Drain the pool before changing its settings.

The host needs [unshare](https://man7.org/linux/man-pages/man1/unshare.1.html)
from util-linux 2.39 or newer, working mapping helpers, `setfacl` and a
filesystem supporting [POSIX ACLs](https://man7.org/linux/man-pages/man5/acl.5.html).
Keep the enclosing session directory private. Each delegated ID needs access
to KVM and read access to the guest kernel and root disk. It must be able to
execute the Firecracker binary. Provision those permissions explicitly.
Airlock leaves host devices and shared images unchanged.

An offline pool rejects network egress rules. For either dedicated mode,
a failed mapping, file permission change or credential check fails the
launch. Airlock never retries under the worker UID.

Each session reserves its pair in `monitor-ids` under the session directory.
Allocation is serialized across workers. An offline request with no free
pair returns `{:error, :monitor_identity_exhausted}`. An ambiguous claim
blocks allocation.
Keep the records through restarts. Cleanup releases the pair after verified
monitor exit or a failure before launch. The worker can control its own
[user namespaces](https://man7.org/linux/man-pages/man7/user_namespaces.7.html)
and uses the same process handle and identity checks during recovery.

The relay clears supplementary groups and switches real, effective and saved
IDs to the delegated pair. The worker verifies the IDs, groups, capabilities
and no-new-privileges in procfs before handing out a session. Named ACLs give
the monitor access to its workspace, configuration and socket directory.
The socket inherits a write grant for the worker. The monitor's `0057` umask
preserves the ACL write mask. The owning group and other users have no
access through that ACL. Shared-identity monitors retain the `0077` umask.

### Networked monitors with dedicated TAPs

Use `:per_tap` in place of the integer count. Each TAP consumes one UID and
GID in a pool sized by `tap_count`. Configure the worker and host setup with
the same starting IDs, TAP count, interface prefix and network settings.

```elixir
config :airlock, Airlock.Runner.Firecracker,
  run_dir: "/var/lib/airlock/networked",
  tap_count: 8,
  monitor_identity: {:subordinate, 100_000, 200_000, :per_tap}
```

Drain all guests before running host setup. It recreates the TAP devices and
updates the host firewall and boot service. Run it from a trusted installation
on a dedicated host. Replace the sample account and ranges with your own.

```sh
sudo ./priv/sandbox/host-setup.sh --user airlock --taps 8 \
  --tap-uid-base 100000 --tap-gid-base 200000
ip -j -details link show type tun
```

The script uses [getsubids](https://man7.org/linux/man-pages/man1/getsubids.1.html)
to check each range against the worker's delegations before changing devices.
Both options are required together. Omitting both creates worker-owned TAPs.
Allow each delegated identity to open `/dev/net/tun` and `/dev/kvm`.
Use iproute2 with JSON link details. TAP 0 belongs to UID 100000 and GID
200000 in this example. TAP 1 belongs to UID 100001 and GID 200001.
Linux [checks both configured IDs at attachment](https://github.com/torvalds/linux/blob/master/drivers/net/tun.c#L501-L507).

Before allocating a networked session, Airlock checks every configured TAP
in the worker's network namespace. A device must be up, persistent, single
queue and configured for virtual network headers without packet information.
Missing details or mismatched ownership return `{:error, :tap_pool_unverified}`.
Airlock selects an idle device with a free identity pair and an available
lock. If none is available, admission returns `{:error, :no_tap_available}`.
After the guest greeting the worker rechecks the kernel interface index,
ownership and carrier. It never silently switches to an offline guest or
moves the same identity to a different device.

A session requesting `egress: :none` reserves a pair without attaching its
TAP. The slot stays unavailable to networked sessions until confirmed exit.
The worker checks TAPs at launch. Operators still need to monitor the host
firewall and device state throughout service.

### Verify dedicated identities

On a disposable KVM host, reserve two consecutive pairs and substitute their
starting IDs below. The target uses the reference image and `setpriv`.

```sh
AIRLOCK_TEST_SUBUID=100000 AIRLOCK_TEST_SUBGID=200000 make qualify-firecracker-identities
AIRLOCK_TEST_SUBUID=100000 AIRLOCK_TEST_SUBGID=200000 make qualify-firecracker-per-tap
```

The offline tests inspect simultaneous monitors, check each disk's read and write
permissions under both identities, exhaust the pool and verify reuse after
shutdown. A separate BEAM exits without cleanup. Its replacement checks
that the orphan still holds its pair and recovers it before reuse.

The per-TAP target runs the [network suite](#local-qualification) with the
two pairs mapped into a disposable user and network namespace. It requires
`getsubids` and nested user namespace support. No persistent host setup is
needed for these tests.

## PID isolation and diagnostics

The relay enters the jail, prepares a [PID namespace](https://man7.org/linux/man-pages/man7/pid_namespaces.7.html)
for its child and drops privileges. Firecracker runs as PID 1 there. The
relay remains in the worker's PID namespace and waits for the child. Both
processes run under the selected host identity.

The child arms a [parent-death signal](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html)
and waits up to 15 seconds for permission to exec. The worker checks the
relay's single waiting child through
[procfs children](https://man7.org/linux/man-pages/man5/proc_tid_children.5.html)
and verifies [PPid and NSpid](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html).
The host kernel must provide `CONFIG_PROC_CHILDREN`. Workers need a procfs
mount matching their own PID namespace and permission to read these fields.
The worker repeats the check after obtaining the process identity and
writes it to disk before sending permission. The launch handshake and
guest greeting share `boot_timeout_ms`. A closed or expired gate prevents
exec. Losing the relay kills the monitor. Losing the BEAM after launch
can leave a live relay and guest for recovery.

The Erlang port connects to the relay. The relay's exit status reports the
monitor's outcome to a session watcher. The recorded PID, stop receipt and budget
checks identify the monitor on the host. Never use the port PID as a
replacement for the recorded PID.

The monitor's standard input and output go to `/dev/null`. The relay
scans at most the first 64 KiB of standard error for a busy device and
drains the rest in bounded memory. A failed monitor can emit one fixed
busy indication through the relay. Raw diagnostics and setup stderr are
discarded. Airlock stores no monitor log and does not forward guest console
text to the worker. Use the launch error, exit status, cgroup counters and
stop records for diagnosis. Configure host journal, firewall log and core
dump retention independently.

## Production review

**Experimental for untrusted workloads.** The custom launcher has not
demonstrated equivalent isolation to the upstream jailer. Review
[Firecracker 1.16.1 production host recommendations](https://github.com/firecracker-microvm/firecracker/blob/v1.16.1/docs/prod-host-setup.md)
for each deployment. The local review found these boundaries.

| Area | Current behavior and remaining work |
| --- | --- |
| Monitor process | Both paths detach the old root and isolate monitor PIDs. Airlock keeps the worker's network namespace and bind-mounts host devices. Review device permissions and the [upstream jailer](https://github.com/firecracker-microvm/firecracker/blob/v1.16.1/docs/jailer.md) network namespace option for the deployment. |
| Output | The launcher clears the monitor environment except for a fixed PATH, redirects standard input and output to `/dev/null` and requests `8250.nr_uarts=0`. The relay filters diagnostics. Monitor the host-side logs separately. |
| Network | The worker discovers TAPs in its network namespace. The `:restricts_egress` declaration assumes the operator installed and maintained the policy. Verify it on the target host and assess packet rate controls. |
| Host resources | Check host and guest patching, microcode, swap, memory sharing, CPU placement, storage limits and I/O contention independently. Scope checks alone cannot qualify these controls. |

## Monitor recovery and upgrades

Elixir manages the guest lifecycle. The Linux relay performs the final
process setup and reaps the monitor. Check that `airlock-relay --launch-version`
prints `3`. Earlier versions lack the PID namespace handshake.
Its separate operations to identify and stop a monitor use
[pidfd_open](https://man7.org/linux/man-pages/man2/pidfd_open.2.html)
and [pidfd_send_signal](https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html).
The guest protocol is unchanged. The worker and the relay must see the
same host PID namespace and procfs. Allow the pidfd system calls.

For streamed commands the worker sends the guest arguments, working directory
and environment in an EXEC frame over the relay's standard input. They stay
out of the host relay's command line. The relay must report `exec-stdin`
when invoked with `--capabilities`. The old command-line format is retired.

Both the worker and the relay can repeat the initial vsock `CONNECT`
exchange up to twice if the socket closes early. They stop retrying on
explicit refusal. Once the handshake succeeds, a lost reply can mean
that the command already ran. Reconcile its effects before deciding
whether to issue another command.

**Upgrade the host relay with the library.** Drain existing guests before
upgrading. A normal image build includes the relay. To keep an existing
guest image, build only the host binary from the repository root.

```sh
cargo build --locked --release --bin airlock-relay --manifest-path priv/sandbox/agent/Cargo.toml
```

Install the resulting executable at the manifest's relay path or configure
the path in the host application.

```elixir
config :airlock, Airlock.Runner.Firecracker,
  relay_path: "/opt/airlock/bin/airlock-relay",
  run_dir: "/var/lib/airlock/sessions"

config :airlock, Airlock.Runner, adapter: Airlock.Runner.Firecracker
```

Use a dedicated local directory owned by the worker account. Keep it
available across worker restarts. All workers sharing this directory must
share one Linux host, PID namespace and network namespace. A missing or
older relay returns
`{:error, :monitor_identity_unavailable}` before a new guest is provisioned.

The worker writes a launch marker before starting Firecracker. It then
atomically replaces that marker with the child's host PID, host boot ID,
process start time and cgroup before allowing the child to exec. Before
signalling, the relay opens a process handle and checks its identity.
Airlock waits for observed exit before releasing a
TAP or deleting a workspace. A stop marker lets the next sweep retry even
if the owning BEAM is still alive.

Run `Airlock.Runner.sweep_abandoned/0` at startup and after an interrupted
stop. The host can enable periodic retries with `sweep_interval_ms` in
the Runner configuration. Preserve the session ID, original monitor identity,
start time, stop intent and outcome in the host's durable records. Never
reuse an ID or issue a new create to resolve an ambiguous response.

## Stop receipts and delivery

`Airlock.Runner.Firecracker.cleanup_status(session)` reads the original
monitor record without signalling the process or invoking a hook.

| Result | Evidence |
| --- | --- |
| `:active` | Matching launch record with no stop marker. Guest health is unknown. |
| `:pending` | Stop intent recorded. Keep the reservation until completion. |
| `{:ok, receipt}` | The worker verified exit and retired the matching guest directory. |
| `:unknown` | Missing, conflicting or unreadable evidence. Reconcile on the original host. |

The worker uses a Linux abstract Unix socket to serialize stop attempts for
one session across BEAM processes. The kernel releases this name on worker
death. A competing attempt waits up to five seconds to acquire the name.
Retry `{:error, :stop_busy}` after checking the original session. Keep hooks
short and avoid calling stop again from inside a hook.

The worker reserves a one-byte `stop-ready` file before launch. A stop
renames it to `stopping` and retries reuse that marker. Older sessions
without a reservation still need space to write the marker. Keep free
space and inodes available for metadata operations. A read-only filesystem
or a failed rename can still block teardown. Restore write access and retry
the original stop if intent could not be recorded.

After confirming exit and rechecking the monitor identity, the worker
removes the workspace disk first to free space for cleanup. It then
releases the TAP, removes the jail and renames the remaining records
into `run_dir/stopped/<session-id>`. Keep
this directory private and on the same filesystem. Its contents identify
the original PID, boot ID, process start time, cgroup and session purpose.
A missing run directory alone cannot prove termination.

The runner invokes `stopped/2` and records successful delivery by renaming
the stop marker. With no hook configured the runner acknowledges immediately.
If a hook raises, returns `:error` or returns `{:error, reason}`, the next
sweep can redeliver the same receipt. All workers must use the same hook
configuration. A crash after the host commits but before acknowledgement
can also repeat the hook. In the hook, use `cleanup_status/1` to obtain the
receipt and commit it with the accounting change in one idempotent
transaction. Recovery can lack the original start time and application ID.

Sweeps prune acknowledged records older than 24 hours. Unacknowledged
records have no automatic expiry. Schedule sweeps and monitor disk usage.
After pruning, an old handle returns `:unknown`. Keep the host's own ledger
for longer retention. Drain old workers before upgrading or rolling back.
Older versions cannot resume delivery from the stopped directory.

**Unresolved cleanup** requires inspection of the original host. A damaged,
legacy PID-only or unfinished launch record, a mismatched process identity
or an unreadable process leaves the outcome unknown. Keep the reservation,
disk and network assignment until the original monitor's exit is verified.
Avoid signalling a process based on a recorded PID alone.

With a prepared minimal guest and KVM, `make test-sandbox-recovery` starts
a separate BEAM worker, verifies a duplicate create is refused and halts
the worker. A recovery worker stops the guest and halts inside the hook.
A third worker verifies the receipt, completes delivery and checks that
the next sweep finds no work. The test uses the current host relay and
requires no TAP devices.
