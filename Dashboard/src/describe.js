/* What the operator reads for each situation. */

export const PROTOCOLS = {
  'usb-serial': 'USB serial', tcp: 'TCP', udp: 'UDP', 'mqtt-q0': 'MQTT QoS 0', 'mqtt-q1': 'MQTT QoS 1', 'modbus-tcp': 'Modbus TCP',
}

export const isUpdating = (s) => ['sending', 'restarting'].includes(s.update?.state)
export const isIdleAsleep = (s) => s.asleep?.reason === 'idle'

/* Errors from Windows and Python, in words that say what to do. */
export function plain(reason) {
  const port = reason.match(/COM\d+/i)?.[0]
  if (/could not open port/i.test(reason)) {
    return /denied/i.test(reason) ? `USB port ${port} is used by another program. Close it, then connect again`
      : `There is no board on USB port ${port}. Check the cable, or choose the port in Settings`
  }
  if (/did not return a valid status/i.test(reason)) return 'The board on this USB port is not Production A. Choose the other port in Settings'
  if (/timed out|unreachable|refused|10060|10061|10065/i.test(reason)) return 'B did not answer. Check that it has power and is on the same network'
  if (/queue full/i.test(reason)) return 'The queue is full, so the line stopped. Make parts slower or allow more room'
  return reason.replace(/\.$/, '')
}

/* Can Stop clear this fault, or do the stations have to be connected first? */
export const canStop = (s) => s.connected || s.returning || Boolean(s.asleep)

/* lamp: which light of the tower is on */
export function describeState(s) {
  const target = s.config.target
  if (s.mode === 'benchmark') {
    return s.benchmark.running
      ? { word: 'Testing', lamp: 'green', text: 'The gateway is sending test records.' }
      : { word: 'Ready', lamp: 'blue', text: 'Choose a protocol and run a test.' }
  }
  if (isUpdating(s)) return { word: s.state, lamp: 'yellow', text: 'B is getting new firmware. Wait until it finishes.' }
  if (s.waking) return { word: s.state, lamp: 'blue', text: 'Looking for B. If it sleeps, this can take 45 seconds.' }
  if (s.batch_waits) {
    const next = s.power.sensor_failed ? 'Repair the sensor in Settings and the batch continues by itself.' : 'The batch continues by itself when B is back.'
    return { word: 'Fault', lamp: 'red', text: `${plain(s.fault)}. ${s.inspected} of ${target} parts are done. ${next}` }
  }
  if (s.state === 'Fault') {
    const next = s.power.sensor_failed ? 'Repair the sensor in Settings, then press Stop.'
      : s.returning ? 'The gateway keeps trying to reach B.' : canStop(s) ? 'Press Stop to clear it, then start a new batch.' : ''
    return { word: 'Fault', lamp: 'red', text: `${plain(s.fault)}. ${next}` }
  }
  if (s.state === 'Running') return { word: 'Running', lamp: 'green', text: `${s.inspected} of ${target} parts are inspected.` }
  if (s.state === 'Paused') return { word: 'Paused', lamp: 'yellow', text: `The batch waits at ${s.inspected} of ${target} parts.` }
  if (isIdleAsleep(s)) return { word: 'Idle', lamp: 'blue', text: 'B is asleep to save power. Starting a batch wakes it.' }
  if (!s.connected) return { word: 'Idle', lamp: null, text: 'The stations are not connected yet.' }
  if (s.outcome === 'Completed') {
    return { word: 'Idle', lamp: 'blue', text: `Batch complete: ${s.accepted} accepted and ${s.rejected} rejected.` }
  }
  if (s.outcome === 'Aborted') return { word: 'Idle', lamp: 'blue', text: 'The batch was stopped before it was complete.' }
  return { word: 'Idle', lamp: 'blue', text: 'Both stations are ready.' }
}

export function describeB(s) {
  if (s.waking) return s.asleep ? 'Waking up' : 'Looking for it'
  if (s.asleep) return s.asleep.reason === 'sensor' ? 'Asleep, sensor failed' : 'Asleep'
  if (s.returning) return 'Cannot be reached'
  return s.connected ? 'Awake' : 'Not connected'
}

const ACTIONS = { configure: 'Send batch settings', start: 'Start', pause: 'Pause', resume: 'Resume', stop: 'Stop' }
const FROM = { mqtt: ' over MQTT', recovery: ' by the gateway' }

function sentence(event) {
  const version = event.version
  switch (event.event) {
    case 'connected': return 'Both stations connected'
    case 'batch_completed': return `Batch complete: ${event.accepted} accepted, ${event.rejected} rejected`
    case 'fault': return `Fault: ${plain(event.reason)}`
    case 'batch_continued': return `Batch continues at part ${event.inspected + 1} of ${event.target}`
    case 'inspector_asleep': return event.reason
    case 'inspector_back': return 'B is back'
    case 'sleep_settings': return event.sensor_failed ? 'Sensor failure switched on'
      : `Sleep settings saved: ${event.idle_s ? `after ${event.idle_s} s without work` : 'never'}`
    case 'mode_changed': return event.mode === 'benchmark' ? 'Switched to benchmarking' : 'Switched to production'
    case 'signed_in': return `Operator signed in from ${event.address}`
    case 'sign_in_refused': return `Sign-in refused from ${event.address}`
    case 'command_rejected': return `${ACTIONS[event.action] ?? 'Command'} refused: ${plain(event.reason)}`
    case 'benchmark_started': return `${PROTOCOLS[event.protocol]} test started`
    case 'benchmark_completed': return `${PROTOCOLS[event.protocol]} test finished: ${event.on_time} of ${event.sent} on time`
    case 'benchmark_stopped': return `${PROTOCOLS[event.protocol]} test stopped`
    case 'benchmark_failed': return `${PROTOCOLS[event.protocol]} test failed: ${event.reason}`
    case 'firmware_update_started': return `Sending firmware ${version} to B`
    case 'firmware_update_retry': return `Firmware update starts over: ${event.reason}`
    case 'firmware_update_restarting': return `B has firmware ${version} and restarts`
    case 'firmware_update_completed': return `B now runs firmware ${version}`
    default: return event.event.replaceAll('_', ' ') + (event.reason ? `: ${event.reason}` : '')
  }
}

const STEPS = { command_delivery: 0, command_acceptance: 1, command_completion: 2 }

/* A command is one line with its three separate steps: delivered, accepted, completed. */
export function toLog(events) {
  const lines = [], commands = new Map()
  for (const event of events) {
    const step = STEPS[event.event]
    if (step === undefined) {
      const bad = /fault|refused|rejected|failed|returned/.test(event.event)
      lines.push({ key: event.monotonic_ns, time: event.time_ns / 1e6, text: sentence(event), bad })
      continue
    }
    const id = event.cmd_id
    if (!commands.has(id)) {
      const line = { key: `c${id}`, time: event.time_ns / 1e6, id, text: ACTIONS[event.action] + (FROM[event.source] ?? ''), steps: [false, false, false] }
      commands.set(id, line)
      lines.push(line)
    }
    commands.get(id).steps[step] = true
  }
  return lines.reverse()
}
