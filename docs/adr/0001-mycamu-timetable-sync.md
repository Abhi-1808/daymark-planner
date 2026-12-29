# ADR 0001 · MyCamu timetable sync

**Status** Updated, 29 December 2026. Direct MyCamu session refresh is disabled. This decision replaces the earlier experimental browser-session approach.

## Context

Daymark is a single-user local planner. Students can open MyCamu from onboarding, sign in at the school's own portal, and upload an authorized CSV or ICS timetable. An installation can follow a local timetable file through `DAYMARK_CAMU_FILE`. The source file must be updated by the student or institution before a scheduled file refresh can bring in changes.

Camu documents institutional integration capabilities, including REST APIs and OAuth 2.0. Bennett's provision of an approved, student-scoped timetable API or feed remains unverified. The public client implementation is an insufficient basis for a stable authorization or data contract. See [MyCamu architecture map](../camu-architecture.md), [Camu product technology](https://camudigitalcampus.com/product-technology/), and [Camu interfacing capabilities](https://camudigitalcampus.com/camu-interfacing-capabilities/).

The experimental browser session and direct login flows are disabled because a supported third-party handoff was not established. Current provider tests are synthetic. The previously reported live restriction on automated portal sign-in has not been independently reproduced against a live student account in these tests.

## Decision

Retain authorized file import with review and optional local-file refresh. Offer school Outlook sign-in as an additional supported path. If the student's Microsoft account has access to the timetable calendar, Daymark can refresh its events through Microsoft Graph. Availability and completeness of Bennett's timetable in Outlook require confirmation. Request shared calendar access when the institution makes that source available.

For a direct integration, obtain an institution-approved calendar subscription or documented student-scoped timetable API. The release maintainer supplies any approved application registration. The user signs in with the provider and consents to read-only access. Keep the actual authentication flow within the provider's supported mechanism.

The existing Bennett LMS integration uses the user's Moodle-generated calendar subscription link, stored encrypted and refreshed on the normal sync schedule.

## Conditions for automatic MyCamu refresh

- Confirm the approved feed or API contract, student-bound authorization, term boundaries and supported renewal flow. Obtain an authorized timetable sample covering changes and cancellations.
- Map the course code, subject, start, end, and room to Daymark events. Confirm timezone conventions and stable lesson identifiers.
- Match replacement to confirmed coverage. A weekly response can update only its verified week. A complete snapshot can replace the source when validated. Retain previous data when a response fails or appears incomplete.
- Verify initial import, repeat refresh, cancellation and rescheduling, retention of other weeks, term and timezone boundaries, revocation, restart and recovery with a consenting account.
- Retain the authorized-file path for students without a supported automatic source.

See the [setup guide](../setup.md#bennett-lms-and-mycamu).
