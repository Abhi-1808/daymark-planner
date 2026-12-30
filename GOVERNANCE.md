# Project governance

Daymark is maintained by [@Abhi-1808](https://github.com/Abhi-1808). It is publicly visible for review and collaboration. Original code and assets remain subject to the [existing copyright and permissions](COPYRIGHT.md).

## Roles and decisions

| Role | Responsibilities |
| --- | --- |
| Maintainer / CODEOWNER | Sets project direction, reviews contributions, decides merge and release scope, oversees security and community concerns. |
| Contributors | Propose focused changes, substantiate claims, test with synthetic data, and respond to review. |
| Research reviewers | Review evidence, sources, reproducibility and the distinction between implementation, experiments and proposals. |
| Testers | Report reproducible defects, environments and limitations without publishing private information. |

Contributors do not receive direct write access by default. The maintainer makes final merge decisions after reviewing pull requests against `main`. Substantial architectural changes should be discussed in an issue and documented through an architecture decision record where appropriate. GitHub discussions in issues and PRs form the public record for routine decisions. Confidential security and conduct matters use the respective reporting processes.

## Release and research integrity

Release readiness follows the [release tracker](docs/release-status.md), including live-provider verification, packaging and physical-device checks where advertised. Roadmap items are directions and verification gates; they do not constitute release dates or availability guarantees.

Research claims should link to evidence, source or tests and identify their verification status. Proposed ideas require evaluation before being described as implemented or effective. See the [research hub](docs/research/README.md) and its [evidence and status vocabulary](docs/research/RESEARCH-METHODOLOGY.md#status-vocabulary).

Licensing changes, public release decisions and changes to maintainer authority require the maintainer's explicit decision. See [contributing](CONTRIBUTING.md), [code of conduct](CODE_OF_CONDUCT.md) and [security](SECURITY.md).
