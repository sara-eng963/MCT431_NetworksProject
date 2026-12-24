import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { command, post, request, useLiveStatus } from './gateway.js'
import { canStop, describeB, describeState, isIdleAsleep, isUpdating, plain, toLog } from './describe.js'
import { playSleepSound, unlockSound } from './sounds.js'
import Benchmark from './Benchmark.jsx'
import Line from './Line.jsx'
import Music from './Music.jsx'
import Settings from './Settings.jsx'
import SignIn from './SignIn.jsx'

const FIRST_BATCH = { target: 20, cycle_ms: 1000, inspection_ms: 600, n: 5, k: 0, capacity: 20 }
const FIRST_SOUND = { music: 'track', volume: 0.4, sleep: true }

function useSaved(name, first) {
  const [value, setValue] = useState(() => ({ ...first, ...JSON.parse(localStorage.getItem(name) ?? '{}') }))
  useEffect(() => localStorage.setItem(name, JSON.stringify(value)), [name, value])
  return [value, setValue]
}

export default function App() {
  const [session, setSession] = useState(null)
  const [shutter, setShutter] = useState('closed')
  const askSession = useCallback(() => request('GET', '/api/session').then(setSession).catch(() => setTimeout(askSession, 1500)), [])
  const signedOut = useCallback(() => { setSession({ signed_in: false }); setShutter('closed') }, [])
  const signedIn = Boolean(session?.signed_in)
  const live = useLiveStatus(signedIn, signedOut)

  useEffect(() => { askSession() }, [askSession])
  // Opening the page with a valid session shows the line at once.
  const first = useRef(true)
  useEffect(() => {
    if (session && first.current) { first.current = false; if (session.signed_in) setShutter('open') }
  }, [session])
  useEffect(() => {
    addEventListener('pointerdown', unlockSound, { once: true })
    return () => removeEventListener('pointerdown', unlockSound)
  }, [])

  if (!session) return null
  return (
    <>
      {signedIn && live.status && <Dashboard {...live} status={live.status} session={session} onSignOut={() => request('DELETE', '/api/session').finally(signedOut)} />}
      {signedIn && !live.status && shutter === 'open' && <p className="loading">Connecting to the gateway…</p>}
      {shutter !== 'open' && (
        <SignIn opening={shutter === 'opening'} onOpened={() => setShutter('open')}
          onSignedIn={() => { setShutter('opening'); askSession() }} />
      )}
    </>
  )
}

