import { useEffect, useRef, useState } from 'react'
import { isIdleAsleep, isUpdating } from './describe.js'
import { post } from './gateway.js'
import { playSleepSound } from './sounds.js'

const GROUPS = [['batch', 'Batch'], ['stations', 'Stations'], ['sleep', 'Sleep mode'], ['firmware', 'Firmware'], ['sound', 'Sound']]
const SLEEP = [[30, '30 seconds (demo)'], [120, '2 minutes'], [300, '5 minutes'], [900, '15 minutes'], [0, 'Never']]

export default function Settings(props) {
  const [group, setGroup] = useState('batch')
  const dialog = useRef(null)
  useEffect(() => { dialog.current.showModal() }, [])
  const Panel = { batch: Batch, stations: Stations, sleep: Sleep, firmware: Firmware, sound: Sound }[group]
  return (
    <dialog ref={dialog} className="settings" onClose={props.close} onClick={(event) => event.target === dialog.current && dialog.current.close()} aria-label="Settings">
      <div className="settings-inside">
        <div className="settings-top"><h2>Settings</h2><button className="plain" onClick={() => dialog.current.close()}>Close</button></div>
        <nav>{GROUPS.map(([id, name]) => <button key={id} aria-current={group === id} onClick={() => setGroup(id)}>{name}</button>)}</nav>
        <div className="panel"><Panel {...props} /></div>
        <p className={props.notice?.bad ? 'problem' : 'plan'} role="status">{props.busy || props.notice?.text}</p>
      </div>
    </dialog>
  )
}

const number = (value) => (value === '' ? '' : Number(value))

function Field({ label, unit, hint, ...input }) {
  return (
    <label className="field">{label}
      <span className="with-unit"><input type="number" required {...input} />{unit && <em>{unit}</em>}</span>
      {hint && <small>{hint}</small>}
    </label>
  )
}

function rejects({ n, k }) {
  if (!(n >= 1) || !(k >= 0)) return ''
  if (n === 1) return 'B rejects every part.'
  const first = ((n - (k % n)) % n) || n
  return `For example, B rejects parts ${first}, ${first + n} and ${first + 2 * n}.`
}

function Batch({ status, batch, saveBatch, busy }) {
  const [form, setForm] = useState(batch)
  const [saved, setSaved] = useState('')
  const field = (name) => ({ value: form[name], onChange: (event) => { setSaved(''); setForm({ ...form, [name]: number(event.target.value) }) } })
  const open = status.state === 'Running' || status.state === 'Paused'
  const now = status.state === 'Idle' && (status.connected || isIdleAsleep(status))
  async function save(event) {
    event.preventDefault()
    if (await saveBatch(form)) setSaved(now ? 'B has the new settings.' : 'Saved. B gets them when you start a batch.')
  }
  return (
    <form onSubmit={save}>
      <fieldset disabled={open || Boolean(busy)}>
        <div className="fields">
          <Field label="Parts to make" min="1" max="4294967295" {...field('target')} />
          <Field label="Room in the queue" unit="parts" min="1" max="10000" hint="A full queue stops the line with a fault." {...field('capacity')} />
          <Field label="Make one part every" unit="ms" min="10" {...field('cycle_ms')} />
          <Field label="Inspect each part for" unit="ms" min="10" {...field('inspection_ms')} />
        </div>
        <h3>Inspection rule</h3>
        <p className="quiet">B rejects a part when (part number + K) mod N is 0. {rejects(form)}</p>
        <div className="fields">
          <Field label="N" min="1" {...field('n')} />
          <Field label="K" min="0" {...field('k')} />
        </div>
        <button className="main">Save</button> <span className="saved">{saved}</span>
      </fieldset>
      {open && <p className="quiet">Stop the batch to change these.</p>}
    </form>
  )
}

