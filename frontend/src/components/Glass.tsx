import { useEffect, useRef, useState } from 'react'
import { GlassPane } from '../fx/glass'
import { useCalm } from '../fx/motion'

/** Fills its parent with live fluted glass and listens to the pointer over the whole parent.
 *  Decorative: any `text` is also on the page as real text. */
export function Glass({ text = '', clear = 0, foot, top = 0, seed, dim }: {
  text?: string
  clear?: number
  /** Content laid over the bottom. The gradient stays dark there and `text` sits above it. */
  foot?: React.RefObject<HTMLElement>
  top?: number
  seed?: number
  /** Below 1 for a darker pane, where text sits anywhere on it. */
  dim?: number
}) {
  const calm = useCalm()
  const canvas = useRef<HTMLCanvasElement>(null)
  const pane = useRef<GlassPane | null>(null)
  const [plain, setPlain] = useState(false)
  const now = useRef({ text, clear })
  now.current = { text, clear }

  useEffect(() => {
    const c = canvas.current
    const host = c?.parentElement
    if (!c || !host) return
    let g: GlassPane
    try {
      g = new GlassPane(c, { still: calm, margin: window.innerWidth < 760 ? 20 : 40, top, seed, dim })
    } catch {
      setPlain(true)
      return
    }
    let dead = false
    const fit = () => g.resize(foot?.current?.offsetHeight ?? 0)
    const ro = new ResizeObserver(fit)
    document.fonts.load("600 100px 'Familjen Grotesk Variable'").catch(() => undefined).then(() => {
      if (dead) return
      g.setText(now.current.text)
      g.setClear(now.current.clear)
      pane.current = g
      fit()
      g.arrive()
      ro.observe(c)
      if (foot?.current) ro.observe(foot.current)
    })
    const at = (e: PointerEvent) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] as const }
    const move = (e: PointerEvent) => g.move(...at(e))
    const down = (e: PointerEvent) => { g.move(...at(e)); g.press(at(e)[0]) }
    const leave = () => g.leave()
    const up = (e: PointerEvent) => { if (e.pointerType !== 'mouse') g.leave() }
    host.addEventListener('pointermove', move, { passive: true })
    host.addEventListener('pointerdown', down)
    host.addEventListener('pointerleave', leave)
    host.addEventListener('pointercancel', leave)
    host.addEventListener('pointerup', up)
    return () => {
      dead = true
      ro.disconnect()
      g.stop()
      pane.current = null
      host.removeEventListener('pointermove', move)
      host.removeEventListener('pointerdown', down)
      host.removeEventListener('pointerleave', leave)
      host.removeEventListener('pointercancel', leave)
      host.removeEventListener('pointerup', up)
    }
  }, [calm, foot, top, seed, dim])
  useEffect(() => pane.current?.setText(text), [text])
  useEffect(() => pane.current?.setClear(clear), [clear])

  if (plain) return <div className="glass plain" aria-hidden="true">{text}</div>
  return <canvas ref={canvas} className="glass" aria-hidden="true" />
}
