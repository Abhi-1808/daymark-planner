import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../frontend/src/api.js'
import { providerBadge, syncOutcome } from '../frontend/src/diagnostics.js'

test('non-auth error_kind values never render "Sign-in issue"', () => {
  const cases = [
    ['rate_limit', 'Rate limited', 'amber'],
    ['unavailable', 'Temporarily unavailable', 'rose'],
    ['invalid_response', 'Unexpected response', 'rose'],
    ['desktop_closed', 'Outlook not open', 'amber'],
    ['desktop_unavailable', 'Unavailable here', 'amber'],
    ['canceled', 'Sign-in canceled', 'amber'],
    ['unknown', 'Sync error', 'rose'],
    ['unrecognized_future_kind', 'Sync error', 'rose'],
    [undefined, 'Sync error', 'rose'],
    [null, 'Sync error', 'rose'],
  ]
  for (const [errorKind, expectedLabel, expectedColor] of cases) {
    const [label, color, err] = providerBadge('google', {
      connected: true,
      available: true,
      sync_state: 'error',
      error: 'Something failed with invalid_grant text',
      error_kind: errorKind,
    })
    assert.equal(label, expectedLabel, `error_kind=${errorKind}`)
    assert.equal(color, expectedColor, `error_kind=${errorKind}`)
    assert.notEqual(label.toLowerCase(), 'sign-in issue')
    assert.equal(err, 'Something failed with invalid_grant text')
  }
})

test('genuine auth failures render "Sign in again"', () => {
  assert.deepEqual(
    providerBadge('google', {
      connected: true,
      available: true,
      sync_state: 'needs_sign_in',
      error: 'Reconnect Google.',
      error_kind: 'auth',
    }),
    ['Sign in again', 'amber', 'Reconnect Google.'],
  )
  assert.deepEqual(
    providerBadge('microsoft', {
      connected: true,
      available: true,
      sync_state: 'error',
      error: 'Reconnect Microsoft.',
      error_kind: 'auth',
    }),
    ['Sign in again', 'amber', 'Reconnect Microsoft.'],
  )
})

test('MyCamu unavailable suppresses sync error badge cleanly', () => {
  assert.deepEqual(
    providerBadge('camu', {
      connected: true,
      available: false,
      sync_state: 'error',
      error: 'Disabled.',
      error_kind: 'unknown',
    }),
    ['Sync unavailable', 'amber', ''],
  )
  assert.deepEqual(
    providerBadge('camu', {
      connected: false,
      available: false,
      sync_state: 'idle',
    }),
    ['File import available', 'amber', ''],
  )
})

test('syncOutcome returns explicit kinds and reports "up to date" only for success', () => {
  assert.deepEqual(syncOutcome('Google Calendar and Tasks', { sync_state: 'success' }), {
    kind: 'success',
    status: 'Google Calendar and Tasks is up to date.',
  })
  assert.deepEqual(syncOutcome('Google Calendar and Tasks', { sync_state: 'running' }), {
    kind: 'running',
    status: 'Google Calendar and Tasks refresh is still running.',
  })
  assert.deepEqual(syncOutcome('Google Calendar and Tasks', { sync_state: 'idle' }), {
    kind: 'incomplete',
    status: 'Google Calendar and Tasks refresh did not complete. Showing your last saved schedule.',
  })
  assert.deepEqual(
    syncOutcome('Microsoft Outlook', {
      sync_state: 'error',
      error: 'Daymark could not connect to Classic Outlook.',
      error_kind: 'desktop_unavailable',
    }),
    { kind: 'error', error: 'Daymark could not connect to Classic Outlook.' },
  )
  assert.deepEqual(
    syncOutcome('Google Calendar and Tasks', {
      sync_state: 'needs_sign_in',
      error: 'Reconnect Google.',
      error_kind: 'auth',
    }),
    { kind: 'error', error: 'Reconnect Google.' },
  )
})

test('providerBadge renders accurate Bennett connected-account diagnostics across states', () => {
  const expected = [
    ['needs_sign_in', 'auth', 'Bennett rejected the calendar subscription.', 'Sign in again', 'amber'],
    ['error', 'rate_limit', 'Provider rate limit reached.', 'Rate limited', 'amber'],
    ['error', 'unavailable', 'Could not reach Bennett.', 'Temporarily unavailable', 'rose'],
    ['error', 'invalid_response', 'Bennett returned an invalid calendar.', 'Unexpected response', 'rose'],
  ]
  for (const [syncState, errorKind, errorText, label, color] of expected) {
    assert.deepEqual(
      providerBadge('bennett', {
        connected: true, available: true, configured: true,
        sync_state: syncState, error_kind: errorKind, error: errorText,
      }),
      [label, color, errorText],
      `${syncState}/${errorKind}`,
    )
  }
  assert.deepEqual(
    providerBadge('bennett', {
      connected: true, available: true, configured: true,
      synced: '2027-01-02T01:00:00+00:00', sync_state: 'success',
      error_kind: null, error: null,
    }),
    ['Connected', 'teal', ''],
  )
})

test('api attaches X-Daymark-Error-Kind compatibly without altering status or message', async () => {
  const originalFetch = globalThis.fetch
  try {
    globalThis.fetch = async () => new Response(
      JSON.stringify({ detail: 'Daymark could not connect to Classic Outlook.' }),
      {
        status: 409,
        headers: {
          'Content-Type': 'application/json',
          'X-Daymark-Error-Kind': 'desktop_unavailable',
        },
      },
    )
    await assert.rejects(
      () => api('/api/outlook/mail'),
      err => {
        assert.equal(err.message, 'Daymark could not connect to Classic Outlook.')
        assert.equal(err.status, 409)
        assert.equal(err.errorKind, 'desktop_unavailable')
        return true
      },
    )

    globalThis.fetch = async () => new Response(
      JSON.stringify({ detail: 'Classic Outlook error.' }),
      { status: 409, headers: { 'Content-Type': 'application/json' } },
    )
    await assert.rejects(
      () => api('/api/outlook/mail'),
      err => {
        assert.equal(err.message, 'Classic Outlook error.')
        assert.equal(err.status, 409)
        assert.equal(err.errorKind, null)
        return true
      },
    )
  } finally {
    globalThis.fetch = originalFetch
  }
})