function Stations({ status, stations, setStations, connect, busy }) {
  const locked = Boolean(busy) || ['Running', 'Paused'].includes(status.state) || isUpdating(status)
  const field = (name) => ({ value: stations[name], onChange: (event) => setStations({ ...stations, [name]: event.target.value }) })
  const away = stations.link === 'relay'
  return (
    <form onSubmit={(event) => { event.preventDefault(); connect() }}>
      <fieldset disabled={locked}>
        <h3>Production A</h3>
        <label className="field">USB port<input required maxLength="32" placeholder="COM9" {...field('serial_port')} /></label>
        <h3>Inspection B</h3>
        <label className="field">Where is B?
          <select {...field('link')}><option value="tcp">On the same network</option><option value="relay">On another network, through the internet</option></select>
        </label>
        {!away && (
          <div className="fields">
            <label className="field">Wi-Fi address<input required placeholder="192.168.1.60" {...field('host')} /></label>
            <Field label="TCP port" min="1" max="65535" {...field('port')} />
          </div>
        )}
        <button className="main" disabled={status.mode !== 'production'}>{status.connected ? 'Reconnect' : 'Connect stations'}</button>
      </fieldset>
      {status.mode !== 'production' && <p className="quiet">Switch to Production to connect. Tests use these addresses too.</p>}
    </form>
  )
}

function Sleep({ status, run, busy }) {
  const { idle_s, sensor_failed } = status.power
  const save = (change) => run('Saving…', () => post('/api/power', { idle_s, sensor_failed, ...change }))
  const choices = SLEEP.some(([value]) => value === idle_s) ? SLEEP : [[idle_s, `${idle_s} seconds`], ...SLEEP]
  return (
    <fieldset disabled={Boolean(busy)}>
      <h3>Sleep when there is no work</h3>
      <label className="field">B falls asleep after
        <select value={idle_s} onChange={(event) => save({ idle_s: Number(event.target.value) })}>
          {choices.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
        </select>
        <small>The time counts from the last thing B did. An open batch keeps it awake.</small>
      </label>
      <h3>Sensor</h3>
      <label className="switch"><input type="checkbox" role="switch" checked={sensor_failed} onChange={(event) => save({ sensor_failed: event.target.checked })} />Simulate a sensor failure on B</label>
      <p className="quiet">B sleeps and checks every 15 seconds if the sensor works again. Then the batch continues where it stopped.</p>
    </fieldset>
  )
}

function Firmware({ status, run, busy }) {
  const [file, setFile] = useState(null)
  const { firmware, update } = status
  const ready = status.connected && status.state === 'Idle' && !isUpdating(status)
  const text = !update ? '' : {
    sending: `Sending version ${update.version}`, restarting: `B checked version ${update.version} and restarts`,
    completed: `Done. B went from ${update.from_version} to ${update.version}.`,
  }[update.state] ?? `${update.message}.`
  return (
    <form onSubmit={(event) => { event.preventDefault(); run('Checking the file…', () => post('/api/firmware', file)) }}>
      <h3>Firmware of B</h3>
      <p>{firmware ? `B runs version ${firmware.version}.` : 'Connect the stations to see the version.'}</p>
      <fieldset disabled={Boolean(busy) || !ready}>
        <label className="field">New firmware file<input type="file" accept=".bin" required onChange={(event) => setFile(event.target.files[0])} /></label>
        <button className="main">Update over Wi-Fi</button>
      </fieldset>
      {isUpdating(status) && <progress max={update.size} value={update.sent} />}
      {update && <p className={['failed', 'returned'].includes(update.state) ? 'problem' : 'plan'}>{text}</p>}
      <p className="quiet">If the new firmware does not work, B goes back to the old one by itself. Updates only work from the gateway PC.</p>
    </form>
  )
}

function Sound({ sound, setSound, ownSleepSound, track }) {
  const set = (change) => setSound({ ...sound, ...change })
  return (
    <>
      <h3>While parts are being made</h3>
      <label className="field">Line music
        <select value={['tune', 'off'].includes(sound.music) || !track ? (sound.music === 'off' ? 'off' : 'tune') : 'track'} onChange={(event) => set({ music: event.target.value })}>
          {track && <option value="track">Elevator music</option>}<option value="tune">Built-in tune</option><option value="off">Off</option>
        </select>
      </label>
      <h3>When B falls asleep</h3>
      <label className="switch"><input type="checkbox" role="switch" checked={sound.sleep} onChange={(event) => set({ sleep: event.target.checked })} />Play the sleep sound</label>
      <p className="quiet">{ownSleepSound ? 'Uses your own file from Gateway/static/sounds.' : 'Put your own sleep.mp3 in Gateway/static/sounds to replace the built-in sound.'}</p>
      <label className="field">Volume<input type="range" min="0" max="1" step="0.05" value={sound.volume} onChange={(event) => set({ volume: Number(event.target.value) })} /></label>
      <button type="button" onClick={() => playSleepSound(sound.volume, ownSleepSound)}>Test the sleep sound</button>
    </>
  )
}