function Dashboard({ status: s, online, events, session, onSignOut }) {
  const [stations, setStations] = useState({ serial_port: '', host: '', port: 9000, link: 'tcp' })
  const [batch, setBatch] = useSaved('mct431-batch', FIRST_BATCH)
  const [sound, setSound] = useSaved('mct431-sound', FIRST_SOUND)
  const [settings, setSettings] = useState(false)
  const [busy, setBusy] = useState('')
  const [notice, setNotice] = useState(null)

  useEffect(() => { request('GET', '/api/setup').then((saved) => setStations((now) => ({ ...now, ...saved }))).catch(() => {}) }, [])
  // Settings can also be changed from MQTT or another browser.
  const applied = JSON.stringify(s.config)
  useEffect(() => { if (s.config.target) setBatch(s.config) }, [applied])

  const asleep = Boolean(s.asleep)
  const ownSleepSound = session.sounds.find((name) => /^sleep\./i.test(name))
  const track = session.sounds.find((name) => /^production\./i.test(name))
  const wasAsleep = useRef(asleep), heard = useRef(asleep && s.power.sensor_failed)
  useEffect(() => {
    // With a failed sensor B wakes and sleeps again every 15 s. One sound for each failure is enough.
    if (!s.power.sensor_failed) heard.current = false
    if (asleep && !wasAsleep.current && !heard.current) {
      if (sound.sleep) playSleepSound(sound.volume, ownSleepSound)
      heard.current = s.power.sensor_failed
    }
    wasAsleep.current = asleep
  }, [asleep, s.power.sensor_failed])

  /* Runs one operator action. Returns true if it worked. */
  async function run(label, action, done) {
    setBusy(label)
    setNotice(null)
    try {
      await action()
      if (done) setNotice({ text: done })
      return true
    } catch (problem) {
      setNotice({ text: `${plain(problem.message)}.`, bad: true })
      return false
    } finally {
      setBusy('')
    }
  }

  const connect = () => run('Connecting…', () => post('/api/connect', { ...stations, port: Number(stations.port) }))
  const start = () => run('Starting…', async () => {
    if (!s.configured) await command('configure', batch)
    await command('start')
  })
  const saveBatch = (values) => {
    setBatch(values)
    if (s.state !== 'Idle' || !(s.connected || isIdleAsleep(s))) return Promise.resolve(true)
    return run('Sending the settings to B…', () => command('configure', values))
  }
  const send = (action, label) => () => run(label, () => command(action))

  const testing = s.mode === 'benchmark'
  const view = describeState(s)
  const locked = isUpdating(s) || s.waking
  const open = s.state === 'Running' || s.state === 'Paused'
  const changeMode = (mode) => () => run('Changing mode…', () => post('/api/mode', { mode }))

  return (
    <div className="page">
      <header>
        <h1>Team 13 production line</h1>
        <div className="modes" role="group" aria-label="Mode">
          {[['production', 'Production'], ['benchmark', 'Benchmarking']].map(([mode, name]) => (
            <button key={mode} aria-pressed={s.mode === mode} disabled={s.mode !== mode && Boolean(busy || locked || open || s.benchmark.running)} onClick={s.mode === mode ? undefined : changeMode(mode)}>{name}</button>
          ))}
        </div>
        <div className="account">
          <span>{session.username}</span>
          <button className="plain" onClick={onSignOut}>Sign out</button>
          <button className="gear" aria-label="Settings" title="Settings" onClick={() => setSettings(true)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10.2 2.5h3.6l.6 2.7 1.9.8 2.4-1.5 2.5 2.5L19.700 9.400l.8 1.900 2.700.6v3.600l-2.700.6-.8 1.900 1.500 2.400-2.500 2.500-2.400-1.500-1.900.8-.6 2.700h-3.600l-.6-2.700-1.900-.8-2.400 1.500-2.500-2.500 1.500-2.400-.8-1.900-2.700-.6v-3.600l2.700-.6.8-1.900-1.500-2.400 2.500-2.500 2.400 1.500 1.900-.8z" transform="translate(-0.300 -1.600)" /><circle cx="11.700" cy="12" r="3.600" /></svg>
          </button>
        </div>
      </header>

      {!online && <p className="banner" role="alert">The gateway does not answer. What you see may be old. Trying again…</p>}

      <main>
        <section className="state" aria-live="polite">
          <span className="state-word" data-lamp={view.lamp ?? 'none'}>{view.word}</span>
          <p>{view.text}</p>
        </section>

        {testing ? <Benchmark status={s} stations={stations} busy={busy} run={run} /> : (
          <>
            <Line status={s} lamp={view.lamp} />
            <section className="controls">
              {s.state === 'Idle' && (s.connected || isIdleAsleep(s)) && <button className="main" disabled={Boolean(busy) || locked} onClick={start}>Start batch</button>}
              {s.state === 'Idle' && !s.connected && !isIdleAsleep(s) && <button className="main" disabled={Boolean(busy) || locked} onClick={connect}>Connect stations</button>}
              {s.state === 'Running' && <button className="main" disabled={Boolean(busy)} onClick={send('pause', 'Pausing…')}>Pause</button>}
              {s.state === 'Paused' && <button className="main" disabled={Boolean(busy)} onClick={send('resume', 'Resuming…')}>Resume</button>}
              {s.state === 'Fault' && !canStop(s) && <button className="main" disabled={Boolean(busy) || locked} onClick={connect}>Connect stations</button>}
              {(open || (s.state === 'Fault' && canStop(s))) && <button className="stop" disabled={Boolean(busy) || isUpdating(s)} onClick={send('stop', 'Stopping…')}>Stop</button>}
              <p className={notice?.bad && view.lamp !== 'red' ? 'problem' : 'plan'} role="status">
                {busy || (view.lamp === 'red' && notice?.bad ? '' : notice?.text) || `${batch.target} parts, one every ${batch.cycle_ms / 1000} s, inspected in ${batch.inspection_ms / 1000} s each.`}
              </p>
            </section>
          </>
        )}

        {!testing && <LiveStatus status={s} online={online} />}
        <div className="lower">
          {!testing && <Parts parts={s.parts} />}
          <Log events={events} />
        </div>
      </main>

      <Music source={sound.music} file={track} volume={sound.volume} playing={online && !testing && s.state === 'Running'} />
      {settings && <Settings status={s} close={() => setSettings(false)} busy={busy} notice={notice} run={run}
        batch={batch} saveBatch={saveBatch} stations={stations} setStations={setStations} connect={connect} sound={sound} setSound={setSound} ownSleepSound={ownSleepSound} track={track} />}
    </div>
  )
}

function LiveStatus({ status: s, online }) {
  const linked = s.connected || Boolean(s.asleep)
  const rows = [
    ['Production A', linked ? 'Ready' : 'Not connected', linked ? 'on' : 'off', `USB cable${s.serial_port ? `, ${s.serial_port}` : ''}`],
    ['Gateway', online ? 'Live' : 'No answer', online ? 'on' : 'bad', `Page address ${location.host}`],
    ['Inspection B', describeB(s), s.asleep || s.waking ? 'rest' : s.connected ? 'on' : s.returning ? 'bad' : 'off',
      [s.link === 'relay' ? 'Internet link' : `Wi-Fi${s.inspector_host ? `, ${s.inspector_host}` : ''}`,
        s.connected && (s.encrypted ? 'encrypted' : 'not encrypted'), s.firmware && `firmware ${s.firmware.version}`].filter(Boolean).join(', ')],
  ]
  return (
    <section className="stations" aria-label="Live status">
      {rows.map(([name, state, light, detail]) => (
        <div key={name} className="station" data-light={light}>
          <h2>{name}</h2>
          <strong>{state}</strong>
          <p>{detail}</p>
        </div>
      ))}
    </section>
  )
}

function Parts({ parts }) {
  const [all, setAll] = useState(false)
  const newest = useMemo(() => [...parts].reverse(), [parts])
  return (
    <section className="parts">
      <h2>Latest parts</h2>
      {newest.length === 0 ? <p className="quiet">Parts appear here when a batch runs.</p> : (
        <>
          <div className={all ? 'scroll tall' : 'scroll'}>
            <table>
              <thead><tr><th>Part</th><th>Job</th><th>Result</th></tr></thead>
              <tbody>
                {newest.slice(0, all ? 100 : 7).map((part) => (
                  <tr key={part.part_id}>
                    <td>{part.part_id}</td><td>{part.job_id ?? ''}</td>
                    <td className={part.verdict === 'FAIL' ? 'fail' : part.verdict === 'PASS' ? 'pass' : 'quiet'}>
                      {part.verdict === 'FAIL' ? '✕ Rejected' : part.verdict === 'PASS' ? '✓ Accepted' : part.status}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {newest.length > 7 && <button className="plain" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show the last ${newest.length}`}</button>}
        </>
      )}
    </section>
  )
}

function Log({ events }) {
  const [all, setAll] = useState(false)
  const lines = useMemo(() => toLog(events), [events])
  return (
    <section className="log">
      <h2>What happened</h2>
      {lines.length === 0 && <p className="quiet">Nothing yet.</p>}
      <ol className={all ? 'scroll tall' : ''}>
        {lines.slice(0, all ? 300 : 7).map((line) => (
          <li key={line.key} className={line.bad ? 'bad' : ''}>
            <time>{new Date(line.time).toLocaleTimeString([], { hour12: false })}</time>
            <span>{line.text}{line.steps && (
              <small>{['delivered', 'accepted', 'completed'].map((step, i) => <i key={step} className={line.steps[i] ? 'done' : ''}>{step}</i>)}</small>
            )}</span>
          </li>
        ))}
      </ol>
      {lines.length > 7 && <button className="plain" onClick={() => setAll(!all)}>{all ? 'Show fewer' : 'Show everything'}</button>}
    </section>
  )
}
