# Getting help with Airlock

For a security concern, use [private reporting](SECURITY.md). Keep suspected
vulnerabilities out of the public issue tracker.

For setup help, start with the [local examples](README.md#try-the-library-locally),
[configuration guide](docs/configuration.md) and [provider matrix](docs/provider-matrix.md).
The [standalone service preview](server/README.md) runs with Atom and Fly
Machines. Embedded applications can also run the gateway and egress
listeners without the session runner.

For ordinary bugs or design questions, search [Airlock issues](https://github.com/absmach/airlock/issues)
and open a new issue if needed. Include the following information.

- The commit or version, OS, Elixir and OTP versions, provider and guest version
- A minimal example using invented data, expected behavior and actual behavior
- Which local checks passed and which checks need a specific deployment

Remove credentials, account names, provider resource IDs, private hostnames,
workspace content, request bodies and customer data before posting.
An operator experiencing a production incident should use their own incident
response process. This project has no published response-time guarantee.
