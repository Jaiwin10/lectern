/** Small, soft circle physics shared by the topic bubbles and the answer pit. */
export interface Body {
  x: number; y: number; vx: number; vy: number
  /** Resting radius, and the radius drawn now (springs towards it). */
  r: number; now: number; rv: number
  /** Where it likes to be, if anywhere. */
  hx?: number; hy?: number
  held?: boolean
}
export interface World {
  w: number; h: number
  gravity: number
  pull: number
  drag: number
  pointer: { x: number; y: number; r: number } | null
  /** Areas bubbles stay out of. */
  keepOut: { x0: number; y0: number; x1: number; y1: number }[]
  bounce: number
}

export const body = (x: number, y: number, r: number, extra: Partial<Body> = {}): Body => ({ x, y, vx: 0, vy: 0, r, now: 0, rv: 0, ...extra })

/** Advance by `dt` seconds. Returns the fastest speed, so callers can go to sleep. */
export function step(list: Body[], o: World, dt: number, lift?: (b: Body, i: number) => [number, number]): number {
  const n = 2
  const h = dt / n
  let top = 0
  for (let s = 0; s < n; s++) {
    for (let i = 0; i < list.length; i++) {
      const b = list[i]
      b.rv += ((b.r - b.now) * 210 - b.rv * 17) * h
      b.now = Math.max(0.5, b.now + b.rv * h)
      if (b.held) continue
      b.vy += o.gravity * h
      if (b.hx !== undefined && b.hy !== undefined) {
        b.vx += (b.hx - b.x) * o.pull * h
        b.vy += (b.hy - b.y) * o.pull * h
      }
      const f = lift?.(b, i)
      if (f) { b.vx += f[0] * h; b.vy += f[1] * h }
      const k = Math.exp(-o.drag * h)
      b.vx *= k
      b.vy *= k
      b.x += b.vx * h
      b.y += b.vy * h
      if (o.pointer) {
        const dx = b.x - o.pointer.x, dy = b.y - o.pointer.y
        const d = Math.hypot(dx, dy) || 1, gap = b.now + o.pointer.r - d
        if (gap > 0) { b.vx += (dx / d) * gap * 26 * h * 10; b.vy += (dy / d) * gap * 26 * h * 10 }
      }
    }
    for (let pass = 0; pass < 3; pass++) {
      for (let i = 0; i < list.length; i++) {
        const a = list[i]
        for (let j = i + 1; j < list.length; j++) {
          const b = list[j]
          const dx = b.x - a.x, dy = b.y - a.y, min = a.now + b.now + 1.5
          if (dx > min || dx < -min || dy > min || dy < -min) continue
          const d = Math.hypot(dx, dy) || 0.01
          if (d >= min) continue
          const nx = dx / d, ny = dy / d, push = (min - d) * 0.5
          const ma = a.held ? 0 : b.held ? 2 : 1, mb = b.held ? 0 : a.held ? 2 : 1
          a.x -= nx * push * ma; a.y -= ny * push * ma
          b.x += nx * push * mb; b.y += ny * push * mb
          const rel = (b.vx - a.vx) * nx + (b.vy - a.vy) * ny
          if (rel < 0) {
            const imp = rel * (0.5 + o.bounce * 0.5)
            if (!a.held) { a.vx += nx * imp; a.vy += ny * imp }
            if (!b.held) { b.vx -= nx * imp; b.vy -= ny * imp }
          }
        }
        if (a.held) continue
        for (const z of o.keepOut) {
          const l = a.x + a.now - z.x0, r = z.x1 - (a.x - a.now), t = a.y + a.now - z.y0, d = z.y1 - (a.y - a.now)
          if (l <= 0 || r <= 0 || t <= 0 || d <= 0) continue
          const m = Math.min(r, t, z.x0 > 0 ? l : 1e9, z.y1 < o.h ? d : 1e9)
          if (m === r) { a.x += r; a.vx = Math.abs(a.vx) * o.bounce }
          else if (m === t) { a.y -= t; a.vy = -Math.abs(a.vy) * o.bounce }
          else if (m === l) { a.x -= l; a.vx = -Math.abs(a.vx) * o.bounce }
          else { a.y += d; a.vy = Math.abs(a.vy) * o.bounce }
        }
        if (a.x < a.now) { a.x = a.now; a.vx = Math.abs(a.vx) * o.bounce }
        if (a.x > o.w - a.now) { a.x = o.w - a.now; a.vx = -Math.abs(a.vx) * o.bounce }
        if (a.y < a.now) { a.y = a.now; a.vy = Math.abs(a.vy) * o.bounce }
        if (a.y > o.h - a.now) { a.y = o.h - a.now; a.vy = -Math.abs(a.vy) * o.bounce }
      }
    }
  }
  for (const b of list) top = Math.max(top, Math.hypot(b.vx, b.vy), Math.abs(b.rv), Math.abs(b.r - b.now) * 4)
  return top
}

/** Throw everything near a point outwards. */
export function burst(list: Body[], x: number, y: number, power: number, reach: number) {
  for (const b of list) {
    const dx = b.x - x, dy = b.y - y, d = Math.hypot(dx, dy) || 1
    const f = Math.max(0, 1 - d / reach) * power
    b.vx += (dx / d) * f
    b.vy += (dy / d) * f
  }
}
