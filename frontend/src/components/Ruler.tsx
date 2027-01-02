import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { findPassage } from '../fx/mark'
import { sectionsOf, withMinutes } from '../fx/minutes'
import type { Rec } from './Issues'
import { Roll } from './Roll'

/** The lesson as a strip of minutes. Drag along it to move through the lesson, drag a
 *  boundary to give one section time from the next. Dots mark open recommendations. */
export function Ruler({ value, target, recs, paper, active, editable, onChange, onPick }: {
  value: string
  target: number
  recs: Rec[]
  paper: React.RefObject<HTMLElement> | null
  active: string | null
  editable: boolean
  onChange: (text: string) => void
  onPick: (r: Rec) => void
}) {
  const all = useMemo(() => sectionsOf(value), [value])
  const timed = useMemo(() => all.map((s, i) => ({ ...s, i })).filter((s) => s.minutes !== null) as { heading: string; minutes: number; line: number; i: number }[], [all])
  const total = timed.reduce((n, s) => n + s.minutes, 0)
  const track = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState(0)
  const [ticks, setTicks] = useState<{ rec: Rec; at: number }[]>([])
  const drag = useRef<{ from: number; x: number; a: number; b: number; text: string } | null>(null)

  /** Page position of each timed section, plus where the last one ends. */
  const stops = useCallback(() => {
    const el = paper?.current
    if (!el) return null
    const heads = [...el.querySelectorAll('h2')]
    if (heads.length !== all.length) return null
    const y = (n: Element) => n.getBoundingClientRect().top + window.scrollY
    const tops = timed.map((s) => y(heads[s.i]))
    const last = timed[timed.length - 1]
    const after = last && heads[last.i + 1]
    return [...tops, after ? y(after) : el.getBoundingClientRect().bottom + window.scrollY]
  }, [all, timed, paper])
  const toMinute = useCallback((y: number, s: number[]) => {
    let m = 0
    for (let i = 0; i < timed.length; i++) {
      if (y < s[i + 1]) return m + timed[i].minutes * Math.max(0, Math.min(1, (y - s[i]) / (s[i + 1] - s[i])))
      m += timed[i].minutes
    }
    return m
  }, [timed])

  const line = () => 170 // the reading line sits just under the sticky bar
  useEffect(() => {
    let raf = 0
    const read = () => {
      raf = 0
      const s = stops()
      if (s) setAt(toMinute(window.scrollY + line(), s))
    }
    const on = () => { if (!raf) raf = requestAnimationFrame(read) }
    read()
    addEventListener('scroll', on, { passive: true })
    addEventListener('resize', on)
    return () => { cancelAnimationFrame(raf); removeEventListener('scroll', on); removeEventListener('resize', on) }
  }, [stops, toMinute])
  useEffect(() => {
    const s = stops()
    const el = paper?.current
    if (!s || !el) return setTicks([])
    setTicks(recs.filter((r) => r.status === 'open' && r.excerpt).flatMap((rec) => {
      const r = findPassage(el, rec.excerpt)
      return r ? [{ rec, at: toMinute(r.getBoundingClientRect().top + window.scrollY, s) }] : []
    }))
  }, [recs, stops, toMinute, paper])

  if (timed.length < 2 || !total) return null

  const goTo = (minute: number, smooth = false) => {
    const s = stops()
    if (!s) return
    let m = 0
    for (let i = 0; i < timed.length; i++) {
      if (minute <= m + timed[i].minutes || i === timed.length - 1) {
        const f = Math.max(0, Math.min(1, (minute - m) / timed[i].minutes))
        window.scrollTo({ top: s[i] + (s[i + 1] - s[i]) * f - line() + 1, behavior: smooth ? 'smooth' : 'auto' })
        return
      }
      m += timed[i].minutes
    }
  }
  const minuteAt = (x: number) => {
    const r = track.current!.getBoundingClientRect()
    return Math.max(0, Math.min(total, ((x - r.left) / r.width) * total))
  }
  const shift = (i: number, by: number, from = { a: timed[i].minutes, b: timed[i + 1].minutes, text: value }) => {
    const step = Math.max(1 - from.a, Math.min(from.b - 1, by))
    onChange(withMinutes(from.text, [
      { line: timed[i].line, minutes: from.a + step },
      { line: timed[i + 1].line, minutes: from.b - step },
    ]))
  }

  let sum = 0
  return (
    <div className="ruler">
      <div
        className="ruler-track"
        ref={track}
        data-cursor={paper ? 'Drag' : undefined}
        onPointerDown={(e) => {
          if (!paper || e.button !== 0) return
          e.currentTarget.setPointerCapture(e.pointerId)
          goTo(minuteAt(e.clientX))
        }}
        onPointerMove={(e) => { if (paper && e.currentTarget.hasPointerCapture(e.pointerId)) goTo(minuteAt(e.clientX)) }}
      >
        {timed.map((s, i) => {
          const start = sum
          sum += s.minutes
          return (
            <div key={s.line} className={`ruler-part ${paper && at >= start && (at < sum || i === timed.length - 1) ? 'here' : ''}`} style={{ flexGrow: s.minutes }}>
              <b><Roll value={s.minutes} /></b>
              <span>{s.heading}</span>
              {editable && i < timed.length - 1 && (
                <button
                  type="button"
                  className="ruler-grip"
                  role="slider"
                  aria-label={`Minutes for ${s.heading}`}
                  aria-valuemin={1}
                  aria-valuemax={s.minutes + timed[i + 1].minutes - 1}
                  aria-valuenow={s.minutes}
                  aria-valuetext={`${s.minutes} minutes, next section ${timed[i + 1].minutes}`}
                  title="Drag to change the minutes"
                  onKeyDown={(e) => {
                    const by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]
                    if (!by) return
                    e.preventDefault()
                    shift(i, by)
                  }}
                  onPointerDown={(e) => {
                    e.stopPropagation()
                    e.currentTarget.setPointerCapture(e.pointerId)
                    drag.current = { from: i, x: e.clientX, a: s.minutes, b: timed[i + 1].minutes, text: value }
                  }}
                  onPointerMove={(e) => {
                    e.stopPropagation()
                    const d = drag.current
                    if (!d || d.from !== i) return
                    const w = track.current!.getBoundingClientRect().width
                    shift(i, Math.round(((e.clientX - d.x) / w) * total), d)
                  }}
                  onPointerUp={() => { drag.current = null }}
                  onPointerCancel={() => { drag.current = null }}
                />
              )}
            </div>
          )
        })}
        {paper && <i className="ruler-head" style={{ left: `${(at / total) * 100}%` }} />}
      </div>
      {ticks.map(({ rec, at: m }) => (
        <button
          key={rec.layer + rec.id}
          type="button"
          className={`ruler-tick ${rec.severity} ${active === rec.layer + rec.id ? 'on' : ''}`}
          style={{ left: `${(m / total) * 100}%` }}
          aria-label={`Go to: ${rec.problem}`}
          onClick={() => onPick(rec)}
        />
      ))}
      <p className={`ruler-sum ${total > target ? 'bad-text' : ''}`}>
        {total === target ? `${total} minutes` : `${total} of ${target} minutes`}
      </p>
    </div>
  )
}
