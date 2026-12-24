import { useState } from 'react'
import { PROTOCOLS } from './describe.js'
import { post } from './gateway.js'

const fixed = (value, digits) => (value == null ? '' : value.toFixed(digits))

export default function Benchmark({ status, stations, busy, run }) {
  const [test, setTest] = useState({ protocol: 'all', payload_bytes: 64, rate: 50, faults: false })
  const { running, current, results } = status.benchmark
  const pick = (name, read = String) => ({ value: test[name], onChange: (event) => setTest({ ...test, [name]: read(event.target.value) }) })
  const seconds = Math.round((500 / test.rate + 2) * (test.protocol === 'all' ? 6 : 1))
  const slowest = Math.max(1, ...results.map((row) => row.median_ms ?? 0))
  const start = (event) => {
    event.preventDefault()
    run('Starting the test…', () => post('/api/benchmark/start', { ...test, serial_port: stations.serial_port, host: stations.host }))
  }
  return (
    <section className="bench">
      <form onSubmit={start}>
        <fieldset disabled={running || Boolean(busy)}>
          <label className="field">Protocol
            <select {...pick('protocol')}><option value="all">All six, one after another</option>{Object.entries(PROTOCOLS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select>
          </label>
          <label className="field">Payload<select {...pick('payload_bytes', Number)}>{[16, 64, 128].map((size) => <option key={size} value={size}>{size} bytes</option>)}</select></label>
          <label className="field">Speed<select {...pick('rate', Number)}>{[10, 50].map((rate) => <option key={rate} value={rate}>{rate} messages per second</option>)}</select></label>
          <label className="switch"><input type="checkbox" role="switch" checked={test.faults} onChange={(event) => setTest({ ...test, faults: event.target.checked })} />Add faults on purpose</label>
        </fieldset>
        {running ? <button type="button" className="stop" disabled={Boolean(busy)} onClick={() => run('Stopping…', () => post('/api/benchmark/stop'))}>Stop test</button>
          : <button className="main" disabled={Boolean(busy)}>Run test</button>}
        <p className="quiet">{busy || (current
          ? `${PROTOCOLS[current.protocol]}${current.total > 1 ? `, test ${current.number} of ${current.total}` : ''}: ${current.sent} of ${current.messages} sent, ${current.replies} replies`
          : `500 messages for each test, about ${seconds} seconds in total.${test.faults ? ' One is skipped, one sent twice, one damaged, and the link is cut once.' : ''}`)}</p>
        {current && <progress max={current.messages} value={current.sent} />}
      </form>
      {results.length === 0 ? <p className="quiet">Results appear here after the first test.</p> : (
        <div className="scroll">
          <table>
            <thead><tr><th>Protocol</th><th>Test</th><th>Typical reply time</th><th className="num">95% within</th><th className="num">On time</th><th className="num">Late</th><th className="num">Lost</th><th className="num">Recovery</th></tr></thead>
            <tbody>
              {[...results].reverse().map((row) => (
                <tr key={row.time_ms}>
                  <td>{PROTOCOLS[row.protocol]}</td>
                  <td className="quiet">{`${row.payload_bytes} bytes, ${row.rate}/s${row.faults ? ', with faults' : ''}`}</td>
                  {row.status === 'completed' ? (
                    <>
                      <td className="bar"><span style={{ width: `${(100 * (row.median_ms ?? 0)) / slowest}%` }} /><b>{fixed(row.median_ms, 1)} ms</b></td>
                      <td className="num">{fixed(row.p95_ms, 1)} ms</td><td className="num">{row.on_time} of {row.sent}</td>
                      <td className="num">{row.late}</td><td className="num">{row.lost}</td><td className="num">{row.faults && row.recovery_s != null ? `${fixed(row.recovery_s, 2)} s` : ''}</td>
                    </>
                  ) : <td className="fail" colSpan="6">{row.error}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
