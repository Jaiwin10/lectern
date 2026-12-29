import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { HalftonePrint } from '../fx/halftone'
import { useCalm } from '../fx/motion'

export interface HalftoneHandle { fill: () => void; drain: () => void }

/** Big halftone word. Decorative: the same text is always on the page as real text. */
export const Halftone = forwardRef<HalftoneHandle, { text: string; level?: number; className?: string }>(function Halftone(
  { text, level = 1, className = '' }, ref,
) {
  const calm = useCalm()
  const canvas = useRef<HTMLCanvasElement>(null)
  const print = useRef<HalftonePrint | null>(null)
  const [plain, setPlain] = useState(false)
  const now = useRef({ text, level })
  now.current = { text, level }

  useEffect(() => {
    const c = canvas.current
    if (!c) return
    let p: HalftonePrint
    try {
      p = new HalftonePrint(c, calm, window.innerWidth < 760 ? 20 : 40)
    } catch {
      setPlain(true)
      return
    }
    let dead = false
    const ro = new ResizeObserver(() => p.resize())
    document.fonts.load("800 100px 'Archivo Variable'").catch(() => undefined).then(() => {
      if (dead) return
      p.setText(now.current.text)
      p.setLevel(now.current.level)
      print.current = p
      ro.observe(c)
    })
    return () => { dead = true; ro.disconnect(); p.stop(); print.current = null }
  }, [calm])
  useEffect(() => print.current?.setText(text), [text])
  useEffect(() => print.current?.setLevel(level), [level])
  useImperativeHandle(ref, () => ({
    fill: () => { const c = canvas.current; if (c) print.current?.fill(c.clientWidth * 0.2, c.clientHeight) },
    drain: () => print.current?.drain(),
  }))

  if (plain) return <div className={`halftone plain ${className}`} aria-hidden="true">{text}</div>
  const at = (e: React.PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] as const }
  return (
    <canvas
      ref={canvas}
      className={`halftone ${className}`}
      aria-hidden="true"
      data-cursor="Press"
      onPointerMove={(e) => print.current?.move(...at(e))}
      onPointerDown={(e) => { print.current?.move(...at(e)); print.current?.press(...at(e)) }}
      onPointerLeave={() => print.current?.leave()}
      onPointerUp={(e) => { if (e.pointerType !== 'mouse') print.current?.leave() }}
      onPointerCancel={() => print.current?.leave()}
    />
  )
})
