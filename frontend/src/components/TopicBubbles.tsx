import { useEffect, useRef } from 'react'
import { type Body, body, burst, step, type World } from '../fx/bodies'
import { useCalm } from '../fx/motion'
import { TOPICS } from '../sample'
import type { GlassHandle } from './Glass'

/** Resting places as shares of the free area to the right (wide) or above (narrow). */
const WIDE = [[0.72, 0.2], [0.9, 0.33], [0.79, 0.44], [0.93, 0.6], [0.7, 0.63], [0.83, 0.75], [0.92, 0.9], [0.71, 0.9], [0.9, 0.12], [0.58, 0.11]]
const NARROW = [[0.2, 0.3], [0.52, 0.24], [0.83, 0.32], [0.33, 0.7], [0.68, 0.72], [0.93, 0.75]]

/** Ready-made topics as glass bubbles. Push them, throw them, press one to use it.
 *  The glass is drawn by the shader; these buttons carry the words and the keyboard. */
export function TopicBubbles({ glass, form, picked, onPick }: {
  glass: React.RefObject<GlassHandle>
  form: React.RefObject<HTMLElement>
  picked: number
  onPick: (i: number) => void
}) {
  const calm = useCalm()
  const box = useRef<HTMLDivElement>(null)
  const now = useRef({ picked, onPick })
  now.current = { picked, onPick }
  const kick = useRef<(i: number) => void>(() => undefined)

  useEffect(() => {
    const el = box.current
    const host = el?.parentElement
    if (!el || !host) return
    const pills = [...el.children] as HTMLElement[]
    const fill: number[] = pills.map((_, i) => (i === now.current.picked ? 1 : 0))
    let list: Body[] = []
    const world: World = { w: 1, h: 1, gravity: 0, pull: 2.2, drag: 1.5, pointer: null, keepOut: [], bounce: 0.5 }
    let raf = 0, last = 0, t = 0, seen = true
    let grab: { i: number; x: number; y: number; px: number; py: number; at: number; moved: number } | null = null

    const layout = () => {
      const r = host.getBoundingClientRect()
      const wide = r.width >= 900
      const spots = wide ? WIDE : NARROW
      world.w = r.width
      world.h = r.height
      const f = form.current?.getBoundingClientRect()
      const free = wide ? r.height : (f ? f.top - r.top : 300)
      const talk = form.current?.querySelector('.say')?.getBoundingClientRect()
      world.keepOut = [{ x0: 0, y0: 0, x1: r.width, y1: 80 }]
      if (f && talk) world.keepOut.push({ x0: 0, y0: talk.top - r.top - (wide ? 8 : 82), x1: wide ? talk.right - r.left + 14 : r.width, y1: r.height + 999 })
      // Leave the big word alone on wide screens; on narrow ones it shares the space.
      if (wide) world.keepOut.push({ x0: 0, y0: 190, x1: r.width * 0.6, y1: r.height + 999 })
      const unit = wide ? Math.max(0.82, Math.min(1.12, r.width / 1440)) : 0.72
      pills.forEach((p, i) => {
        const on = i < spots.length
        p.style.display = on ? '' : 'none'
        if (!on) return
        const [sx, sy] = spots[i]
        const hx = sx * r.width, hy = wide ? 40 + sy * (r.height - 60) : 78 + sy * (free - 190)
        const size = (38 + Math.sqrt(TOPICS[i].short.length) * 11.5) * unit
        if (list[i]) Object.assign(list[i], { hx, hy, r: size })
        else list[i] = body(hx, hy, size, { hx, hy, now: calm ? size : 0.5 })
        p.style.width = p.style.height = `${size * 2}px`
      })
      list = list.slice(0, spots.length)
      place()
      wake()
    }
    const place = () => {
      list.forEach((b, i) => {
        const s = b.now / b.r
        pills[i].style.transform = `translate3d(${b.x - b.r}px,${b.y - b.r}px,0) scale(${s})`
      })
      glass.current?.setBubbles(list.map((b, i) => ({ x: b.x, y: b.y, r: b.now, fill: fill[i] })))
    }
    const frame = (at: number) => {
      const dt = Math.min(0.034, Math.max(0.001, (at - last) / 1000))
      last = at
      t += dt
      step(list, world, dt, (_, i) => [Math.sin(t * 0.42 + i * 2.1) * 13, Math.cos(t * 0.36 + i * 1.7) * 13])
      fill.forEach((v, i) => { fill[i] = v + ((i === now.current.picked ? 1 : 0) - v) * Math.min(1, dt * 9) })
      place()
      raf = seen ? requestAnimationFrame(frame) : 0
    }
    const wake = () => {
      if (calm) {
        list.forEach((b) => { b.now = b.r })
        for (let i = 0; i < 90; i++) step(list, world, 0.03)
        fill.forEach((_, i) => { fill[i] = i === now.current.picked ? 1 : 0 })
        return place()
      }
      if (!raf && seen) { last = performance.now(); raf = requestAnimationFrame(frame) }
    }
    kick.current = (i) => {
      const b = list[i]
      if (b && !calm) { b.rv += b.r * 7; burst(list.filter((x) => x !== b), b.x, b.y, 520, 420) }
      wake()
    }

    const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); else { cancelAnimationFrame(raf); raf = 0 } })
    io.observe(host)
    const ro = new ResizeObserver(layout)
    ro.observe(host)
    if (form.current) ro.observe(form.current)

    const at = (e: PointerEvent) => { const r = host.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] as const }
    const down = (e: PointerEvent) => {
      const i = pills.findIndex((p) => p.contains(e.target as Node))
      if (i < 0 || e.pointerType !== 'mouse' || calm) return
      const [x, y] = at(e)
      grab = { i, x: x - list[i].x, y: y - list[i].y, px: x, py: y, at: performance.now(), moved: 0 }
    }
    const move = (e: PointerEvent) => {
      const [x, y] = at(e)
      const which = pills.findIndex((p) => p.contains(e.target as Node))
      const over = which >= 0
      // A bubble you point at holds still, so it is never a moving target.
      if (!grab && e.pointerType === 'mouse') list.forEach((b, i) => { b.held = i === which; if (b.held) b.vx = b.vy = 0 })
      // The lens tucks away on a topic, so its name stays readable.
      glass.current?.lens(over || grab ? 0.001 : 1)
      world.pointer = e.pointerType === 'mouse' && !over && !grab ? { x, y, r: 60 } : null
      if (!grab) return
      const b = list[grab.i], ms = Math.max(8, performance.now() - grab.at)
      grab.moved += Math.hypot(x - grab.px, y - grab.py)
      if (grab.moved > 6) {
        b.held = true
        b.x = x - grab.x
        b.y = y - grab.y
        b.vx = b.vx * 0.5 + ((x - grab.px) / ms) * 500
        b.vy = b.vy * 0.5 + ((y - grab.py) / ms) * 500
      }
      Object.assign(grab, { px: x, py: y, at: performance.now() })
    }
    const up = () => {
      if (!grab) return
      list[grab.i].held = false
      if (grab.moved > 6) el.dataset.thrown = '1' // swallow the click that follows a throw
      grab = null
      window.setTimeout(() => delete el.dataset.thrown, 0)
    }
    const out = () => { world.pointer = null; if (!grab) list.forEach((b) => { b.held = false }) }
    host.addEventListener('pointerdown', down)
    addEventListener('pointermove', move, { passive: true })
    addEventListener('pointerup', up)
    host.addEventListener('pointerleave', out)
    return () => {
      cancelAnimationFrame(raf)
      io.disconnect()
      ro.disconnect()
      host.removeEventListener('pointerdown', down)
      removeEventListener('pointermove', move)
      removeEventListener('pointerup', up)
      host.removeEventListener('pointerleave', out)
      kick.current = () => undefined
    }
  }, [calm, form, glass])
  useEffect(() => { if (calm) kick.current(picked) }, [picked, calm])

  return (
    <div className="topics" role="group" aria-label="Ready-made topics" ref={box}>
      {TOPICS.map((t, i) => (
        <button
          key={t.title}
          type="button"
          aria-pressed={i === picked}
          data-cursor={i === picked ? undefined : 'Use this'}
          onClick={(e) => {
            if (box.current?.dataset.thrown && e.detail) return
            kick.current(i)
            onPick(i)
          }}
        >
          <span>{t.short}</span>
        </button>
      ))}
    </div>
  )
}
