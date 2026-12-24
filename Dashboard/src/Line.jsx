import { useEffect, useRef, useState } from 'react'

/* The factory floor. Every box is a real part of the batch, and its place on the line is its real status. */

const BELT = 214, SLOT = 50, FIRST_SLOT = 604, SHOWN = 8
const LEAVE_MS = 1500

/* Parts that just got their verdict stay on screen until they are in a crate. */
function useLeaving(parts) {
  const [leaving, setLeaving] = useState([])
  const seen = useRef(null)
  useEffect(() => {
    const done = parts.filter((part) => part.verdict)
    if (!seen.current) { seen.current = new Set(done.map((part) => part.part_id)); return }
    const fresh = done.filter((part) => !seen.current.has(part.part_id))
    if (!fresh.length) return
    fresh.forEach((part) => seen.current.add(part.part_id))
    setLeaving((now) => [...now, ...fresh])
    const ids = new Set(fresh.map((part) => part.part_id))
    setTimeout(() => setLeaving((now) => now.filter((part) => !ids.has(part.part_id))), LEAVE_MS)
  }, [parts])
  return leaving
}

function Box({ part, x, className = '' }) {
  const mark = part.verdict === 'PASS' ? 'M-8 1 l6 6 l11 -13' : part.verdict === 'FAIL' ? 'M-7 -6 l14 13 M7 -6 l-14 13' : null
  return (
    <g className={`box ${className}`} style={x === undefined ? undefined : { transform: `translate(${x}px, ${BELT}px)` }}>
      <rect x="-20" y="-38" width="40" height="38" rx="4" />
      <path className="box-tape" d="M-20 -29 h40" />
      {mark ? <path className="box-mark" d={mark} transform="translate(0 -15)" /> : <text y="-10">{String(part.part_id).slice(-4)}</text>}
    </g>
  )
}

function Belt({ x, width }) {
  return (
    <g transform={`translate(${x} ${BELT})`}>
      <path className="leg" d={`M30 16 v84 M${width - 30} 16 v84`} />
      <rect className="belt" width={width} height="22" rx="11" />
      <path className="belt-marks" d={`M12 4 H${width - 12}`} />
      <path className="belt-marks back" d={`M${width - 12} 18 H12`} />
    </g>
  )
}

function Tower({ lamp }) {
  return (
    <g transform="translate(66 28)" className="tower" data-lamp={lamp ?? 'none'}>
      <rect className="tower-pole" x="-4" y="66" width="8" height="24" />
      {['red', 'yellow', 'green', 'blue'].map((colour, i) => (
        <rect key={colour} className={`lamp lamp-${colour}`} x="-13" y={i * 17} width="26" height="16" rx={i ? 2 : 5} />
      ))}
    </g>
  )
}

function Crate({ x, count, label, kind }) {
  return (
    <g transform={`translate(${x} 0)`} className={`crate ${kind}`}>
      <path d="M-52 262 h104 l-7 56 h-90 z" />
      <text className="crate-count" y="301">{count}</text>
      <text className="floor-label" y="342">{label}</text>
    </g>
  )
}

export default function Line({ status, lamp }) {
  const { parts, produced, waiting, inflight, config, state } = status
  const leaving = useLeaving(parts)
  const running = state === 'Running'
  const queued = state === 'Idle' ? [] : parts.filter((part) => part.status === 'Queued')
  const inside = parts.find((part) => part.part_id === inflight && !part.verdict)
  const asleep = Boolean(status.asleep)
  const moving = running ? 'moving' : ''
  const summary = `${produced} parts made, ${waiting} waiting, ${status.accepted} accepted, ${status.rejected} rejected`

  return (
    <div className="floor" tabIndex="0" role="img" aria-label={`Production line. ${summary}`}>
      <svg viewBox="0 0 1200 360" className={`line ${moving} ${asleep ? 'asleep' : ''}`} aria-hidden="true">
        <rect className="wall-low" y="120" width="1200" height="186" />
        <rect className="ground" y="306" width="1200" height="54" />
        <path className="ground-line" d="M0 313 H1200" />

        <rect className="scan-room" x="684" y="168" width="108" height="48" />
        <Belt x={196} width={470} />
        <Belt x={806} width={256} />

        <g className="boxes">
          {queued.slice(0, SHOWN).map((part, i) => <Box key={part.part_id} part={part} x={FIRST_SLOT - i * SLOT} className="entering" />)}
          {inside && <Box key={inside.part_id} part={inside} x={736} />}
          {leaving.map((part) => <Box key={part.part_id} part={part} className={part.verdict === 'PASS' ? 'passed' : 'failed'} />)}
        </g>

        <g className="machine">
          <Tower lamp={lamp} />
          <rect className="machine-body" x="30" y="116" width="180" height="190" rx="10" />
          <rect className="machine-window" x="52" y="138" width="136" height="62" rx="5" />
          <g key={produced} className={running && produced ? 'press stamping' : 'press'}>
            <rect x="111" y="138" width="18" height="22" />
            <rect x="96" y="160" width="48" height="12" rx="2" />
          </g>
          <rect className="machine-mouth" x="186" y="172" width="26" height="46" rx="3" />
          <text className="machine-count" x="120" y="246">{produced}</text>
          <text className="machine-name" x="120" y="270">parts made</text>
        </g>

        <g className="machine booth">
          <path className="machine-body" d="M650 306 V122 a14 14 0 0 1 14 -14 h148 a14 14 0 0 1 14 14 V306 h-34 V170 h-108 V306 z" />
          <rect className="machine-window" x="676" y="124" width="124" height="34" rx="5" />
          {asleep ? <path className="eyes" d="M704 140 q9 8 18 0 M754 140 q9 8 18 0" /> : (
            <g className={inside && running ? 'eyes looking' : 'eyes'}><circle cx="713" cy="141" r="7" /><circle cx="763" cy="141" r="7" /></g>
          )}
          {inside && !asleep && state !== 'Fault' && <path className="beam" d="M736 170 L704 214 H768 Z" />}
          {asleep && <g className="snore"><text x="820" y="96">z</text><text x="836" y="78">z</text><text x="856" y="56">z</text></g>}
        </g>

        <path className="chute" d="M872 236 h72 l-8 26 h-56 z" />
        <Crate x={908} count={status.rejected} label="Rejected" kind="reject" />
        <Crate x={1112} count={status.accepted} label="Accepted" kind="accept" />

        <text className="floor-label" x="120" y="342">Production A</text>
        <text className="floor-label" x="430" y="342">{`${waiting} waiting${config.capacity ? `, room for ${config.capacity}` : ''}`}</text>
        <text className="floor-label" x="738" y="342">Inspection B</text>
        {waiting > SHOWN && <text className="more" x="236" y="164">{`${waiting - SHOWN} more`}</text>}
      </svg>
    </div>
  )
}
