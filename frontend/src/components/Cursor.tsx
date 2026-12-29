import { useEffect, useRef } from 'react'
import { useCalm } from '../fx/motion'

/** The pointer is one halftone dot. It opens into a ring on things you can press and
 *  names the gesture (Drag, Roll, Find) where that is not obvious. No trail, no lag. */
export function Cursor() {
  const calm = useCalm()
  const box = useRef<HTMLDivElement>(null)
  const dot = useRef<HTMLElement>(null)
  const tag = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const el = box.current, d = dot.current, t = tag.current
    if (calm || !el || !d || !t || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return
    const root = document.documentElement
    let lx = 0, ly = 0, settle = 0
    const read = (at: Element | null) => {
      const typing = !!at?.closest('input:not([type=checkbox]),textarea,[contenteditable]')
      el.classList.toggle('away', typing)
      el.classList.toggle('hot', !!at?.closest('a,button,label,summary,[role=slider],[role=option]'))
      el.classList.toggle('on-red', !!at?.closest('[data-ground=red],.btn.primary'))
      const word = at?.closest<HTMLElement>('[data-cursor]')?.dataset.cursor ?? ''
      if (word) t.textContent = word
      el.classList.toggle('named', !!word)
    }
    const move = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      root.classList.add('dot-on')
      el.style.transform = `translate3d(${e.clientX}px,${e.clientY}px,0)`
      const vx = e.clientX - lx, vy = e.clientY - ly, v = Math.min(0.55, Math.hypot(vx, vy) / 90)
      lx = e.clientX
      ly = e.clientY
      d.style.transform = `rotate(${Math.atan2(vy, vx)}rad) scale(${1 + v},${1 - v * 0.5})`
      window.clearTimeout(settle)
      settle = window.setTimeout(() => { d.style.transform = '' }, 50)
      read(e.target instanceof Element ? e.target : null)
    }
    const down = () => el.classList.add('down')
    const up = () => el.classList.remove('down')
    const out = () => el.classList.add('away')
    addEventListener('pointermove', move, { passive: true })
    addEventListener('pointerdown', down)
    addEventListener('pointerup', up)
    document.addEventListener('mouseleave', out)
    return () => {
      window.clearTimeout(settle)
      root.classList.remove('dot-on')
      removeEventListener('pointermove', move)
      removeEventListener('pointerdown', down)
      removeEventListener('pointerup', up)
      document.removeEventListener('mouseleave', out)
    }
  }, [calm])

  if (calm) return null
  return (
    <div className="cursor away" ref={box} aria-hidden="true">
      <i ref={dot} />
      <span ref={tag} />
    </div>
  )
}
