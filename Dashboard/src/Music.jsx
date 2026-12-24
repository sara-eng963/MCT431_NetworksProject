import { useEffect, useRef } from 'react'
import { startLineTune } from './sounds.js'

function Track({ file, playing, volume }) {
  const track = useRef(null)
  useEffect(() => {
    const audio = new Audio(`/sounds/${file}`)
    audio.loop = true
    track.current = audio
    return () => audio.pause()
  }, [file])
  useEffect(() => { track.current.volume = volume }, [file, volume])
  useEffect(() => {
    if (playing) track.current.play().catch(() => {})
    else track.current.pause()
  }, [file, playing])
  return null
}

function Tune({ playing, volume }) {
  const tune = useRef(null)
  useEffect(() => {
    if (!playing) return
    tune.current = startLineTune(volume)
    return () => { tune.current.stop(); tune.current = null }
  }, [playing])
  useEffect(() => { tune.current?.setVolume(volume) }, [volume])
  return null
}

/* Music only while parts are being made. A paused batch pauses the track at the same place. */
export default function Music({ source, file, volume, playing }) {
  if (source === 'off') return null
  return source === 'tune' || !file ? <Tune playing={playing} volume={volume} /> : <Track file={file} playing={playing} volume={volume} />
}
