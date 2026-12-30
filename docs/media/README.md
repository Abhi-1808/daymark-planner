# Documentation media

The visual system uses Daymark's existing calendar-check mark from [daymark.svg](../../frontend/public/daymark.svg), its cobalt and pale-blue palette, and a navy/neutral contrast. The banner, architecture, refresh flow and roadmap are original vector artwork. Text alternatives in the [README](../../README.md) carry the information in the diagrams. The hero calendar motif is an illustration.

## Application captures

Captured 2026-12-30 from main commit `3ebf5fd7cf23da39181bc8883f7abd41ee5aa00f` with the production frontend build. The [capture script](capture.py) uses the existing smoke-test server helper to create a temporary SQLite database with scheduled sync disabled, no provider credentials, fresh Chromium contexts and Daymark's built-in [demo records](../../backend/demo.py). Seven additional fictional class events make the week view representative. The script asserts that records come only from the sample/manual sources, the display name is Student, and no accounts are connected before capture. Later changes are generated through the actual planning interface using fictional topics. No real account was accessed.

| Media | Source and scope |
| --- | --- |
| [Today light](today-light.webp), [Today dark](today-dark.webp) | Chromium 1440 × 900, real dashboard. |
| [Calendar light](calendar-light.webp), [Calendar dark](calendar-dark.webp) | Chromium 1440 × 900, actual week view. |
| [Assignments](assignments-light.webp), [Exam prep](exam-light.webp), [Attendance](attendance-dark.webp) | Actual Tasks and Study pages. Empty bottom space is cropped; no interface elements are reconstructed. |
| [Study planner](study-light.webp) | Actual free-slot, workload and task selection interface. |
| [Study workflow](study-workflow.gif), [Exam workflow](exam-workflow.gif) | Sequential Chromium screenshots of successful selection, preview and confirmation. 1,000 px wide, reduced palette, finite playback. |
| [Mobile light](mobile-light.webp), [Mobile dark](mobile-dark.webp) | Chromium touch-enabled viewport 390 × 844. Responsive web interface, simulated mobile viewport. |
| [Android connection](android-connection.webp) | Actual debug APK from [main CI run 52603472217](https://github.com/Abhi-1808/daymark-planner/actions/runs/52603472217), Android API 37 emulator, no URL or account entered. Launch required `adb install --abi arm64-v8a` on the x86_64 emulator with ARM translation after the default installation could not find `libflutter.so`. Resized from 1080 × 2400. Only the connection screen was verified; HTTPS WebView integration and physical devices remain unverified. |

The stills are optimized WebP. GIFs are optional behind expandable sections and have accompanying static explanations. Screenshot dates, subjects, attendance and estimates are demonstration values.

## Reproduce the web capture

From the repository root, after [installing developer requirements and building the frontend](../testing.md), install Pillow into the documentation environment and run:

```bash
python -m pip install Pillow
python docs/media/capture.py
```

The capture protocol uses a disposable database and never reads the regular workspace. Review all outputs before committing. For Android, download the main-branch CI debug artifact, install it in an isolated emulator and launch the app with no server address stored. Use `adb shell screencap -p` to capture the connection screen and optimize it as WebP. Label actual native and responsive-browser captures separately.

Do not include real schedules, emails, account identifiers, browser chrome with private tabs, credentials or bearer links in documentation media.
