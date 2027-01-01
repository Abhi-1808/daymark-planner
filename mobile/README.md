# Daymark for Android

The Flutter client opens your Daymark workspace in an embedded Android WebView. It shares the Tailwind web interface and your server's calendar, tasks, and study data. The browser interface provides System, Light, and Dark modes. Use the moon or sun button to switch modes.

## Run on Android

Install Flutter `3.50.1` (pinned in CI; compatible newer releases such as `3.50.3` have also built locally), JDK `21` (Temurin in CI; `build.gradle.kts` compiles Java/Kotlin to target `17`), and the Android SDK with pinned NDK **`28.2.13676358`**. Local clean builds may also auto-install `platforms;android-36`, `platforms;android-35`, and `cmake;3.22.1`.

Start a Daymark backend with a reachable HTTPS address and a workspace password. See [private phone access](../docs/setup.md#private-phone-access) for an example and HTTPS connector limitations (localhost-only desktop OAuth, Classic Outlook COM, and Bennett Playwright capture are disabled when `DAYMARK_ORIGIN` is HTTPS).

From this directory, run:

```bash
flutter pub get
flutter analyze --no-pub
flutter test --no-pub
flutter run
```

Enter the base HTTPS address on the connection screen. The server address is saved on the device. You can also set an initial address in the build:

```bash
flutter run --dart-define=DAYMARK_URL=https://planner.example.net
```

Use **Workspace options → Open in browser** for external account consent, file imports and downloads, or browser notifications. This opens the same workspace and may require a fresh sign-in in the browser.

## Build debug APKs

```bash
# CI debug APK command (single ARM64 ABI)
flutter build apk --debug --target-platform android-arm64 --no-pub

# Local x86_64 emulator debug APK
flutter build apk --debug --target-platform android-x64 --no-pub

# Default multi-ABI debug APK
flutter build apk --debug
```

## Qualification & release status

- **CI debug build:** `android-arm64`, using the CI-pinned Flutter toolchain and NDK `28.2.13676358`.
- **Local debug builds:** `android-arm64` and `android-x64` have been built locally; `android-x64` was used for API 37 emulator verification.
- **Emulator vs physical device:** application shell verified on `Medium_Phone_API_37.0` (`x86_64`, API 37) using the locally built `android-x64` debug APK; physical-device verification and live TalkBack speech remain **untested** ([#2](https://github.com/Abhi-1808/daymark-planner/issues/2)).
- **Release builds / signing:** no release signing config, R8/ProGuard shrinking, or ABI splits are configured in `mobile/android/app/build.gradle.kts`. Store/release distribution is tracked separately in [#39](https://github.com/Abhi-1808/daymark-planner/issues/39) and requires an agreed signing/key-management strategy, target ABIs, and physical-device release verification.
