import { useState } from 'react'
import { CalendarDays, CloudDownload, Database, Download, LogOut, Mail, Plug, RefreshCw } from 'lucide-react'
import { api } from './api.js'
import { remember, setting } from './device.js'
import { ClassicOutlookConnect, FileImportForm, importSummary, SchoolSignIn, SchoolTimetable } from './onboarding.jsx'
import { dateLabel, dayOf, sources, timeLabel } from './planner.js'
import { Empty, ErrorText, Field, Modal, SectionTitle, Tag } from './ui.jsx'

const providerDetails = {
  google: ['Google Calendar and Tasks', 'Import events and tasks by signing in with Google.'],
  microsoft: ['Microsoft Outlook', 'Import Outlook events and Microsoft To Do tasks.'],
  bennett: ['Bennett LMS', 'Import events from your calendar export link.'],
  camu: ['MyCamu timetable', 'Automatic sign-in is unavailable pending a supported integration. Connect school Outlook or import an authorized timetable file.'],
}

const setupHints = {
  google: 'Google sign-in needs the Daymark application registration. Once the installer includes it, sign in with your Google account.',
  microsoft: 'The Daymark installer must include the app’s Microsoft registration to enable Outlook and Microsoft To Do. You only need to sign in with your own Microsoft account.',
  camu: 'You can import a timetable file while direct MyCamu sign-in is unavailable.',
}

