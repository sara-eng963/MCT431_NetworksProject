/* The dashboard's own sounds, made in the browser. No files and no internet needed. */
let context

function audio() {
  context ??= new AudioContext()
  if (context.state === 'suspended') context.resume()
  return context
}

/* Browsers allow sound only after the first click on the page. */
export function unlockSound() {
  audio()
}

function note(out, { at, length, from, to = from, type = 'square', level = 0.2, wobble = 0 }) {
  const ctx = out.context
  const tone = ctx.createOscillator(), volume = ctx.createGain()
  tone.type = type
  tone.frequency.setValueAtTime(from, at)
  if (to !== from) tone.frequency.exponentialRampToValueAtTime(to, at + length)
  if (wobble) {
    const shake = ctx.createOscillator(), depth = ctx.createGain()
    shake.frequency.value = 11
    depth.gain.value = wobble
    shake.connect(depth).connect(tone.frequency)
    shake.start(at)
    shake.stop(at + length)
  }
  volume.gain.setValueAtTime(0, at)
  volume.gain.linearRampToValueAtTime(level, at + 0.008)
  volume.gain.exponentialRampToValueAtTime(0.001, at + length)
  tone.connect(volume).connect(out)
  tone.start(at)
  tone.stop(at + length + 0.02)
}

/* An original "lost a life" tune in old game-console style. */
function playSleepTune(volume) {
  const ctx = audio(), out = ctx.createGain()
  out.gain.value = volume
  out.connect(ctx.destination)
  const start = ctx.currentTime + 0.05
  note(out, { at: start, length: 0.16, from: 330, to: 990 })
  ;[784, 622, 740, 587, 466].forEach((from, i) => note(out, { at: start + 0.42 + i * 0.13, length: 0.15, from }))
  note(out, { at: start + 1.12, length: 0.75, from: 392, to: 98, wobble: 14 })
  note(out, { at: start + 1.9, length: 0.28, from: 82, to: 41, type: 'triangle', level: 0.5 })
}

/* file: the team's own sound from Gateway/static/sounds, if there is one */
export function playSleepSound(volume, file) {
  if (!file) return playSleepTune(volume)
  const own = new Audio(`/sounds/${file}`)
  own.volume = volume
  own.play().catch(() => playSleepTune(volume))
}

/* A calm original loop for when there is no internet. Returns { stop, setVolume }. */
export function startLineTune(volume) {
  const ctx = audio(), out = ctx.createGain()
  out.gain.value = volume
  out.connect(ctx.destination)
  const BEAT = 0.42
  const chords = [[220, 277.2, 329.6, 415.3], [185, 220, 277.2, 329.6], [246.9, 293.7, 370, 440], [164.8, 246.9, 293.7, 415.3]]
  const melody = [659, 0, 554, 494, 0, 440, 494, 0, 587, 0, 554, 440, 0, 494, 415, 0]
  let bar = 0, next = ctx.currentTime + 0.1
  const schedule = () => {
    while (next < ctx.currentTime + 1) {
      const chord = chords[bar % 4]
      note(out, { at: next, length: BEAT * 1.6, from: chord[0] / 2, type: 'triangle', level: 0.3 })
      note(out, { at: next + BEAT * 2.5, length: BEAT * 1.2, from: chord[2] / 2, type: 'triangle', level: 0.22 })
      for (const beat of [0.5, 1.5, 3]) for (const from of chord) note(out, { at: next + beat * BEAT, length: 0.5, from, type: 'sine', level: 0.07 })
      melody.slice((bar % 4) * 4, (bar % 4) * 4 + 4).forEach((from, i) => from && note(out, { at: next + i * BEAT, length: 0.6, from, type: 'sine', level: 0.12 }))
      next += BEAT * 4
      bar++
    }
  }
  schedule()
  const timer = setInterval(schedule, 300)
  return {
    stop() { clearInterval(timer); out.gain.setTargetAtTime(0, ctx.currentTime, 0.1); setTimeout(() => out.disconnect(), 800) },
    setVolume(level) { out.gain.setTargetAtTime(level, ctx.currentTime, 0.05) },
  }
}
