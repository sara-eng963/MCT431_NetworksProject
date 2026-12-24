import { useState } from 'react'
import { post } from './gateway.js'
import { unlockSound } from './sounds.js'

/* A closed factory shutter. Signing in rolls it up. */
export default function SignIn({ opening, onSignedIn, onOpened }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    unlockSound()
    setBusy(true)
    setError('')
    try {
      await post('/api/session', { username, password })
      onSignedIn()
    } catch (problem) {
      setError(`${problem.message}.`)
      setPassword('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`shutter ${opening ? 'opening' : ''}`} onAnimationEnd={(event) => event.target === event.currentTarget && opening && onOpened()}>
      <form className="plate" onSubmit={submit} inert={opening}>
        <h1>Team 13 production line</h1>
        <p>Sign in to open the line.</p>
        <label>Username<input name="username" autoComplete="username" autoFocus required value={username} onChange={(e) => setUsername(e.target.value)} /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <p className="problem" role="alert">{error}</p>
        <button className="main" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <div className="shutter-edge" />
    </div>
  )
}
