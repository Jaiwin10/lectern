import { useEffect, useRef } from 'react'
import { useCalm } from '../fx/motion'

const HOT = 'a,button,label,summary,[role=slider],select'
/** Things the ring takes the shape of, instead of circling. */
const WRAP = '.btn,.key,.bubble,.pill > a,.pill > button,.pill > .menu > button,.topics > button'

/** The pointer: an exact dot, and a soft bubble around it that takes the shape of what you can press. */
export function Cursor() {
  const calm = useCalm()
  const dot = useRef<HTMLDivElement>(null)
  const ring = useRef<HTMLDivElement>(null)
  const tag = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const d = dot.current, r = ring.current, t = tag.current
    if (calm || !d || !r || !t || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return
    const root = document.documentElement
    // x, y, width, height, corner of the bubble: value, speed, goal
    const s = { x: [0, 0, 0], y: [0, 0, 0], w: [30, 0, 30], h: [30, 0, 30], c: [15, 0, 15] }
    let px = 0, py = 0, at: Element | null = null, hold: HTMLElement | null = null, raf = 0, last = 0, first = true
    const aim = () => {
      if (hold?.isConnected) {
        const b = hold.getBoundingClientRect()
        const grow = 5
        s.w[2] = b.width + grow * 2
        s.h[2] = b.height + grow * 2
        s.x[2] = b.left + b.width / 2 + (px - b.left - b.width / 2) * 0.06
        s.y[2] = b.top + b.height / 2 + (py - b.top - b.height / 2) * 0.1
        s.c[2] = Math.min(parseFloat(getComputedStyle(hold).borderTopLeftRadius) || 0, b.height / 2, b.width / 2) + grow
      } else {
        const hot = !!at?.closest(HOT)
        s.w[2] = s.h[2] = hot ? 46 : 30
        s.c[2] = s.w[2] / 2
        s.x[2] = px
        s.y[2] = py
      }
    }
    const frame = (now: number) => {
      const dt = Math.min(0.032, Math.max(0.001, (now - last) / 1000))
      last = now
      aim()
      let busy = false
      for (const v of Object.values(s)) {
        for (let i = 0; i < 2; i++) { v[1] += ((v[2] - v[0]) * 520 - v[1] * 38) * dt * 0.5; v[0] += v[1] * dt * 0.5 }
        if (Math.abs(v[2] - v[0]) > 0.15 || Math.abs(v[1]) > 3) busy = true
      }
      const w = Math.max(4, s.w[0]), h = Math.max(4, s.h[0])
      r.style.cssText = `width:${w}px;height:${h}px;border-radius:${Math.max(0, s.c[0])}px;transform:translate3d(${s.x[0] - w / 2}px,${s.y[0] - h / 2}px,0)`
      raf = busy ? requestAnimationFrame(frame) : 0
    }
    const wake = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame) } }
    const read = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      root.classList.add('dot-on')
      px = e.clientX
      py = e.clientY
      at = e.target instanceof Element ? e.target : null
      if (first) { first = false; s.x[0] = px; s.y[0] = py }
      const typing = !!at?.closest('input:not([type=checkbox]):not([type=range]),textarea,[contenteditable]')
      hold = at?.closest<HTMLElement>(WRAP) ?? null
      const red = !!(hold?.parentElement ?? at)?.closest('[data-ground=red],[data-ground=night]')
      for (const n of [d, r, t.parentElement!]) {
        n.classList.toggle('away', typing)
        n.classList.toggle('on-red', red)
      }
      d.classList.toggle('inside', !!hold)
      r.classList.toggle('wrap', !!hold)
      d.style.transform = `translate3d(${px}px,${py}px,0)`
      const word = at?.closest<HTMLElement>('[data-cursor]')?.dataset.cursor ?? ''
      if (word) t.textContent = word
      t.parentElement!.classList.toggle('named', !!word)
      t.parentElement!.style.transform = `translate3d(${px}px,${py}px,0)`
      wake()
    }
    const press = () => { s.w[1] -= 420; s.h[1] -= 420; wake() }
    const out = () => [d, r, t.parentElement!].forEach((n) => n.classList.add('away'))
    const scroll = () => { if (hold) wake() }
    addEventListener('pointermove', read, { passive: true })
    addEventListener('pointerdown', press)
    addEventListener('scroll', scroll, { passive: true })
    document.addEventListener('mouseleave', out)
    return () => {
      cancelAnimationFrame(raf)
      root.classList.remove('dot-on')
      removeEventListener('pointermove', read)
      removeEventListener('pointerdown', press)
      removeEventListener('scroll', scroll)
      document.removeEventListener('mouseleave', out)
    }
  }, [calm])

  if (calm) return null
  return (
    <div className="cursor" aria-hidden="true">
      <div className="cur-ring away" ref={ring} />
      <div className="cur-dot away" ref={dot} />
      <div className="cur-tag away"><span ref={tag} /></div>
    </div>
  )
}
