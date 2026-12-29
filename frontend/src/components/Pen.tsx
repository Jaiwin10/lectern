import { useEffect, useRef } from 'react'
import { useCalm } from '../fx/motion'

const HOT = 'a,button,summary,label,[role=button],[data-hot]'
const RED = '[data-ground=red],.btn.primary'

/** The cursor: a marking pen that leaves drying ink. The tip is the exact click point. */
export function Pen() {
  const calm = useCalm()
  const pen = useRef<HTMLDivElement>(null)
  const ink = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const el = pen.current
    const c = ink.current
    const ctx = c?.getContext('2d')
    if (calm || !el || !c || !ctx || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return
    const root = document.documentElement
    const pts: { x: number; y: number; t: number; red: boolean; gap: boolean }[] = []
    const blots: { x: number; y: number; t: number; red: boolean }[] = []
    let x = -100, y = -100, vx = 0, tilt = 0, tiltV = 0, raf = 0, down = false, gap = true, onRed = false
    const size = () => {
      const d = Math.min(window.devicePixelRatio, 2)
      c.width = innerWidth * d
      c.height = innerHeight * d
      ctx.setTransform(d, 0, 0, d, 0, 0)
    }
    size()
    const frame = (now: number) => {
      tiltV += (Math.max(-26, Math.min(26, vx * 0.9)) - tilt) * 0.12
      tiltV *= 0.74
      tilt += tiltV
      vx *= 0.8
      el.style.transform = `translate3d(${x}px,${y}px,0) rotate(${tilt}deg) scale(${down ? 0.88 : 1})`
      ctx.clearRect(0, 0, innerWidth, innerHeight)
      while (pts.length && now - pts[0].t > 380) pts.shift()
      while (blots.length && now - blots[0].t > 520) blots.shift()
      ctx.lineCap = 'round'
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i]
        if (b.gap) continue
        const life = Math.min(1, 1 - (now - b.t) / 380)
        ctx.strokeStyle = b.red ? `rgba(255,255,255,${0.75 * life})` : `rgba(122,16,34,${0.8 * life})`
        ctx.lineWidth = 0.6 + 2.6 * life
        ctx.beginPath()
        ctx.moveTo(a.x, a.y)
        ctx.lineTo(b.x, b.y)
        ctx.stroke()
      }
      for (const b of blots) {
        const k = Math.max(0, (now - b.t) / 520) // a click can be newer than this frame
        const e = 1 - (1 - k) ** 3
        ctx.strokeStyle = b.red ? `rgba(255,255,255,${1 - k})` : `rgba(122,16,34,${1 - k})`
        ctx.lineWidth = 3 * (1 - k)
        ctx.beginPath()
        ctx.ellipse(b.x, b.y, 24 * e, 17 * e, -0.3, 0, Math.PI * 2)
        ctx.stroke()
      }
      const moving = pts.length || blots.length || Math.abs(tilt) > 0.1 || Math.abs(tiltV) > 0.1
      raf = moving ? requestAnimationFrame(frame) : 0
    }
    const wake = () => { if (!raf) raf = requestAnimationFrame(frame) }
    const move = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      root.classList.add('pen-on')
      vx = vx * 0.5 + (e.clientX - x) * 0.5
      if (x < 0) vx = 0
      x = e.clientX
      y = e.clientY
      const at = e.target instanceof Element ? e.target : null
      const writing = !!at?.closest('input,textarea,select')
      const noInk = writing || !!at?.closest('[data-noink]')
      onRed = !!at?.closest(RED)
      el.classList.toggle('hot', !!at?.closest(HOT))
      el.classList.toggle('away', writing)
      if (!noInk) pts.push({ x, y, t: performance.now(), red: onRed, gap })
      gap = noInk
      // Position is set here too, so the tip never lags behind the hand.
      el.style.transform = `translate3d(${x}px,${y}px,0) rotate(${tilt}deg) scale(${down ? 0.88 : 1})`
      wake()
    }
    const press = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return
      down = true
      if (!el.classList.contains('away')) blots.push({ x: e.clientX, y: e.clientY, t: performance.now(), red: onRed })
      wake()
    }
    const lift = () => { down = false; wake() }
    const leave = () => { el.classList.add('away'); gap = true }
    addEventListener('pointermove', move, { passive: true })
    addEventListener('pointerdown', press)
    addEventListener('pointerup', lift)
    addEventListener('resize', size)
    document.addEventListener('mouseleave', leave)
    return () => {
      cancelAnimationFrame(raf)
      root.classList.remove('pen-on')
      removeEventListener('pointermove', move)
      removeEventListener('pointerdown', press)
      removeEventListener('pointerup', lift)
      removeEventListener('resize', size)
      document.removeEventListener('mouseleave', leave)
    }
  }, [calm])

  if (calm) return null
  return (
    <div className="pen-layer" aria-hidden="true">
      <canvas ref={ink} />
      <div ref={pen} className="pen away">
        <svg width="40" height="40" viewBox="0 0 40 40">
          <circle className="pen-ring" cx="2" cy="2" r="0" />
          <g stroke="#fff" strokeWidth="1.5" strokeLinejoin="round">
            <path d="M1.500 1.500 7 14.500 14.500 7z" fill="#7a1022" />
            <path d="M7 14.500 14.500 7l4.300 4.300-7.500 7.500z" fill="#3c0710" />
            <path d="M11.300 18.800 18.800 11.300 36 28.500 28.500 36z" fill="#7a1022" />
          </g>
          <path d="M3.500 3.500 9 9" stroke="#fff" strokeWidth="1.200" strokeLinecap="round" />
        </svg>
      </div>
    </div>
  )
}
