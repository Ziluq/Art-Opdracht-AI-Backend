import { useRef, useState } from 'react'
import { login, register } from '../services/auth.js'

export default function Login({ onLogin }) {
  const [creating, setCreating] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const busyNow = useRef(false)

  async function submit(event) {
    event.preventDefault()
    if (busyNow.current) return
    const form = Object.fromEntries(new FormData(event.currentTarget))
    busyNow.current = true
    setBusy(true)
    setError('')
    try {
      await (creating ? register(form) : login(form))
      onLogin()
    } catch (problem) {
      setError(problem.message)
    } finally {
      busyNow.current = false
      setBusy(false)
    }
  }

  return (
    <main id="main" className="login">
      <p className="brand"><span aria-hidden="true">✳</span> ArtLab</p>
      <form className="panel login-form" onSubmit={submit}>
        <h1>{creating ? 'Account maken' : 'Inloggen'}</h1>
        <fieldset className="form-fields" disabled={busy}>
          <label>Gebruikersnaam
            <input name="username" required minLength="3" maxLength="50" pattern="[A-Za-z0-9_.\-]+"
              autoComplete="username" autoFocus />
          </label>
          {creating && <small>3 tot 50 tekens: letters, cijfers, _ . of -</small>}
          <label>Wachtwoord
            <input name="password" type="password" required minLength="8" maxLength="128"
              autoComplete={creating ? 'new-password' : 'current-password'} />
          </label>
          {creating && <small>Minstens 8 tekens. Een zin van een paar woorden is sterk en makkelijk te onthouden.</small>}
          {!creating && (
            <>
              <label>Code uit je authenticator-app
                <input name="code" minLength="6" maxLength="20" autoComplete="one-time-code" />
              </label>
              <small>Alleen nodig als tweestapsverificatie aan staat. Een herstelcode mag ook.</small>
            </>
          )}
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="pill primary login-submit" disabled={busy}>
          {busy ? 'Even geduld…' : creating ? 'Account maken' : 'Inloggen'}
        </button>
        <button type="button" className="text-link" disabled={busy}
          onClick={() => { setCreating(!creating); setError('') }}>
          {creating ? 'Ik heb al een account' : 'Nog geen account? Maak er een'}
        </button>
      </form>
    </main>
  )
}
