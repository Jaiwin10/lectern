import { useEffect, useRef } from 'react'
import { useCalm } from '../fx/motion'

const clampIndex = (i: number, n: number) => ((i % n) + n) % n

/** A cylinder you roll with the pointer, a flick or the arrow keys. It always stops on an item. */
export function Drum({ items, index, onPick, label }: { items: string[]; index: number; onPick: (i: number) => void; label: string }) {
  const calm = useCalm()
  const n = items.length
  const box = useRef<HTMLDivElement>(null)
  const s = useRef({ a: index, v: 0, target: index as number | null, drag: false, y: 0, moved: 0, shown: index, raf: 0, last: 0 })
  const pick = useRef(onPick)
  pick.current = onPick

  const paint = () => {
    const m = s.current
    ;[...(box.current?.querySelectorAll<HTMLElement>('[role=option]') ?? [])].forEach((el, i) => {
      let d = clampIndex(i - m.a, n)
      if (d > n / 2) d -= n
      el.style.transform = `rotateX(${-d * 18}deg) translateZ(150px)`
      el.style.opacity = String(Math.max(0, 1 - Math.abs(d) / 3.4))
      el.style.visibility = Math.abs(d) < 3.4 ? 'visible' : 'hidden'
    })
    const at = clampIndex(Math.round(m.a), n)
    if (at !== m.shown) { m.shown = at; pick.current(at) }
  }
  const frame = (now: number) => {
    const m = s.current
    const dt = Math.max(0, Math.min(40, now - m.last)) / 16.7
    m.last = now
    if (!m.drag) {
      if (m.target === null) {
        m.a += m.v * dt
        m.v *= 0.93 ** dt
        if (Math.abs(m.v) < 0.03) m.target = Math.round(m.a)
      } else m.a += (m.target - m.a) * (calm ? 1 : 1 - 0.76 ** dt)
    }
    paint()
    const done = !m.drag && m.target !== null && Math.abs(m.target - m.a) < 0.003
    if (done) { m.a = m.target!; paint() }
    m.raf = done ? 0 : requestAnimationFrame(frame)
  }
  const wake = () => { const m = s.current; if (!m.raf) { m.last = performance.now(); m.raf = requestAnimationFrame(frame) } }
  useEffect(() => { paint(); return () => { cancelAnimationFrame(s.current.raf); s.current.raf = 0 } }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const go = (to: number) => { s.current.v = 0; s.current.target = to; wake() }
  const near = (i: number) => { const m = s.current; const base = Math.round(m.a); let d = clampIndex(i - base, n); if (d > n / 2) d -= n; go(base + d) }

  return (
    <div
      ref={box}
      className="drum"
      role="listbox"
      aria-label={label}
      aria-activedescendant={`drum-${index}`}
      tabIndex={0}
      data-cursor="Roll"
      onKeyDown={(e) => {
        const by = { ArrowDown: 1, ArrowUp: -1 }[e.key]
        if (!by) return
        e.preventDefault()
        go(Math.round(s.current.target ?? s.current.a) + by)
      }}
      onPointerDown={(e) => {
        Object.assign(s.current, { drag: true, moved: 0, y: e.clientY, v: 0, target: null })
        e.currentTarget.setPointerCapture(e.pointerId)
        wake()
      }}
      onPointerMove={(e) => {
        const m = s.current
        if (!m.drag) return
        const d = (m.y - e.clientY) / 48
        m.y = e.clientY
        m.moved += Math.abs(d)
        m.a += d
        m.v = m.v * 0.5 + d * 0.5
      }}
      onPointerUp={(e) => {
        const m = s.current
        m.drag = false
        if (m.moved > 0.1) return
        // A plain click rolls to the line that was clicked.
        const hit = document.elementsFromPoint(e.clientX, e.clientY).find((x) => x.getAttribute('role') === 'option')
        if (hit) near(Number(hit.id.slice(5)))
        else m.target = Math.round(m.a)
      }}
      onPointerCancel={() => { s.current.drag = false; s.current.target = Math.round(s.current.a) }}
    >
      <div className="drum-body">
        {items.map((t, i) => (
          <div key={t} id={`drum-${i}`} role="option" aria-selected={i === index}>
            {t}
          </div>
        ))}
      </div>
    </div>
  )
}
