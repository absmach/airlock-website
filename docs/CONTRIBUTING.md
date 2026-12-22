# Contributing to Airlock

Read the [organization's contribution guide](https://github.com/absmach/.github/blob/main/CONTRIBUTING.md)
and [code of conduct](https://github.com/absmach/.github/blob/main/CODE_OF_CONDUCT.md).
For suspected vulnerabilities use [private reporting](SECURITY.md).
[Support](SUPPORT.md) covers non-sensitive bug reports.

## Prepare a change

Discuss significant design changes in an issue before implementing them.
Work on a topic branch and keep commits focused. The organization requests
a [Developer Certificate of Origin](https://developercertificate.org/)
sign-off on each contribution. Review the certificate and use
`git commit -s` only when you can make that certification yourself.
Identify the origin and license of any code, fixtures or assets you bring in.

## Run the local checks

Use a trusted Linux checkout. See [development and tests](README.md#development-and-tests)
for the CI toolchain and system packages. No provider credentials are needed.

```sh
mix local.hex --force
mix local.rebar --force
make deps
make format
make check
make audit-guest  # also requires npm and cargo-audit
```

The package check compares the unpacked archive with tracked files. Stage new
files that belong in the package and update the package allowlist in
`mix.exs` and the inventory in `scripts/package/files.sh` together.
Inspect the staged diff and keep secrets, local paths and generated files
out of commits.

## Review checklist

- Include a regression test for behavior changes. For provider changes,
  extend the [provider contract](docs/providers.md) or the relevant fixture.
  Cover interruption and stale ownership where applicable.
- Explain changes to public functions, configuration, migration, recovery
  and compatibility in [the changelog](CHANGELOG.md). For guest changes
  check [protocol compatibility](docs/guest-protocol.md).
- Describe how credentials, resource limits and isolation are affected.
  Exercise refusals with synthetic inputs. Avoid posting raw test logs.
- List the exact checks run, exclusions and any infrastructure needed to
  qualify the change. Live suites can create billable resources or change
  host networking. Use designated disposable infrastructure with permission,
  cleanup verification and spending limits.

The [maintainer guide](MAINTAINING.md) separates review, packaging and
publication decisions.
