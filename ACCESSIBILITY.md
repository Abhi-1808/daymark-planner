# Accessibility

Daymark aims to make academic planning understandable and operable for students with diverse access needs. Accessibility is an ongoing engineering and research concern.

## Current interface

The web application provides a responsive layout, system/light/dark color modes, text labels for navigation and many controls, semantic buttons and forms, keyboard search (Ctrl+K / Command+K), and review dialogs for imports and planning. The Android companion embeds the web experience. These are implementation observations, not the results of a conformance assessment.

The [README](README.md) includes descriptions of screenshots and diagrams. Motion demonstrations are optional and accompanied by static information.

## Assessment status

Daymark has not completed a comprehensive accessibility assessment. No WCAG conformance level, assistive-technology compatibility or legal compliance is claimed. Browser smoke tests exercise several sizes and workflows but do not constitute an accessibility audit.

For future review, use [WCAG 2.2](https://www.w3.org/TR/WCAG22/) as an evaluation reference and test:

- Keyboard navigation, visible focus, dialog focus management and escape behavior.
- Accessible names, reading order and state announcements with screen readers.
- Text and non-text contrast in both themes, use of color, zoom and reflow.
- Touch targets, reduced motion, error recovery and Android WebView behavior.
- Calendar grid and time-block interactions, including equivalent information outside visual layouts.

Record the version, device, browser, assistive technology, steps and outcome. Publish results with the scope and limitations of the assessment.

## Feedback

Use the [bug report](https://github.com/Abhi-1808/daymark-planner/issues/new/choose) with the affected workflow, environment and barrier. Include the expected accessible interaction. Providing assistive-technology details is optional. Use synthetic data and omit personal schedules or private information.

See [contributing](CONTRIBUTING.md) and [testing](docs/testing.md).
