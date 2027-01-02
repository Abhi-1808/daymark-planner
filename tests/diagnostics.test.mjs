import assert from 'node:assert/strict'
import test from 'node:test'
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
