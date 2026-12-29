# MyCamu (camu.in) architecture map

This document records everything discovered about the MyCamu web app from its
public front-end bundles served at `https://camu.in` (the `/v2` React app and
the legacy `/app/login` AngularJS app). It exists so the Daymark MyCamu
importer can target real endpoints instead of guessing.

Everything here is **read-only discovery of public client code**. No account
credentials were used, no endpoints were attacked, and no authorization was
bypassed.

---

## 1. Surfaces and hosts

| Surface               | URL                              | Stack                                                                              |
| --------------------- | -------------------------------- | ---------------------------------------------------------------------------------- |
| Legacy login / portal | `https://camu.in/app/login/`     | AngularJS (`login_combined.min.js`)                                                |
| Current app           | `https://camu.in/v2`             | React + webpack (`main.cbadc3b487.js`, lazy chunks `/v2/static/js/<id>.<hash>.js`) |
| API base              | `https://camu.in/...`            | same origin (`baseUrl = "/"`), REST JSON                                           |
| Camu Case bridge      | `https://camu.in/camu-case-api/` | `POST /sso/token`, `POST /sso/session`                                             |

---

## 2. Request authentication

- **v2 React app** sends on every API call:
  - `Authorization: Bearer <jwtToken>` (read from `localStorage.getItem('jwtToken')`)
  - `appVersion: v2`
  - `credentials: true` (cookies are also sent)
- **Legacy app** relies on cookies only after login.
- An axios-style client uses request/response interceptors; a 401 triggers
  session handling.
- `localStorage` keys seen: `jwtToken` (read), `mappedID`, `persist:v2`.

---

## 3. Endpoint resolution

`getApiEndpoint(key)` maps a symbolic key to a path. Relevant entries:

| Key                                         | Path                                         | Purpose                         |
| ------------------------------------------- | -------------------------------------------- | ------------------------------- |
| `STUDENTTIMETABLE_STUID`                    | `/StudentTimetable/{studId}`                 | Student timetable by student id |
| `SCHEDULE_GET_TT_WEEKLY_HOLISTIC_VIEW`      | `/schedule/get-tt-weekly-holistic-view`      | Weekly timetable grid           |
| `SCHEDULE_DOWNLOAD_TT_HOLISTIC_VIEW_REPORT` | `/schedule/download-tt-holistic-view-report` | Printable/report timetable      |
| `STUDENTTIMETABLE_REPORT`                   | `/StudentTimetable/report`                   | Student timetable report        |

The full key table is large (hundreds of entries) covering students, courses,
attendance, activities, health, scholarships, boarding, etc.

---

## 4. Login flow (legacy `/app/login`)

The form posts **client-encrypted** credentials, not plaintext:

```
GET  /app/login/  -> reads _gpival / SJCL key from page JS
POST /login.do    { name, pwd, head, dtype: "W" }   (values encrypted client-side)
```

On success the server **sets a session cookie** (no bearer JWT in this
response). The response `data` contains:

```
id, mappedID, InId, loginId, staffType, camuVr, progCrsPln,
mfaEmail, mfaSms, isNewLms, isShowExpiryModel, isDrcc, isCcAdm, pc
```

`processLoginSuccess` stores `localStorage["mappedID"] = data.id`,
persists user details under `localStorage["persist:v2"]`, then redirects:

- staff teaching + new LMS -> `lms`
- `camuVr === "NC"` -> `/v2`
- otherwise -> `index`

If MFA is enabled (`mfaEmail` / `mfaSms` / TOTP), login stops at a challenge:

```
POST /<otp send>            request OTP (email/sms/totp)
POST /verify-login-otp      { otp, staffId, InId, loginId }  -> final login data
```

So: **cookie session after `/login.do`; MFA is an extra challenge step.**

---

## 5. Auth / OTP endpoint keys (legacy)

```
LOGINDO            /login.do
MOBILELOGINDO      /login.do          (mobile basic-auth variant)
AUTH_TOKEN_LOGIN   /authenticate      (api-key style)
+ OTP send / verify-login-otp         (MFA challenge)
```

---

## 6. Timetable data

- There is **no public ICS/calendar export endpoint** in the client bundles.
- Timetable is JSON rows (per-day slots: course code, subject, start/end time,
  room/faculty, period), fetched with the student/term ids from the login
  session (`mappedID`, `InId`, `loginId`, `progCrsPln`).
- The v2 app calls these through a `timetableService` wrapper.
- Printable report endpoints: `SCHEDULE_DOWNLOAD_TT_HOLISTIC_VIEW_REPORT`,
  `STUDENTTIMETABLE_REPORT`.

---

## 7. Security observations (not exploited)

- Login credentials are **encrypted client-side** (SJCL) before POST.
- **MFA** (email/SMS/TOTP) blocks silent re-login.
- Two parallel auth mechanisms: cookie (legacy) and bearer `jwtToken` (v2).
- Internal, undocumented APIs; paths/keys change across releases.
- Several endpoints put a user id in the path (e.g. `/StudentTimetable/{studId}`,
  `/activities/getactivitylistbypersonid/{id}`, `/activities/getStudentDetailsById/{id}`).
  Whether they enforce per-user authorization is **unknown and was not tested**.
  Any suspected authorization gap should be reported privately to Camu/Bennett IT,
  not exploited.

---

## 8. Options for Daymark

| Option                | How                                                                     | Risk                   | Fit                                 |
| --------------------- | ----------------------------------------------------------------------- | ---------------------- | ----------------------------------- |
| A. File/link upload   | User exports ICS/CSV or drops a file                                    | none                   | safe fallback (shipped)             |
| F. Paste `jwtToken`   | User logs in in their browser, copies token; Daymark calls API on timer | token expires; fragile | best balance: no password, MFA-safe |
| B/E. Credential login | Replicate SJCL login, store creds encrypted, refresh on timer           | MFA, fragility, ToS    | fully automated, riskiest           |
| D. Headless browser   | Playwright logs in and scrapes                                          | very fragile, heavy    | last resort                         |

### Recommended path

- Start with **Option F** (paste `jwtToken`): no password stored, works with
  MFA, uses the real timetable API, simplest to build.
- Map the timetable JSON to `Record(kind="event", ...)` under `camu-feed`,
  replacing the snapshot on each successful sync like Bennett.
- Keep the existing file-upload / CSV path as the fallback.
- For full automation later, add Option B/E with encrypted credentials, an MFA
  prompt at connect, and session reuse until expiry.
