import { useEffect, useRef, useState } from 'react'
import { ArrowRight, ArrowUpRight, CalendarDays, CheckCircle2, LoaderCircle, Upload } from 'lucide-react'
import googleLogo from './assets/google-g.png'
import { ErrorText, Field } from './ui.jsx'

const accountNames = { google: 'Google', microsoft: 'Microsoft' }

export function importSummary(totals = {}) {
  const labels = { event: 'event', task: 'task', course: 'subject', attendance: 'attendance entry' }
  const items = Object.entries(labels).filter(([kind]) => totals[kind]).map(([kind, label]) =>
    `${totals[kind]} ${totals[kind] === 1 ? label : kind === 'attendance' ? 'attendance entries' : `${label}s`}`)
  return items.length ? `${new Intl.ListFormat('en').format(items)} imported.` : '0 events and 0 tasks imported.'
}

function ImportStatus({ connection }) {
  return <div className="import-feedback" role="status">
    {connection?.state === 'importing' && <p className="status-text"><LoaderCircle className="import-spinner" size={16} aria-hidden="true" /> Importing your schedule…</p>}
    {connection?.state === 'ready' && <p className="status-text"><CheckCircle2 size={16} aria-hidden="true" /> {importSummary(connection.totals)}</p>}
    <ErrorText error={connection?.error} />
    {connection?.notice && <p className="small muted">{connection.notice}</p>}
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
  const [campusSource, setCampusSource] = useState('camu')
  const [file, setFile] = useState(null)
  const [fileSummary, setFileSummary] = useState('')
  const [fileInputKey, setFileInputKey] = useState(0)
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

  async function importFile(event) {
    event.preventDefault()
    if (!file) return
    await run('campus', async () => {
      const format = file.name.split('.').pop().toLowerCase()
      if (!['csv', 'ics'].includes(format)) throw new Error('Choose an ICS or CSV timetable file.')
      const result = await request(`/api/import/${campusSource}?format=${format}`, { method: 'POST', file })
      setFileSummary(importSummary(result.totals))
      setFile(null)
      setFileInputKey(current => current + 1)
    })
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
          {!connection?.available ? <p className="small muted">Ask whoever installed Daymark to enable {name} sign-in. {google && 'You can also upload a Google Calendar export under My college timetable.'}</p> : <div className="inline wrap">
            {connection.connected && (connection.state === 'failed' || pending) && <button className="button secondary" disabled={!canEdit || !!busy}
              onClick={() => run(provider, () => request(`/api/connections/${provider}/sync`, { method: 'POST' }))}>Retry import</button>}
            {!pending && <button className={`button ${google ? 'onboarding-google' : 'secondary'}`} disabled={!canEdit || !!busy}
              onClick={() => run(provider, () => authorize(provider))}>
              {google && <img src={googleLogo} width="20" height="20" alt="" />}
              {busy === provider ? 'Opening…' : connection.connected ? `Reconnect ${name}` : `Continue with ${name}`}
            </button>}
          </div>}
        </section>
      })}
      <section className="panel inset stack onboarding-card onboarding-campus">
        <div className="inline"><CalendarDays size={20} aria-hidden="true" /><h2>My college timetable</h2></div>
        {connections.bennett?.browser && <div className="onboarding-campus-options">
          <div className="stack">
            <p className="small muted">Bennett: sign in once to save your private calendar link and keep LMS events up to date.</p>
            <SchoolSignIn provider="bennett" request={request} busy={busy} disabled={!canEdit} run={run}
              onImport={totals => setFileSummary(`Bennett LMS sign-in successful. ${importSummary(totals)}`)}
              onComplete={refresh} />
            {feedback?.provider === 'bennett-browser' && <ErrorText error={feedback.message} />}
          </div>
        </div>}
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
            <form className="stack" onSubmit={importFile}
              onDragOver={event => event.preventDefault()}
              onDrop={event => { event.preventDefault(); if (canEdit && !busy) setFile(event.dataTransfer.files[0] || null) }}>
              <a className="button secondary fit" href="https://student.bennetterp.camu.in/v2/?id=c535636f2d99a84e9bd26d345aaf04a9" target="_blank" rel="noopener noreferrer" aria-label="Open MyCamu in a new tab">
                Open MyCamu <ArrowUpRight size={16} aria-hidden="true" />
              </a>
              <p className="small muted">Automatic MyCamu sign-in and refresh are unavailable pending a supported integration. Sign in on MyCamu normally, then upload an authorized ICS or CSV file from your institution.</p>
              <Field label="Timetable source"><select value={campusSource} onChange={event => setCampusSource(event.target.value)}><option value="camu">MyCamu</option><option value="bennett-lms">Bennett LMS</option><option value="ics">Other calendar</option></select></Field>
              <Field label="Timetable file"><input key={fileInputKey} type="file" accept=".ics,.csv" autoFocus={campusFocus === 'camu' && fileInputKey === 0} onChange={event => setFile(event.target.files[0] || null)} /></Field>
              <button className="button secondary fit" disabled={!canEdit || !!busy || !file}><Upload size={16} /> {busy === 'campus' ? 'Importing…' : 'Import file'}</button>
              {file && <p className="small muted">{file.name}</p>}
            </form>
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
