# Contributing to Daymark

The maintainer is [@Abhi-1808](https://github.com/Abhi-1808). Students, engineers and researchers are welcome to suggest changes, report reproducible defects and review evidence.

## Choose a contribution

- Report a defect or propose an improvement through the [issue templates](https://github.com/Abhi-1808/daymark-planner/issues/new/choose).
- Check the [release status](docs/release-status.md) and existing issues before substantial work. Discuss proposed changes with the maintainer.
- Report suspected vulnerabilities through [GitHub's private report form](https://github.com/Abhi-1808/daymark-planner/security/advisories/new) and follow the [security policy](SECURITY.md). See [accessibility](ACCESSIBILITY.md) for accessibility feedback.

## Develop locally

Follow the [local setup](README.md#try-daymark) and [testing guide](docs/testing.md). Install the hash-locked developer requirements and Chromium. Use **Load sample data** or an isolated synthetic fixture for testing. Keep local configuration, private calendar links, account credentials and real student records outside commits and issue attachments.

Run the relevant checks before requesting review:

```bash
python -m unittest discover -s tests -p 'test_*.py'
npm --prefix frontend test
npm --prefix frontend run build
python tests/browser_smoke.py
```

Document exact commands, results and known limitations. For docs, inspect the rendered Markdown in both themes, check links and describe the source of any screenshot or technical claim. For research, distinguish existing implementation, empirical observations and proposals. Follow the [research methodology](docs/research/RESEARCH-METHODOLOGY.md) and link claims to the [architecture](docs/architecture.md), [research-to-features matrix](docs/research/RESEARCH-TO-FEATURES.md) or [research hub](docs/research/README.md).

## Submit a pull request

1. Make focused changes on a separate branch or authorized fork.
2. Open a pull request against `main`; use a draft if work or review is pending.
3. Explain what changed, why, verification results, and limitations. Link related issues and include synthetic screenshots for interface changes.
4. Respond to review and wait for the maintainer's merge decision. Direct pushes, force pushes and deletion of `main` are prohibited.

Contribute only material you have permission to submit. The project is publicly visible with reserved copyright, as described in [Copyright and permissions](COPYRIGHT.md). Follow the [code of conduct](CODE_OF_CONDUCT.md), [privacy notice](PRIVACY.md) and [governance](GOVERNANCE.md).
