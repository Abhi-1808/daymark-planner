import { useState } from 'react'
import { ArrowRight, CalendarDays, CheckCircle2, LoaderCircle, Upload } from 'lucide-react'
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
  </div>
}

export function Onboarding({ connections, canEdit, request, result, finish }) {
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
          {!connection?.available ? <p className="small muted">{name} import is unavailable on this device.</p> : <div className="inline wrap">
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
        <details>
          <summary>Paste a Bennett LMS link or upload a timetable</summary>
          <div className="onboarding-campus-options">
            <form className="stack" onSubmit={saveLink}>
              <Field label="Bennett LMS calendar export link"><input type="url" autoComplete="off" maxLength={4096} value={link} onChange={event => setLink(event.target.value)} placeholder="https://lms.bennett.edu.in/…" required /></Field>
              <button className="button secondary fit" disabled={!canEdit || !!busy || !link.trim()}>{busy === 'bennett' ? 'Importing…' : 'Import from link'}</button>
            </form>
            <form className="stack" onSubmit={importFile}
              onDragOver={event => event.preventDefault()}
              onDrop={event => { event.preventDefault(); if (canEdit && !busy) setFile(event.dataTransfer.files[0] || null) }}>
              <Field label="Timetable source"><select value={campusSource} onChange={event => setCampusSource(event.target.value)}><option value="camu">MyCamu</option><option value="bennett-lms">Bennett LMS</option><option value="ics">Other calendar</option></select></Field>
              <Field label="Timetable file"><input key={fileInputKey} type="file" accept=".ics,.csv" onChange={event => setFile(event.target.files[0] || null)} /></Field>
              <button className="button secondary fit" disabled={!canEdit || !!busy || !file}><Upload size={16} /> {busy === 'campus' ? 'Importing…' : 'Import file'}</button>
              {file && <p className="small muted">{file.name}</p>}
            </form>
          </div>
          <details className="space-top"><summary>Where do I find my timetable?</summary>
            <p className="small muted">In Bennett LMS, open Calendar → Export calendar and copy the link or save the ICS file. For MyCamu, use an authorized ICS or CSV timetable from your institution.</p>
          </details>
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