export function Settings({ workspace, request, create, canEdit, install, logout, clearWorkspace, refresh, notify, theme, setTheme, openOnboarding }) {
  const [alerts, setAlerts] = useState(() => typeof Notification === 'function' &&
    Notification.permission === 'granted' && setting('daymark-device-alerts', 'off') === 'on')
  const [mail, setMail] = useState(null)
  const [prefs, setPrefs] = useState(workspace.preferences)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [confirm, setConfirm] = useState(null)
  const [purgeOpen, setPurgeOpen] = useState(false)
  const [purgeText, setPurgeText] = useState('')
  const [backup, setBackup] = useState(null)
  const [backupKey, setBackupKey] = useState(0)
  const [busy, setBusy] = useState('')
  const importSources = [...new Set(workspace.records.map(record => record.source))].filter(value => ['bennett-lms', 'camu', 'camu-week', 'csv', 'ics', 'demo'].includes(value))
  const canRestore = !workspace.records.length && !Object.values(workspace.connections || {}).some(connection => connection.connected)
  const zone = workspace.preferences.timezone

  async function run(label, action) {
    setBusy(label)
    setError('')
    setStatus('')
    try { await action() } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  function bind(key) {
    return { value: prefs[key], onChange: event => setPrefs(current => ({
      ...current, [key]: typeof current[key] === 'number' ? Number(event.target.value) : event.target.value,
    })) }
  }
  async function toggleConnection(provider) {
    const result = await request(`/api/connections/${provider}/start`, { method: 'POST' })
    if (result.url) window.location.assign(result.url)
    else setStatus('Daymark is importing your schedule.')
  }

  return <>
    <header className="page-heading"><div><h1>Settings</h1><p>Manage planning hours, imports, and connected accounts.</p></div>
      {workspace.protected && canEdit && <button className="button secondary" onClick={logout}><LogOut size={16} /> Sign out</button>}</header>
    <div className="study-grid settings-grid">
      <section className="panel inset">
        <SectionTitle title="Planning preferences" />
        <form className="stack" onSubmit={event => {
          event.preventDefault()
          run('preferences', async () => {
            await request('/api/preferences', { method: 'PUT', payload: prefs })
            setStatus('Preferences saved.')
          })
        }}>
          <div className="form-grid"><Field label="Display name"><input required maxLength="60" {...bind('name')} /></Field>
            <Field label="Time zone"><input required {...bind('timezone')} list="time-zones" />
              <datalist id="time-zones">{['Asia/Kolkata', 'UTC', 'Europe/London', 'America/New_York', 'America/Los_Angeles', 'Asia/Singapore'].map(item => <option key={item}>{item}</option>)}</datalist></Field></div>
          <div className="form-grid"><Field label="Start hour (0–23)"><input required type="number" min="0" max="23" {...bind('day_start')} /></Field>
            <Field label="End hour (1–24)"><input required type="number" min="1" max="24" {...bind('day_end')} /></Field></div>
          <Field label="Class and travel buffer (minutes)"><input required type="number" min="0" max="90" {...bind('buffer')} /></Field>
          <button className="button primary fit" disabled={!canEdit || !!busy}>Save preferences</button>
        </form>
      </section>
      <section className="panel inset">
        <SectionTitle title="Import campus data" />
        <FileImportForm request={request} run={run} canEdit={canEdit} busy={busy} action="import"
          defaultSource="bennett-lms" options={[["bennett-lms", "Bennett LMS"], ["camu", "MyCamu"], ["csv", "General CSV"], ["ics", "General calendar"]]}
          sourceLabel="Import as" fileLabel="CSV or ICS file"
          description="Import an authorized export or enter timetable and attendance data with the CSV template."
          onImport={(result, name) => setStatus(`Processed ${result.count} records from ${name}.`)}>
          <a className="button secondary" download="daymark-import-template.csv" href="data:text/csv;charset=utf-8,kind%2Ctitle%2Ccourse%2Cstart%2Cend%2Cdue%2Ccategory%2Cattendance%2Cexternal_id%0A">CSV template</a>
        </FileImportForm>
      </section>
    </div>
    <section className="panel inset space-top">
      <SectionTitle title="Appearance and alerts" />
      <div className="form-grid device-settings">
        <Field label="Color mode"><select value={theme} onChange={event => setTheme(event.target.value)}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></Field>
        <div className="field"><span>Device reminders</span><button type="button" className="button secondary" aria-pressed={alerts}
          disabled={typeof Notification !== 'function'} onClick={() => run('alerts', async () => {
            const enabled = !alerts
            if (enabled && await Notification.requestPermission() !== 'granted') throw new Error('Allow notifications in your browser settings.')
            remember('daymark-device-alerts', enabled ? 'on' : 'off')
            setAlerts(enabled)
          })}>{alerts ? 'Turn off reminders' : 'Enable reminders'}</button></div>
      </div>
      <p className="small muted space-top">Alerts for marked events and tasks appear while Daymark is open.</p>
    </section>
    {(error || status) && <div className="space-top" role="status"><ErrorText error={error} />{status && <p className="status-text">{status}</p>}</div>}
    <section className="panel inset space-top">
      <SectionTitle title="Connected accounts" action={canEdit ? 'Refresh status' : undefined} onAction={() => refresh().catch(cause => notify(cause.message))} />
      <button className="button secondary" onClick={() => openOnboarding()}>Bring in your schedule</button>
      {workspace.outlook_mail && workspace.connections?.microsoft?.connected && workspace.connections?.microsoft?.access?.mail && <button className="button secondary" disabled={!canEdit || !!busy}
        onClick={() => run('outlook mail', async () => setMail(await api('/api/outlook/mail')))}><Mail size={16} /> Outlook inbox reminders</button>}
      <div className="provider-list">{Object.entries(providerDetails).map(([provider, [name, description]]) => {
        const state = workspace.connections?.[provider] || {}
        const isGoogle = provider === 'google'
        const needsBennettLink = provider === 'bennett' && !state.configured
        const canUploadCamu = provider === 'camu' && !state.available
        const importing = state.state === 'importing'
        const camuSyncUnavailable = provider === 'camu' && !state.available
        const needsSignIn = !camuSyncUnavailable && state.sync_state === 'needs_sign_in'
        const providerError = camuSyncUnavailable ? '' : state.error || (state.sync_state === 'error' ? state.sync_error : '')
        const providerStatus = needsSignIn ? 'Sign in again' : providerError ? 'Sign-in issue' : importing && !camuSyncUnavailable ? 'Importing' : camuSyncUnavailable ? (state.connected ? 'Sync unavailable' : 'File import available') : state.synced ? 'Connected' : state.browser ? 'Sign-in available' : needsBennettLink ? 'Export link needed'
          : canUploadCamu ? 'File import available' : state.available ? 'Ready to connect' : 'Setup needed'
        return <div className="provider" key={provider}>
          <span className="metric-icon teal">{provider === 'bennett' ? <CalendarDays size={19} /> : <Plug size={19} />}</span>
          <div className="provider-description"><strong>{name}</strong><span>{state.browser
            ? 'Sign in once to save your private calendar link and sync LMS events.'
            : description}</span>
            {!state.available && !state.browser && !state.connected && setupHints[provider] && <span>{setupHints[provider]}</span>}
            {state.notice && <span>{state.notice}</span>}
            {state.synced && <span>{provider === 'bennett' && !(state.totals?.event || state.totals?.task)
              ? 'No events or tasks in the current LMS calendar window.' : importSummary(state.totals)} Last synced {dateLabel(dayOf(state.synced, zone))} at {timeLabel(state.synced, zone)}</span>}
            {(state.imported > 0 || state.updated > 0) && <span className="small muted">{state.imported || 0} new, {state.updated || 0} updated on the last refresh</span>}
            {providerError && <ErrorText error={providerError} />}</div>
          <span role="status"><Tag color={needsSignIn || camuSyncUnavailable ? 'amber' : providerError ? 'rose' : state.synced ? 'teal' : 'blue'}>{providerStatus}</Tag></span>
          <div className="inline wrap">
            {state.browser && provider === 'bennett' && <SchoolSignIn provider={provider} request={request} busy={busy} disabled={!canEdit} run={run}
              onImport={totals => setStatus(`${name} sign-in successful. ${importSummary(totals)}`)} onComplete={refresh} />}
            {state.connected ? <>
              <button className="button secondary" aria-label={`Sync now — ${name}`} disabled={!canEdit || !!busy || !state.available} onClick={() => run(provider, async () => {
                const res = await request(`/api/connections/${provider}/sync`, { method: 'POST' })
                if (res.error) throw new Error(res.error)
                setStatus(`${name} is up to date.`)
              })}><RefreshCw size={15} /> {busy === provider ? 'Syncing…' : 'Sync now'}</button>
              {(provider === 'microsoft' || isGoogle) && <button className="text-button" disabled={!canEdit || !!busy || !(isGoogle ? state.available : state.graph_available ?? state.available)}
                onClick={() => run(provider, () => toggleConnection(provider))}>Reconnect {isGoogle ? 'Google' : 'Microsoft'}</button>}
              <button className="text-button" disabled={!canEdit || !!busy} onClick={() => setConfirm({ name, path: `/api/connections/${provider}` })}>Disconnect</button>
            </> : needsBennettLink || canUploadCamu ? <button className="button secondary" disabled={!canEdit || !!busy}
              onClick={() => openOnboarding(provider)}>{needsBennettLink ? 'Add link' : 'Upload timetable'}</button>
              : state.available && <button className={`button ${isGoogle ? 'primary' : 'secondary'}`} disabled={!canEdit || !!busy}
                onClick={() => run(provider, () => toggleConnection(provider))}>
                {isGoogle ? (busy === provider ? 'Opening Google…' : 'Connect Google') : provider === 'bennett' ? 'Use saved link' : 'Connect'}
              </button>}
          </div>
          {provider === 'microsoft' && <div className="provider-camu-form">
            <ClassicOutlookConnect connection={state} request={request} canEdit={canEdit} busy={busy} run={run}
              onImport={totals => setStatus(importSummary(totals))} />
          </div>}
          {provider === 'camu' && <div className="provider-camu-form">
            <SchoolTimetable microsoft={workspace.connections?.microsoft} canEdit={canEdit} busy={busy} showHeading={false}
              onConnect={() => run('school-outlook', () => toggleConnection('microsoft'))}
              onSync={() => run('school-outlook', async () => {
                const response = await request('/api/connections/microsoft/sync', { method: 'POST' })
                if (response.error) throw new Error(response.error)
                setStatus(`Outlook refreshed. ${importSummary(response.totals)}`)
              })} />
          </div>}
        </div>
      })}</div>
    </section>
    <section className="panel inset space-top">
      <SectionTitle title="Workspace data" />
      <div className="inline wrap"><a className={`button secondary ${canEdit ? '' : 'disabled'}`} aria-disabled={!canEdit} href={canEdit ? '/api/export.csv' : undefined}><Download size={16} /> Export CSV</a>
        <a className={`button secondary ${canEdit ? '' : 'disabled'}`} aria-disabled={!canEdit} href={canEdit ? '/api/backup.json' : undefined}><Download size={16} /> Download backup</a>
        {!importSources.includes('demo') && <button className="button secondary" disabled={!canEdit || !!busy} onClick={() => run('demo', async () => {
          await request('/api/demo', { method: 'POST' }); setStatus('Sample data loaded.')
        })}><Database size={16} /> Load sample data</button>}
        {install && <button className="button secondary" onClick={install}><CloudDownload size={16} /> Install Daymark</button>}</div>
      <form className="stack space-top" onSubmit={event => {
        event.preventDefault()
        if (!backup || !canRestore || !canEdit || busy) return
        run('restore', async () => {
          if (!/\.json$/i.test(backup.name)) throw new Error('Choose a Daymark JSON backup file.')
          const result = await request('/api/backup', { method: 'POST', file: backup })
          setBackup(null); setBackupKey(key => key + 1)
          setStatus(`Restored ${result.count} records from ${backup.name}.`)
        })
      }}>
        <p className="small muted">Backups include local planning data and preferences. They exclude account credentials and connections. Keep backup files private.</p>
        <Field label="Daymark backup file"><input key={backupKey} type="file" accept=".json,application/json" disabled={!canEdit || !!busy || !canRestore}
          onChange={event => setBackup(event.target.files[0] || null)} /></Field>
        <p className="small muted">{canRestore ? 'Restore a backup into this empty workspace.' : 'Restore requires an empty workspace with all account sources disconnected.'}</p>
        <button className="button secondary fit" disabled={!canEdit || !!busy || !canRestore || !backup}>{busy === 'restore' ? 'Restoring…' : 'Restore workspace'}</button>
      </form>
      <button type="button" className="text-button danger-text space-top" disabled={!canEdit || !!busy} onClick={() => {
        setPurgeText(''); setError(''); setPurgeOpen(true)
      }}>Clear workspace</button>
      {importSources.length > 0 && <div className="line-list space-top">{importSources.map(item => <div key={item}>
        <strong>{sources[item]}</strong><button type="button" disabled={!canEdit || !!busy} className="text-button danger-text" onClick={() => setConfirm({ name: sources[item], path: `/api/import/${item}` })}>Remove data</button></div>)}</div>}
      {confirm && <div className="warning-panel space-top"><div><strong>Remove data from {confirm.name}?</strong><p>Local copies for this source will be removed from Daymark.</p>
        <div className="inline wrap"><button className="button secondary" onClick={() => setConfirm(null)}>Cancel</button>
          <button className="button danger" disabled={!!busy} onClick={() => run('remove', async () => {
            await request(confirm.path, { method: 'DELETE' })
            setConfirm(null); setStatus('Source data removed.')
          })}>Confirm removal</button></div></div></div>}
    </section>
    {purgeOpen && <Modal title="Clear workspace?" onClose={() => { if (!busy) setPurgeOpen(false) }}>
      <form className="form-body stack" onSubmit={event => {
        event.preventDefault()
        if (purgeText === 'CLEAR' && canEdit && !busy) run('clear-workspace', clearWorkspace)
      }}>
        <p>Remove all local events, tasks, imports, account connections and planning preferences. This signs out other sessions and cannot be undone.</p>
        <p className="small muted">This is logical deletion: Daymark removes the records from its local database, but the deleted SQLite pages may persist on disk until overwritten. For secure erasure on a shared or returning device, also delete the Daymark data folder (including its database and token key).</p>
        <Field label="Type CLEAR to confirm"><input value={purgeText} autoComplete="off" disabled={!!busy} onChange={event => setPurgeText(event.target.value)} /></Field>
        <ErrorText error={error} />
        <div className="inline wrap"><button type="button" className="button secondary" disabled={!!busy} onClick={() => setPurgeOpen(false)}>Cancel</button>
          <button type="submit" className="button danger" disabled={!canEdit || !!busy || purgeText !== 'CLEAR'}>{busy === 'clear-workspace' ? 'Clearing…' : 'Permanently clear workspace'}</button></div>
      </form>
    </Modal>}
    {mail && <Modal title="Outlook inbox reminders" onClose={() => setMail(null)}>
      <div className="form-body"><p className="small muted">Choose an email header to turn it into a Daymark task.</p>
        {mail.length ? <div className="line-list search-results">{mail.map(item => <button key={item.id} onClick={() => {
          setMail(null)
          create('task', { title: item.subject, notes: [item.sender && `From ${item.sender}`, item.received && `Received ${item.received}`].filter(Boolean).join('\n') })
        }}><div><strong>{item.subject}</strong><small>{item.sender}</small></div><Tag>Add task</Tag></button>)}</div>
          : <Empty icon={Mail} title="No messages found" />}
      </div>
    </Modal>}
  </>
}
