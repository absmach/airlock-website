# Airlock security

## Report a suspected vulnerability privately

Please keep suspected vulnerabilities out of public issues, discussions,
pull requests and CI logs. This includes sandbox escapes, cross-session
access, exposed credentials and incorrect authorization or cleanup.

1. Open [Airlock security advisories](https://github.com/absmach/airlock/security/advisories).
   If **Report a vulnerability** is available, use that private form.
2. If the form is unavailable, contact a maintainer through an existing
   private channel. Otherwise, use the [organization's published contact](https://github.com/absmach/.github/blob/main/CONTRIBUTING.md)
   at [info@abstractmachines.fr](mailto:info@abstractmachines.fr) with the
   subject **Airlock private security contact request**. Ask for a secure
   reporting channel and include only a way to reach you. This is a general
   contact address. Wait for a confirmed private channel before sharing details.

In the private report, include the affected revision, provider, configuration
assumptions, expected boundary, observed impact and a minimal reproduction
using synthetic data. Report only on infrastructure you control or have
permission to test. Omit real tokens, keys, prompts, workspace archives,
customer identifiers and unredacted logs. If a credential was exposed,
revoke it through its issuer and inform your deployment operator.

## Versions and scope

Airlock is preparing its first public library release. No supported release
series or backport schedule has been announced. Report issues in any version
and identify the exact revision. Include the guest protocol, image digest
and runtime versions when relevant.

The [provider matrix](docs/provider-matrix.md) describes the checks performed
for each execution environment. Host, RemoteStub and Agent.Local execute
local processes and are for trusted development or testing only. Follow
the [architecture and threat model](docs/ARCHITECTURE.md) before deploying
a provider. A working example or passing local test does not qualify an
infrastructure configuration for untrusted workloads.
