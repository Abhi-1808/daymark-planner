import { useEffect, useRef, useState } from 'react'
import { ArrowRight, ArrowUpRight, CalendarDays, CheckCircle2, LoaderCircle, RefreshCw, Upload } from 'lucide-react'
import googleLogo from './assets/google-g.png'
import { ErrorText, Field } from './ui.jsx'

const accountNames = { google: 'Google', microsoft: 'Microsoft' }

export function importSummary(totals = {}) {
  const labels = { event: 'event', task: 'task', course: 'subject', attendance: 'attendance entry' }
  const items = Object.entries(labels).filter(([kind]) => totals[kind]).map(([kind, label]) =>
    `${totals[kind]} ${totals[kind] === 1 ? label : kind === 'attendance' ? 'attendance entries' : `${label}s`}`)
  return items.length ? `${new Intl.ListFormat('en').format(items)} imported.` : '0 events and 0 tasks imported.'
}

export function FileImportForm({ request, run, canEdit, busy, action, defaultSource, options, sourceLabel,
  fileLabel, autoFocus = false, description, onImport, children }) {
  const [source, setSource] = useState(defaultSource)
  const [file, setFile] = useState(null)
  const [mode, setMode] = useState('merge')
  const [preview, setPreview] = useState(null)
  const [fileKey, setFileKey] = useState(0)
  const disabled = !canEdit || !!busy

  function chooseFile(next) {
    setPreview(null)
    setFile(next)
  }

  async function importFile(confirm = false) {
    if (!file || disabled || (confirm && !preview)) return
    await run(action, async () => {
      const format = file.name.split('.').pop().toLowerCase()
      if (!['csv', 'ics'].includes(format)) throw new Error('Choose an ICS or CSV timetable file.')
      const query = new URLSearchParams({ format, mode })
      if (confirm) query.set('revision', preview.revision)
      else query.set('preview', 'true')
      try {
        const result = await request(`/api/import/${source}?${query}`, { method: 'POST', file })
        if (!confirm) {
          if (!result.preview || !result.revision) throw new Error('Daymark could not review this import. Try again.')
          setPreview(result)
          return
        }
        setPreview(null)
        setFile(null)
        setFileKey(current => current + 1)
        onImport(result, file.name)
      } catch (error) {
        setPreview(null)
        if (confirm && error.status === 409) throw new Error('The workspace changed. Review the file again before importing.')
        throw error
      }
    })
  }

  return <form className="stack" onSubmit={event => { event.preventDefault(); void importFile() }}
    onDragOver={event => event.preventDefault()}
    onDrop={event => { event.preventDefault(); if (!disabled) chooseFile(event.dataTransfer.files[0] || null) }}>
    {description && <p className="small muted">{description}</p>}
    <Field label={sourceLabel}><select disabled={disabled} value={source} onChange={event => { setSource(event.target.value); setPreview(null) }}>
      {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select></Field>
    <Field label={fileLabel}><input key={fileKey} type="file" accept=".ics,.csv,text/calendar,text/csv" disabled={disabled}
      autoFocus={autoFocus && fileKey === 0} onChange={event => chooseFile(event.target.files[0] || null)} /></Field>
    {file && <p className="small muted">Selected file: {file.name}</p>}
    <Field label="Import mode"><select value={mode} disabled={disabled} onChange={event => { setMode(event.target.value); setPreview(null) }}>
      <option value="merge">Merge with existing data</option>
      <option value="replace">Replace imported source</option>
    </select></Field>
    <p className="small muted">{mode === 'merge' ? 'Merge adds or updates matching records and keeps other records.' : 'Replace removes records previously imported from this source that are missing from this file.'}</p>
    <div className="inline wrap">
      <button className="button secondary fit" disabled={disabled || !file}><Upload size={16} aria-hidden="true" /> {busy === action ? 'Working…' : 'Review import'}</button>
      {children}
    </div>
    {preview && <div className="import-preview stack" aria-live="polite">
      <strong>Import review</strong>
      <p>{preview.count} records in the file.</p>
      <dl className="import-preview-counts">
        <div><dt>New</dt><dd>{preview.imported}</dd></div>
        <div><dt>Updated</dt><dd>{preview.updated}</dd></div>
        <div><dt>Unchanged</dt><dd>{preview.unchanged}</dd></div>
        <div className={preview.removed ? 'danger-text' : undefined}><dt>Removed</dt><dd>{preview.removed}</dd></div>
      </dl>
      {preview.removed > 0 && <p className="small danger-text">Confirming will remove {preview.removed} existing {preview.removed === 1 ? 'record' : 'records'} from this source.</p>}
      <div className="inline wrap">
        <button className="button primary fit" type="button" disabled={disabled} onClick={() => importFile(true)}>Confirm import</button>
        <button type="button" className="text-button" disabled={disabled} onClick={() => setPreview(null)}>Cancel review</button>
      </div>
    </div>}
  </form>
}

export function ClassicOutlookConnect({ connection, request, canEdit, busy, run, onImport, error }) {
  const [account, setAccount] = useState('')
  if (!connection?.desktop?.supported) return null
  return <div className="stack">
    <strong>Use Classic Outlook on this computer</strong>
    <p className="small muted">If your university requires administrator approval for online sign-in, you can import calendar and local tasks from your open Classic Outlook profile. Outlook's permissions still apply.</p>
    {!connection.desktop.installed ? <div className="stack">
      <p className="small muted">Classic Outlook is not registered on this computer. New Outlook does not support this connector.</p>
      <a className="button secondary fit" href="https://support.microsoft.com/en-us/outlook/install-or-reinstall-classic-outlook-on-a-windows-pc"
        target="_blank" rel="noopener noreferrer">Install Classic Outlook <ArrowUpRight size={16} aria-hidden="true" /></a>
    </div> : <>
      <button className="button secondary fit" type="button" disabled={!canEdit || !!busy} onClick={() => run('classic-outlook', async () => {
        const result = await request('/api/connections/microsoft/desktop', { method: 'POST', payload: { account: account.trim() } })
        onImport?.(result.totals)
      })}>{busy === 'classic-outlook' ? 'Importing from Outlook…' : connection.mode === 'desktop' ? 'Reconnect Classic Outlook' : 'Connect Classic Outlook'}</button>
      <details><summary>Choose a Bennett account if several are open</summary>
        <Field label="Bennett email address"><input type="email" value={account} onChange={event => setAccount(event.target.value)} autoComplete="off" /></Field>
      </details>
    </>}
    <ErrorText error={error} />
  </div>
}

function ImportStatus({ connection }) {
  return <div className="import-feedback" role="status">
    {connection?.state === 'importing' && <p className="status-text"><LoaderCircle className="import-spinner" size={16} aria-hidden="true" /> Importing your schedule…</p>}
    {connection?.state === 'ready' && <p className="status-text"><CheckCircle2 size={16} aria-hidden="true" /> {importSummary(connection.totals)}</p>}
    <ErrorText error={connection?.error} />
    {connection?.notice && <p className="small muted">{connection.notice}</p>}
  </div>
}

export function SchoolTimetable({ microsoft, canEdit, busy, onConnect, onSync, showHeading = true, error }) {
  const connected = !!microsoft?.connected
  const access = microsoft?.access
  const needsSignIn = microsoft?.sync_state === 'needs_sign_in'
  const missingAccess = !access || access.calendar === false || (microsoft?.shared_calendars && access.shared === false)
  const reconnect = connected && (needsSignIn || missingAccess)
  const importing = connected && (microsoft?.state === 'importing' || microsoft?.sync_state === 'running') && !needsSignIn
  const canRefresh = connected && !reconnect
  return <div className="school-timetable stack">
    {showHeading && <h3>MyCamu timetable</h3>}
    <p className="small muted">Use your Bennett Microsoft account to import Outlook calendars automatically. If Bennett publishes or shares your timetable there, those classes will appear in Daymark too.</p>
    {connected && <div className="small muted" role="status">
      {needsSignIn ? 'Sign in with Microsoft again to resume calendar updates.'
        : !access ? 'Reconnect Microsoft to restore calendar access.'
          : access.calendar === false ? 'Calendar access was not granted when Microsoft was connected.'
          : importing ? 'Importing Outlook calendars…'
            : microsoft?.sync_state === 'error' || microsoft?.error ? 'Outlook refresh failed. Your last imported calendars remain available.'
              : microsoft?.synced && access?.calendar ? 'Outlook calendars have been imported.'
              : 'Microsoft is connected. Calendar access or import has not been confirmed yet.'}
      {access?.shared && <p>Shared calendar access is granted. Bennett must still publish a timetable to your account.</p>}
      {microsoft?.shared_calendars && access?.shared === false && <p>Reconnect Microsoft to grant shared calendar access.</p>}
    </div>}
    {!microsoft?.available && <p className="small muted">Microsoft sign-in is not configured on this installation. Ask the Daymark installer to enable it.</p>}
    <div className="inline wrap">
      {microsoft?.available && <button type="button" className="button primary fit" disabled={!canEdit || !!busy || importing}
        onClick={canRefresh ? onSync : onConnect}>
        {canRefresh ? <RefreshCw size={15} aria-hidden="true" /> : <ArrowUpRight size={15} aria-hidden="true" />}
        {busy === 'school-outlook' ? (canRefresh ? 'Refreshing Outlook…' : 'Opening Microsoft…')
          : importing ? 'Importing Outlook…' : canRefresh ? 'Refresh school Outlook'
            : reconnect ? 'Reconnect school Outlook' : 'Connect school Outlook'}
      </button>}
      <a className="button secondary fit" href="https://student.bennetterp.camu.in/v2/?id=c535636f2d99a84e9bd26d345aaf04a9" target="_blank" rel="noopener noreferrer" aria-label="Open MyCamu in a new tab">
        Open MyCamu <ArrowUpRight size={16} aria-hidden="true" />
      </a>
    </div>
    <ErrorText error={error} />
    <p className="small muted">Automatic MyCamu sign-in and refresh are unavailable pending a supported integration. The Outlook connection syncs only calendars your Microsoft account can access. You can also upload an authorized timetable file.</p>
  </div>
}

export function SchoolSignIn({ provider, request, busy, disabled, run, onImport, onComplete, onChallenge }) {
  const active = useRef(null)
  useEffect(() => () => active.current?.abort(), [])
  const name = 'Bennett LMS'
  const action = provider + '-browser'
  function start() {
    run(action, async () => {
      const controller = new AbortController()
      active.current = controller
      try {
        const result = await request('/api/connections/' + provider + '/browser', { method: 'POST', signal: controller.signal })
        onImport(result.totals)
      } catch (error) {
        if (!controller.signal.aborted) throw error
      } finally {
        active.current = null
        await onComplete?.()
      }
    })
  }
  return busy === action ? <div className="stack">
    <span role="status">Finish signing in to {name} in the new window. The import will start automatically.</span>
    <button className="text-button fit" type="button" onClick={() => active.current?.abort()}>Cancel sign-in</button>
  </div> : <button className="button secondary fit" type="button" disabled={disabled || !!busy} onClick={start}>
    Sign in to {name} <ArrowUpRight size={16} aria-hidden="true" />
  </button>
}

export function Onboarding({ connections, canEdit, request, result, finish, campusFocus, refresh }) {
  const [busy, setBusy] = useState('')
  const [feedback, setFeedback] = useState(result)
  const [link, setLink] = useState('')
  const [fileSummary, setFileSummary] = useState('')
  const anyImported = fileSummary || Object.values(connections).some(connection => connection.state === 'ready')

  async function run(provider, action) {
    setFeedback(null)
    setBusy(provider)
    try { await action() } catch (error) { setFeedback({ provider, message: error.message }) } finally { setBusy('') }
  }

  async function authorize(provider) {
    const { url } = await request(`/api/connections/${provider}/start?onboarding=true`, { method: 'POST' })
    window.location.assign(url)
  }

  async function saveLink(event) {
    event.preventDefault()
    await run('bennett', async () => {
      await request('/api/connections/bennett/start', { method: 'POST', payload: { subscription_url: link.trim() } })
      setLink('')
    })
  }

  return <>
    <header className="page-heading"><div><h1>Bring in your schedule</h1><p>Choose any sources you use. Your events and tasks will appear together in Daymark.</p></div></header>
    <div className="onboarding-grid">
      {Object.entries(accountNames).map(([provider, name]) => {
        const connection = connections[provider]
        const google = provider === 'google'
        const pending = connection?.state === 'importing'
        return <section key={provider} className="panel inset stack onboarding-card">
          <h2>{google ? 'Google Calendar and Tasks' : 'Outlook Calendar and Tasks'}</h2>
          <p className="muted">Choose your account and grant read-only access.</p>
          <ImportStatus connection={connection} />
          {feedback?.provider === provider && <ErrorText error={feedback.message} />}
          {!(google ? connection?.available : connection?.graph_available ?? connection?.available) ? <p className="small muted">Ask whoever installed Daymark to enable {name} sign-in. {google && 'You can also upload a Google Calendar export under My college timetable.'}</p> : <div className="inline wrap">
            {connection.connected && (connection.state === 'failed' || pending) && <button className="button secondary" disabled={!canEdit || !!busy}
              onClick={() => run(provider, () => request(`/api/connections/${provider}/sync`, { method: 'POST' }))}>Retry import</button>}
            {!pending && <button className={`button ${google ? 'onboarding-google' : 'secondary'}`} disabled={!canEdit || !!busy}
              onClick={() => run(provider, () => authorize(provider))}>
              {google && <img src={googleLogo} width="20" height="20" alt="" />}
              {busy === provider ? 'Opening…' : connection.connected ? `Reconnect ${name}` : `Continue with ${name}`}
            </button>}
          </div>}
          {!google && <ClassicOutlookConnect connection={connection} request={request} canEdit={canEdit} busy={busy}
            run={run} error={feedback?.provider === 'classic-outlook' ? feedback.message : null}
            onImport={totals => setFileSummary(importSummary(totals))} />}
        </section>
      })}
      <section className="panel inset stack onboarding-card onboarding-campus">
        <div className="inline"><CalendarDays size={20} aria-hidden="true" /><h2>My college timetable</h2></div>
        <div className="onboarding-campus-options">
          {connections.bennett?.browser && <div className="stack">
            <p className="small muted">Bennett: sign in once to save your private calendar link and keep LMS events up to date.</p>
            <SchoolSignIn provider="bennett" request={request} busy={busy} disabled={!canEdit} run={run}
              onImport={totals => setFileSummary(`Bennett LMS sign-in successful. ${importSummary(totals)}`)}
              onComplete={refresh} />
            {feedback?.provider === 'bennett-browser' && <ErrorText error={feedback.message} />}
          </div>}
          <SchoolTimetable microsoft={connections.microsoft} canEdit={canEdit} busy={busy}
            error={feedback?.provider === 'school-outlook' ? feedback.message : null}
            onConnect={() => run('school-outlook', () => authorize('microsoft'))}
            onSync={() => run('school-outlook', async () => {
              const response = await request('/api/connections/microsoft/sync', { method: 'POST' })
              if (response.error) throw new Error(response.error)
              setFileSummary(`Outlook refreshed. ${importSummary(response.totals)}`)
            })} />
        </div>
        <details open={campusFocus ? true : undefined}>
          <summary>Paste a Bennett LMS link or upload a timetable</summary>
          <div className="onboarding-campus-options">
            <form className="stack" onSubmit={saveLink}>
              <a className="button secondary fit" href="https://lms.bennett.edu.in/calendar/export.php" target="_blank" rel="noopener noreferrer" aria-label="Open Bennett LMS in a new tab">
                Open Bennett LMS <ArrowUpRight size={16} aria-hidden="true" />
              </a>
              <p className="small muted">Sign in at Bennett LMS, then use Export calendar to copy the link. You can also download an ICS file and upload it here.</p>
              <Field label="Bennett LMS calendar export link"><input type="url" autoComplete="off" maxLength={4096} value={link} onChange={event => setLink(event.target.value)} placeholder="https://lms.bennett.edu.in/…" autoFocus={campusFocus === 'bennett'} required /></Field>
              <button className="button secondary fit" disabled={!canEdit || !!busy || !link.trim()}>{busy === 'bennett' ? 'Importing…' : 'Import from link'}</button>
            </form>
            <FileImportForm request={request} run={run} canEdit={canEdit} busy={busy} action="campus"
              defaultSource="camu" options={[["camu", "MyCamu"], ["bennett-lms", "Bennett LMS"], ["ics", "Other calendar"]]}
              sourceLabel="Timetable source" fileLabel="Timetable file" autoFocus={campusFocus === 'camu'}
              description="Upload an authorized ICS or CSV timetable from your institution."
              onImport={result => setFileSummary(importSummary(result.totals))} />
          </div>
        </details>
        <ImportStatus connection={connections.bennett} />
        {connections.bennett?.connected && connections.bennett.state !== 'ready' && <button className="button secondary fit" disabled={!canEdit || !!busy}
          onClick={() => run('bennett', () => request('/api/connections/bennett/sync', { method: 'POST' }))}>Retry Bennett import</button>}
        {fileSummary && <p className="status-text" role="status"><CheckCircle2 size={16} aria-hidden="true" /> {fileSummary}</p>}
        {['campus', 'bennett'].includes(feedback?.provider) && <ErrorText error={feedback.message} />}
      </section>
    </div>
    <div className="inline wrap space-top">
      {anyImported && <button className="button primary" onClick={finish}>View calendar <ArrowRight size={16} /></button>}
      <button className="text-button" onClick={finish}>Skip for now</button>
    </div>
  </>
}
