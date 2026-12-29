# MyCamu architecture map

**Current decision (29 December 2026)**

Daymark supports authorized timetable files and school Outlook calendars that the signed-in user can access. Direct MyCamu automatic sign-in and session refresh are disabled until the provider or institution confirms a supported integration. See the [integration decision](adr/0001-mycamu-timetable-sync.md) and [setup instructions](setup.md#bennett-lms-and-mycamu).

## Observed web application

Earlier read-only inspection of public front-end bundles at [camu.in](https://camu.in/) identified a legacy AngularJS application and a newer React application. The newer client communicates with same-origin JSON services. The legacy application uses browser sessions.

The public client code suggests multiple authentication paths and multi-factor authentication. The institution may use Microsoft single sign-on. The user's live Bennett sign-in reportedly displayed a restriction on automated browser access. A student-account API contract, authorization scope, and token renewal mechanism for third-party desktop apps remain unconfirmed.

The older findings describe client implementation details at a point in time. They do not establish permission to call internal APIs or their stability for Bennett's current tenant.

## Timetable data

Static client inspection identified weekly timetable views and printable timetable reports. The observed data includes lesson dates, start and end times, course information, room or faculty information, and period details. A report may be a useful authorized file-import source, but its format and availability to Bennett students require confirmation.

Importer fixtures in Daymark verify explicit timezone handling, lesson identity, and complete-window replacement. For a provider integration, confirm these fields and the response's date coverage with a documented contract or authorized sample before treating a response as a complete snapshot. A valid empty timetable requires clear evidence that the requested period contains no active lessons.

## Supported paths

| Path | Requirements and status |
| --- | --- |
| Authorized ICS/CSV import | Supported. The user chooses a file and reviews the merge or replacement before confirming. A local file configured through DAYMARK_CAMU_FILE may refresh while Daymark runs. |
| School Outlook calendar | Supported through an authorized Microsoft Graph account. The timetable must already appear in a calendar accessible to the student. Bennett's complete timetable publication remains unverified. |
| Institution-provided calendar subscription | Candidate. Bennett or Camu would need to provide a supported personal or section calendar feed with known refresh semantics. |
| Documented student-scoped API | Candidate. An institution-approved application registration, delegated authorization, and documented read-only timetable contract are needed. |

Camu publishes information about institutional REST API and authentication integration capabilities. These public descriptions do not identify a supported Bennett student timetable endpoint or specify all the access conditions. [Product technology](https://camudigitalcampus.com/product-technology/) · [Interfacing capabilities](https://camudigitalcampus.com/camu-interfacing-capabilities/)

## Integration verification

1. Ask Bennett IT whether the complete class timetable is already shared through Microsoft 365, a supported calendar subscription, or a documented Camu API.
2. Confirm supported authorization, timetable coverage, stable identifiers, time conventions, and cancellation behavior.
3. With a consenting account or institution-provided fixture, compare the current and next three weeks with the normal portal.
4. Verify a later schedule change and cancellation appear after Daymark restart and refresh.
5. Verify failed and incomplete responses preserve the earlier data, and revoked access requires reconnection.

The project keeps the ordinary portal sign-in and authorized import available while these integration details are unresolved.
