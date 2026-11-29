import { useEffect, useRef, useState } from 'react'
import { CalendarCheck, LockKeyhole } from 'lucide-react'
import './cover.css'

export function Cover({ locked, local, error, retry, login, enterLocal }) {
  const [showLogin, setShowLogin] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const passwordField = useRef(null)
  const launchButton = useRef(null)
  useEffect(() => {
    if (showLogin) passwordField.current?.focus()
  }, [showLogin])
  function back() {
    setShowLogin(false)
    setPassword('')
    setProblem('')
    requestAnimationFrame(() => launchButton.current?.focus())
  }
  async function submit(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setProblem('')
    try {
      await login(password)
    } catch (cause) {
      setProblem(cause.message)
      passwordField.current?.select()
    } finally {
      setBusy(false)
    }
  }
  return <main className="app-cover">
    <header className="cover-mast">
      <div className="cover-brand" aria-label="Daymark"><CalendarCheck aria-hidden="true" /><span>daymark<span className="cover-dot">.</span></span></div>
      <span className="cover-context">{locked && <LockKeyhole size={14} aria-hidden="true" />}{local ? 'Local workspace' : locked ? 'Private workspace' : 'Student workspace'}</span>
    </header>
    <div className="cover-spread">
      <section className="cover-copy" aria-labelledby="cover-title">
        <p className="cover-eyebrow">Student planner</p>
        <div className="cover-content">
          {showLogin && locked ? <>
            <h1 className="cover-login-title" id="cover-title">Log in to<br/>Daymark</h1>
            <form className="cover-form" onSubmit={submit} aria-busy={busy}>
              <label htmlFor="cover-password">Workspace password</label>
              <input id="cover-password" ref={passwordField} type="password" autoComplete="current-password" value={password} required onChange={event => {setPassword(event.target.value); setProblem('')}} aria-invalid={!!problem} aria-describedby={problem ? 'cover-error' : undefined} />
              {problem && <p className="cover-error" id="cover-error" role="alert">{problem}</p>}
              {error && <p className="cover-error" role="alert">{error}</p>}
              <div className="cover-actions"><button type="submit" className="cover-primary" disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
                <button type="button" className="cover-back" disabled={busy} onClick={back}>Back</button></div>
            </form>
          </> : <>
            <h1 id="cover-title" className="cover-headline"><span>Plan</span><span>study time</span></h1>
            <p className="cover-description">Daymark brings your timetable, deadlines and study plans into one personal workspace.</p>
            {error && <p className="cover-error" role="alert">{error}</p>}
            <button type="button" ref={launchButton} className="cover-primary" disabled={!locked && !local && !error}
              onClick={error ? retry : local ? enterLocal : () => setShowLogin(true)}>
              {error ? 'Try again' : locked ? 'Log in' : local ? 'Open calendar' : 'Opening workspace…'}
            </button>
          </>}
        </div>
      </section>
      <figure className="cover-picture" aria-label="Bennett University Library in Greater Noida, with a curved ceiling above the reading tables and bookshelves.">
        <figcaption>
          <strong>Bennett University Library</strong>
          <a href="https://commons.wikimedia.org/wiki/File:Bennett_University_Library.jpg" target="_blank" rel="noreferrer" title="Photograph by Rohitsoniverma, cropped and colour-adjusted for this cover">Rohitsoniverma</a>
          {' · '}
          <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="license noreferrer" aria-label="Cropped and colour-adjusted photograph licensed under Creative Commons Attribution-ShareAlike 4.0">CC BY-SA 4.0</a>
        </figcaption>
      </figure>
    </div>
  </main>
}
