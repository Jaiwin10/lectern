import { useEffect, useRef } from 'react'
import { useGo } from '../fx/go'
import { useCalm } from '../fx/motion'
import { TOPICS } from '../sample'
import { longest } from '../util'
import { Icon } from './Icon'
import { Mark } from './Logo'

const STEP = 360 / TOPICS.length

/** Books around a cylinder. Drag, flick, use the arrows, or tab through. */
export function Carousel() {
  const calm = useCalm()
  const go = useGo()
  const ring = useRef<HTMLDivElement>(null)
  const s = useRef({ a: 0, v: 0, target: null as number | null, drag: false, moved: 0, x: 0, touched: false })

  useEffect(() => {
    const el = ring.current
    if (!el) return
    let raf = 0
    let last = performance.now()
    const books = [...el.children] as HTMLElement[]
    const frame = (now: number) => {
      const dt = Math.min(40, now - last) / 16.7
      last = now
      const m = s.current
      if (m.target !== null) {
        m.a += (m.target - m.a) * (calm ? 1 : 1 - 0.86 ** dt)
        if (Math.abs(m.target - m.a) < 0.05) { m.a = m.target; m.target = null }
      } else if (!m.drag) {
        m.a += m.v * dt
        m.v *= 0.95 ** dt
        if (!m.touched && !calm) m.a -= 0.05 * dt
      }
      el.style.setProperty('--a', `${m.a}deg`)
      books.forEach((b, i) => {
        const facing = Math.cos(((m.a + i * STEP) * Math.PI) / 180)
        b.style.setProperty('--shade', String(Math.max(0, 0.62 * (1 - facing))))
        b.style.pointerEvents = facing > 0.25 ? '' : 'none'
      })
      raf = requestAnimationFrame(frame)
    }
    const io = new IntersectionObserver(([e]) => {
      cancelAnimationFrame(raf)
      if (e.isIntersecting) { last = performance.now(); raf = requestAnimationFrame(frame) }
    })
    io.observe(el.parentElement!)
    return () => { cancelAnimationFrame(raf); io.disconnect() }
  }, [calm])

  const turn = (n: number) => {
    const m = s.current
    m.touched = true
    m.v = 0
    m.target = (Math.round((m.target ?? m.a) / STEP) + n) * STEP
  }
  const face = (i: number) => {
    const m = s.current
    m.touched = true
    m.v = 0
    const want = -i * STEP
    m.target = want + Math.round((m.a - want) / 360) * 360
  }

  return (
    <div className="shelf">
      <div
        className="shelf-view"
        onPointerDown={(e) => { Object.assign(s.current, { drag: true, moved: 0, x: e.clientX, v: 0, target: null, touched: true }) }}
        onPointerMove={(e) => {
          const m = s.current
          if (!m.drag) return
          const dx = e.clientX - m.x
          m.x = e.clientX
          m.moved += Math.abs(dx)
          if (m.moved > 6 && !e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.setPointerCapture(e.pointerId)
          m.a += dx * 0.2
          m.v = m.v * 0.6 + dx * 0.2 * 0.4
        }}
        onPointerUp={() => { s.current.drag = false }}
        onPointerCancel={() => { s.current.drag = false }}
      >
        <div className="shelf-ring" ref={ring}>
          {TOPICS.map((t, i) => (
            <button
              key={t.title}
              type="button"
              className="shelf-book cloth"
              data-ground="red"
              style={{ '--i': i } as React.CSSProperties}
              onFocus={(e) => { if (e.currentTarget.matches(':focus-visible')) face(i) }}
              onClick={(e) => {
                if (e.detail && s.current.moved > 6) return
                go(`/new?topic=${i}`)
              }}
            >
              <span className="t" style={{ '--w': longest(t.title) } as React.CSSProperties}>{t.title}</span>
              <span className="s">{t.subject}</span>
              <Mark size={26} />
            </button>
          ))}
        </div>
      </div>
      <div className="shelf-nav">
        <button className="btn square" onClick={() => turn(1)} aria-label="Previous topic"><Icon name="left" /></button>
        <button className="btn square" onClick={() => turn(-1)} aria-label="Next topic"><Icon name="right" /></button>
      </div>
    </div>
  )
}
