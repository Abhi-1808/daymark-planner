// Pure status & error-classification helpers for Connected Accounts diagnostics.
// Uses structured backend fields (sync_state, error_kind) only — never infers
// authentication failures from free-form error text.

const ERROR_BADGES = {
  auth: ['Sign in again', 'amber'],
  rate_limit: ['Rate limited', 'amber'],
  unavailable: ['Temporarily unavailable', 'rose'],
  invalid_response: ['Unexpected response', 'rose'],
  desktop_closed: ['Outlook not open', 'amber'],
  desktop_unavailable: ['Unavailable here', 'amber'],
  canceled: ['Sign-in canceled', 'amber'],
  unknown: ['Sync error', 'rose'],
}

export function providerBadge(provider, state = {}) {
  const needsBennettLink = provider === 'bennett' && !state.configured
  const canUploadCamu = provider === 'camu' && !state.available
  const camuSyncUnavailable = provider === 'camu' && !state.available
  const importing = state.state === 'importing' || state.sync_state === 'running'
  const needsSignIn = !camuSyncUnavailable && (state.sync_state === 'needs_sign_in' || state.error_kind === 'auth')
  const providerError = camuSyncUnavailable ? '' : state.error || (state.sync_state === 'error' ? state.sync_error : '')

  if (needsSignIn) return ['Sign in again', 'amber', providerError]
  if (providerError) {
    const kind = typeof state.error_kind === 'string' && Object.hasOwn(ERROR_BADGES, state.error_kind)
      ? state.error_kind
      : 'unknown'
    const [label, color] = ERROR_BADGES[kind]
    return [label, color, providerError]
  }
  if (camuSyncUnavailable) return [state.connected ? 'Sync unavailable' : 'File import available', 'amber', '']
  if (importing) return ['Importing', 'blue', '']
  if (state.synced) return ['Connected', 'teal', '']
  if (state.browser) return ['Sign-in available', 'blue', '']
  if (needsBennettLink) return ['Export link needed', 'blue', '']
  if (canUploadCamu) return ['File import available', 'blue', '']
  if (state.available) return ['Ready to connect', 'blue', '']
  return ['Setup needed', 'blue', '']
}

export function syncOutcome(name, res = {}) {
  const message = res.error || res.sync_error || ''
  if (res.sync_state === 'running') {
    return { kind: 'running', status: `${name} refresh is still running.` }
  }
  if (res.sync_state === 'needs_sign_in' || res.error_kind === 'auth') {
    return { kind: 'error', error: message || `${name} requires signing in again.` }
  }
  if (res.sync_state === 'error' || res.error) {
    return { kind: 'error', error: message || `${name} could not refresh. Your previous data is still available.` }
  }
  if (res.sync_state === 'success') {
    return { kind: 'success', status: `${name} is up to date.` }
  }
  return { kind: 'incomplete', status: `${name} refresh did not complete. Showing your last saved schedule.` }
}
