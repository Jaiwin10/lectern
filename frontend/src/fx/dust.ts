import { drawText } from './words'
import { isCalm } from './motion'

/** Particle disintegration: the text of `els` breaks into ink dust and drifts off. */
export function disintegrate(els: Element[], ms = 900): Promise<void> {
  if (isCalm() || !els.length) return Promise.resolve()
  const boxes = els.map((e) => e.getBoundingClientRect())
  const left = Math.min(...boxes.map((b) => b.left))
  const top = Math.min(...boxes.map((b) => b.top))
  const w = Math.ceil(Math.max(...boxes.map((b) => b.right)) - left)
  const h = Math.ceil(Math.max(...boxes.map((b) => b.bottom)) - top)
  const pad = 160
  const src = document.createElement('canvas')
  src.width = w
  src.height = h
  const sctx = src.getContext('2d', { willReadFrequently: true })
  if (!sctx || !w || !h) return Promise.resolve()
  els.forEach((e) => drawText(sctx, e, left, top, '#000'))
  const data = sctx.getImageData(0, 0, w, h).data

  type Dot = { x: number; y: number; vx: number; vy: number; d: number; s: number }
  const dots: Dot[] = []
  for (let y = 0; y < h; y += 2)
    for (let x = 0; x < w; x += 2)
      if (data[(y * w + x) * 4 + 3] > 90)
        dots.push({
          x, y,
          vx: 30 + Math.random() * 110,
          vy: -20 - Math.random() * 90,
          d: (x / w) * 0.45 + Math.random() * 0.12, // dissolves left to right
          s: 1 + Math.random() * 1.3,
        })

  const c = document.createElement('canvas')
  const dpr = Math.min(window.devicePixelRatio, 2)
  c.width = (w + pad * 2) * dpr
  c.height = (h + pad * 2) * dpr
  c.setAttribute('aria-hidden', 'true')
  c.style.cssText = `position:absolute;left:${left - pad + scrollX}px;top:${top - pad + scrollY}px;width:${w + pad * 2}px;height:${h + pad * 2}px;pointer-events:none;z-index:40`
  // keep the dust from adding sideways scroll
  const clip = document.createElement('div')
  clip.style.cssText = `position:absolute;inset:0;height:${document.documentElement.scrollHeight}px;overflow:hidden;pointer-events:none;z-index:40`
  clip.append(c)
  document.body.append(clip)
  const ctx = c.getContext('2d')!
  ctx.scale(dpr, dpr)
  const start = performance.now()
  return new Promise((resolve) => {
    const frame = (now: number) => {
      const t = (now - start) / ms
      ctx.clearRect(0, 0, w + pad * 2, h + pad * 2)
      ctx.fillStyle = '#7b0817'
      for (const p of dots) {
        const k = Math.min(1, Math.max(0, (t - p.d) / 0.43))
        const e = k * k
        ctx.globalAlpha = 1 - k
        ctx.fillRect(pad + p.x + p.vx * e, pad + p.y + p.vy * e + Math.sin(p.x * 0.05 + k * 5) * 9 * k, p.s, p.s)
      }
      if (t < 1) requestAnimationFrame(frame)
      else {
        clip.remove()
        resolve()
      }
    }
    requestAnimationFrame(frame)
  })
}
