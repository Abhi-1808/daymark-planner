export async function api(path, { method = 'GET', payload, file, signal } = {}) {
  const response = await fetch(path, {
    method, credentials: 'same-origin', signal,
    body: file || (payload === undefined ? undefined : JSON.stringify(payload)),
    headers: payload === undefined ? undefined : { 'Content-Type': 'application/json' },
  })
  const result = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error(result?.detail || `Daymark returned HTTP ${response.status}.`)
    error.status = response.status
    error.errorKind = response.headers?.get('X-Daymark-Error-Kind') || null
    throw error
  }
  return result
}

function cache(mode, action) {
  if (!globalThis.indexedDB) return Promise.resolve(null)
  return new Promise(resolve => {
    const open = indexedDB.open('daymark-view', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('workspace')
    open.onerror = () => resolve(null)
    open.onblocked = () => resolve(null)
    open.onsuccess = () => {
      const database = open.result
      const transaction = database.transaction('workspace', mode)
      const request = action(transaction.objectStore('workspace'))
      transaction.oncomplete = () => { database.close(); resolve(request.result ?? null) }
      transaction.onabort = () => { database.close(); resolve(null) }
    }
  })
}
export const clearCache = () => cache('readwrite', store => store.delete('snapshot'))

const protectionKey = 'daymark-protected-workspace'
let protectedWorkspace = false

export function isProtectedCache() {
  try {
    const setting = localStorage.getItem(protectionKey)
    return setting === null ? protectedWorkspace : setting === 'yes'
  } catch { return protectedWorkspace }
}

function setProtection(value) {
  protectedWorkspace = value
  // Remember only whether offline access is locked, never workspace data.
  try { localStorage.setItem(protectionKey, value ? 'yes' : 'no') } catch { /* storage is optional */ }
}

export function protectCache() {
  setProtection(true)
  return clearCache()
}

export function allowCache() {
  setProtection(false)
}

export async function readCache() {
  if (isProtectedCache()) return null
  const cached = await cache('readonly', store => store.get('snapshot'))
  // Clear snapshots from prior versions that cached a password-protected workspace.
  if (cached?.workspace?.protected) {
    await protectCache()
    return null
  }
  return isProtectedCache() ? null : cached
}

export function writeCache(workspace) {
  if (workspace.protected) return protectCache()
  if (isProtectedCache()) return Promise.resolve(null)
  // A later protected response can arrive before this IndexedDB transaction starts.
  return cache('readwrite', store => isProtectedCache() ? store.delete('snapshot') : store.put({ workspace, saved: Date.now() }, 'snapshot'))
}
