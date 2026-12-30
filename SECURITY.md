# Security policy

Daymark is a single-user planner in active development. The default deployment is loopback-only. There is no generally supported stable or hosted release at present. The maintainer evaluates security reports against the current `main` branch and identifies affected commits or test builds case by case.

## Reporting a vulnerability

Please report suspected vulnerabilities privately. Do not open a public issue containing exploit steps, credentials, private calendar links, schedules or identifying information.

**[Report a vulnerability privately](https://github.com/Abhi-1808/daymark-planner/security/advisories/new)** — GitHub private vulnerability reporting is enabled (verified 2026-12-30 through the repository API and public Advisories page).

Sign in to GitHub, open the private report form and follow the [private reporting instructions](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately). GitHub sends the report privately to the repository maintainers. Use the advisory's private discussion to coordinate verification, fixes and disclosure.

If the report form is unavailable, request a secure contact method from [@Abhi-1808](https://github.com/Abhi-1808) without sharing details publicly. A dedicated fallback address has yet to be confirmed. Please do not send real workspace data. For a report, include:

- Affected commit, build, deployment type and operating system.
- Minimal reproduction using fictional records and test-only accounts.
- Expected and observed behavior, potential impact and any safe mitigation.
- Whether the issue involves account access, session handling, import/sync, local storage or another component.

The maintainer will triage severity, coordinate a fix and agree on a disclosure plan with the reporter when possible. There is no published response-time guarantee or bounty program. Test only systems and accounts you are authorized to access.

## Running Daymark safely

- Bind the server to loopback by default. Use the [private phone access guide](docs/setup.md#private-phone-access) for authenticated HTTPS access.
- Protect your local database, token key, account configuration, browser cache and backups. Provider tokens and saved subscription links are encrypted; workspace records are stored in SQLite.
- Revoke provider access directly at the provider after disconnecting if you no longer need it.
- Keep dependencies updated and use the [testing and audit instructions](docs/testing.md#dependency-auditing).

See [privacy](PRIVACY.md) and [architecture](docs/architecture.md#security-model) for data handling and implementation details.
