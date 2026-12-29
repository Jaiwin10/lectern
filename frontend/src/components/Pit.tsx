import { useEffect, useRef } from 'react'
import { type Body, body, burst, step, type World } from '../fx/bodies'
import { useCalm } from '../fx/motion'

/** Glossy bubble sprites, drawn once per size and look. */
const cache = new Map<string, HTMLCanvasElement>()
function sprite(r: number, on: boolean, dark: boolean) {
  const size = Math.max(4, Math.round(r))
  const key = `${size}${on}${dark}`
  const have = cache.get(key)
  if (have) return have
  const s = 2, c = document.createElement('canvas'), d = size * 2 + 4
  c.width = c.height = d * s
  const x = c.getContext('2d')!
  x.scale(s, s)
  const m = d / 2
  const ball = () => { x.beginPath(); x.arc(m, m, size, 0, Math.PI * 2) }
  const g = x.createRadialGradient(m - size * 0.35, m - size * 0.45, size * 0.05, m, m, size * 1.08)
  if (on && dark) { g.addColorStop(0, '#fff'); g.addColorStop(0.5, '#ffeeeb'); g.addColorStop(1, '#eeb4ae') }
  else if (on) { g.addColorStop(0, '#e65a62'); g.addColorStop(0.42, '#a90f28'); g.addColorStop(1, '#4d0311') }
  else if (dark) { g.addColorStop(0, 'rgba(255,205,200,.20)'); g.addColorStop(0.7, 'rgba(255,190,185,.05)'); g.addColorStop(1, 'rgba(255,190,185,.34)') }
  else { g.addColorStop(0, 'rgba(255,255,255,.95)'); g.addColorStop(0.7, 'rgba(255,240,238,.65)'); g.addColorStop(1, 'rgba(190,60,75,.32)') }
  ball()
  x.fillStyle = g
  x.fill()
  x.lineWidth = 1
  x.strokeStyle = on ? 'rgba(40,0,8,.10)' : dark ? 'rgba(255,215,210,.5)' : 'rgba(150,20,42,.42)'
  x.stroke()
  x.save()
  x.translate(m - size * 0.36, m - size * 0.48)
  x.rotate(-0.62)
  x.beginPath()
  x.ellipse(0, 0, size * 0.26, size * 0.12, 0, 0, Math.PI * 2)
  x.fillStyle = `rgba(255,255,255,${on && !dark ? 0.72 : 0.85})`
  x.fill()
  x.restore()
  cache.set(key, c)
  return c
}

/** Every answer as a bubble. The wrong ones are solid and float up; stir them, or press to scatter. */
export function Pit({ wrong, answers, dark = false, label }: { wrong: number; answers: number; dark?: boolean; label: string }) {
  const calm = useCalm()
  const canvas = useRef<HTMLCanvasElement>(null)
  // Big classes would shrink to dust, so past 160 each bubble stands for several answers.
  const per = Math.max(1, Math.ceil(answers / 160))
  const n = Math.max(1, Math.round(answers / per))
  const on = Math.round(wrong / per)
  const now = useRef({ n, on })
  now.current = { n, on }
  const nudge = useRef<() => void>(() => undefined)

  useEffect(() => {
    const c = canvas.current
    const ctx = c?.getContext('2d')
    if (!c || !ctx) return
    let list: Body[] = []
    const world: World = { w: 0, h: 0, gravity: 900, pull: 0, drag: 1.1, pointer: null, keepOut: [], bounce: 0.28 }
    let raf = 0, last = 0, quiet = 0, seen = false, size = 0
    const radius = () => Math.max(6, Math.min(30, Math.sqrt((world.w * world.h * 0.46) / (now.current.n * Math.PI))))
    const draw = () => {
      ctx.clearRect(0, 0, world.w, world.h)
      list.forEach((b, i) => {
        const k = sprite(b.r, i < now.current.on, dark)
        const d = (k.width / 2) * (b.now / Math.max(4, Math.round(b.r)))
        ctx.drawImage(k, b.x - d / 2, b.y - d / 2, d, d)
      })
    }
    /** Without motion: a plain packed grid, wrong ones first. */
    const grid = () => {
      const r = radius() * 0.94, cols = Math.max(1, Math.floor(world.w / (r * 2.3)))
      list.forEach((b, i) => Object.assign(b, { r, now: r, x: r * 1.15 + (i % cols) * r * 2.3, y: r * 1.15 + Math.floor(i / cols) * r * 2.3 }))
      draw()
    }
    const frame = (at: number) => {
      const dt = Math.min(0.03, Math.max(0.001, (at - last) / 1000))
      last = at
      const speed = step(list, world, dt, (b, i) => (i < now.current.on ? [0, b.y > world.h * 0.3 ? -2300 : -1020] : [0, 0]))
      draw()
      quiet = speed < 26 && !world.pointer ? quiet + dt : 0
      raf = seen && quiet < 0.7 ? requestAnimationFrame(frame) : 0
    }
    const wake = () => {
      quiet = 0
      if (calm) return grid()
      if (!raf && seen) { last = performance.now(); raf = requestAnimationFrame(frame) }
    }
    const fill = () => {
      if (!world.w) return // not laid out yet; the first resize fills it
      size = radius()
      // Wrong answers start high and stay afloat; the rest start low and settle.
      while (list.length < now.current.n) {
        const i = list.length, up = i < now.current.on
        const k = up ? i / Math.max(1, now.current.on) : (i - now.current.on) / Math.max(1, now.current.n - now.current.on)
        const lane = (k * 5.3) % 1
        list.push(body(size + lane * Math.max(1, world.w - size * 2), world.h * (up ? 0.05 + 0.28 * Math.random() : 0.5 + 0.45 * Math.random()), size))
      }
      list.length = now.current.n
      list.forEach((b) => { b.r = size })
      wake()
    }
    nudge.current = () => { fill(); if (!calm) list.forEach((b) => { b.vx += (Math.random() - 0.5) * 260; b.rv += 30 }) }
    const fit = () => {
      const w = c.clientWidth, h = c.clientHeight
      if (!w || !h || (w === world.w && h === world.h)) return
      const d = Math.min(window.devicePixelRatio, 2)
      const sx = world.w ? w / world.w : 1
      world.w = w
      world.h = h
      c.width = w * d
      c.height = h * d
      ctx.setTransform(d, 0, 0, d, 0, 0)
      list.forEach((b) => { b.x *= sx })
      fill()
      draw()
    }
    const ro = new ResizeObserver(fit)
    ro.observe(c)
    const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake() }, { threshold: 0.25 })
    io.observe(c)
    const at = (e: PointerEvent) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] as const }
    const move = (e: PointerEvent) => { const [x, y] = at(e); world.pointer = { x, y, r: 46 }; wake() }
    const leave = () => { world.pointer = null }
    const down = (e: PointerEvent) => { if (!calm) { burst(list, ...at(e), 1500, 240); wake() } }
    c.addEventListener('pointermove', move, { passive: true })
    c.addEventListener('pointerleave', leave)
    c.addEventListener('pointercancel', leave)
    c.addEventListener('pointerdown', down)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      io.disconnect()
      c.removeEventListener('pointermove', move)
      c.removeEventListener('pointerleave', leave)
      c.removeEventListener('pointercancel', leave)
      c.removeEventListener('pointerdown', down)
      nudge.current = () => undefined
    }
  }, [calm, dark])
  useEffect(() => nudge.current(), [n, on])

  return (
    <div className="pit">
      <canvas ref={canvas} role="img" aria-label={label} data-cursor="Stir" />
      {per > 1 && <small>Each bubble is about {per} answers</small>}
    </div>
  )
}
