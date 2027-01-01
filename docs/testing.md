# Testing Daymark

This guide is for developers and testers working on Daymark locally. It covers
what to run, how to test without real accounts, and how to report a defect.

## Before you start

Install the developer requirements and the Chromium test browser:

```bash
python -m pip install --require-hashes -r requirements-dev.lock
python -m playwright install chromium
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
```

## Run the test suites

```bash
# Backend API, connector and release-safety tests
python -m unittest discover -s tests -p 'test_*.py' -v

# Frontend unit tests
npm --prefix frontend test

# Production build
npm --prefix frontend run build

# End-to-end browser smoke (desktop, tablet, mobile, onboarding, offline)
python tests/browser_smoke.py
```

All provider tests use fixtures and synthetic data, so they run without campus
or personal accounts.

## Mobile / Flutter client tests (`mobile/`)

CI runs the Android job on `ubuntu-latest` with Temurin JDK `21`, Flutter `3.50.1`, and pinned Android NDK `28.2.13676358` (`.github/workflows/checks.yml`):

```bash
cd mobile
flutter pub get
flutter analyze --no-pub
flutter test --no-pub

# CI target ABI (debug APK)
flutter build apk --debug --target-platform android-arm64 --no-pub

# x86_64 emulator ABI (debug APK)
flutter build apk --debug --target-platform android-x64 --no-pub
```

Widget tests use platform-interface fakes (`url_launcher_platform_interface` and `webview_flutter_platform_interface`) and do **not** verify native Android PlatformView accessibility, TalkBack speech, physical-device behavior, or release builds. See [mobile/README.md](../mobile/README.md) and [release status](release-status.md).

## Testing without a real account

1. Start Daymark and choose **Load sample data** in Calendar. The sample
   classes, tasks and exam are dated around today.
2. Exercise **Today**, the **Month/Week/Day** views, **Tasks**, **Study**,
   search (`Ctrl+K` / `⌘K`), duplicate review, and attendance.
3. Import a malformed ICS/CSV file and confirm existing records remain.
4. Import two consecutive timetable weeks and verify both remain visible
   (import reconciliation is week-scoped).
5. Restart Daymark and confirm your workspace and preferences persist.
6. Exercise offline viewing, reconnect, and protected sign-out.

## Testing with a real account (only when approved)

Use a consenting account and test one source at a time. Record the consent
outcome, imported count, last refresh, and whether a known change arrives after
a restart. Never paste credentials, session tokens, private calendar links, or
personal schedules into issues.

## Dependency auditing

Run the same dependency checks CI runs, against the locked versions:

```bash
# Python runtime dependencies (hash-locked)
python -m pip_audit -r requirements.lock --progress-spinner off
python -m pip_audit -r requirements-desktop.lock --progress-spinner off
python -m pip_audit -r requirements-dev.lock --progress-spinner off

# Frontend production and full dependency trees
npm --prefix frontend audit --audit-level=high
npm --prefix frontend audit
```

Regenerate the locks after editing their corresponding input files:

```bash
python -m piptools compile --generate-hashes --strip-extras --output-file requirements.lock requirements.txt
python -m piptools compile --generate-hashes --strip-extras --output-file requirements-desktop.lock requirements-desktop.txt
python -m piptools compile --allow-unsafe --generate-hashes --strip-extras --output-file requirements-dev.lock requirements-dev.txt
```

## Reporting a defect

Open an issue using the **Bug report** template and include:

- Daymark version or commit
- Operating system and browser/app version
- Connector or feature
- Steps to reproduce
- Expected vs actual behavior
- Whether it reproduces after restart and with the sample workspace
- A sanitized screenshot or error message (redact all private data)

## What is out of scope

- Provider restrictions (for example MyCamu blocking automated sign-in) —
  resolve through supported access paths only.
- Requests to bypass authentication or scrape accounts.
