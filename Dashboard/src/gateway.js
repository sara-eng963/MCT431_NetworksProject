import { useEffect, useRef, useState } from 'react'

export async function request(method, path, body) {
  const file = body instanceof Blob
  const reply = await fetch(path, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': file ? 'application/octet-stream' : 'application/json' },
    body: body === undefined || file ? body : JSON.stringify(body),
  })
  const data = await reply.json().catch(() => ({}))
  if (!reply.ok) {
    const detail = data.detail
    const text = Array.isArray(detail) ? detail.map((item) => item.msg).join('. ') : detail
    throw new Error(text || `The gateway answered with error ${reply.status}`)
  }
  return data
}

export const post = (path, body = {}) => request('POST', path, body)

/* Every command gets its own number first, so the same press can never run twice. */
export async function command(action, values = {}) {
  const { cmd_id } = await post('/api/command-id')
  return post('/api/command', { cmd_id, action, values })
}

const PART_EVENTS = new Set(['part_queued', 'inspection_completed'])

/* Live status, five times a second. Also keeps the events that the gateway has already dropped. */
export function useLiveStatus(enabled, onSignedOut) {
  const [status, setStatus] = useState(null)
  const [online, setOnline] = useState(false)
  const [events, setEvents] = useState([])
  const signedOut = useRef(onSignedOut)
  signedOut.current = onSignedOut

  useEffect(() => {
    if (!enabled) { setStatus(null); setEvents([]); return }
    let socket, timer, closed = false
    const open = () => {
      socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/status`)
      socket.onmessage = (message) => {
        const next = JSON.parse(message.data)
        setOnline(true)
        setStatus(next)
        setEvents((known) => {
          const last = known.length ? known[known.length - 1].monotonic_ns : 0
          const fresh = next.events.filter((event) => event.monotonic_ns > last && !PART_EVENTS.has(event.event))
          return fresh.length ? [...known, ...fresh].slice(-300) : known
        })
      }
      socket.onclose = (event) => {
        if (closed) return
        setOnline(false)
        if (event.code === 4401) signedOut.current()
        else timer = setTimeout(open, 1500)
      }
    }
    open()
    return () => { closed = true; clearTimeout(timer); socket.close() }
  }, [enabled])

  return { status, online, events }
}
