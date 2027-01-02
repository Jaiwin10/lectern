import { useMemo, useState } from 'react'
import { formula, nice, said, type Values } from './formula'
import type { PlotData } from './types'
import { DASHES, INKS } from './types'

const W = 720, H = 380, L = 62, R = 16, T = 34, B = 52

/** Curves students can change. Sliders redraw them, and a finger or pointer reads off values. */
export function Plot({ d }: { d: PlotData }) {
  const first = useMemo(() => Object.fromEntries(d.sliders.map((s) => [s.name, s.value])) as Values, [d])
  const [v, setV] = useState(first)
  const [look, setLook] = useState<number | null>(null)
  const curves = useMemo(() => d.curves.map((c) => formula(c.f)), [d])
  const points = useMemo(() => d.points.map((p) => ({ name: p.name, x: formula(p.x), y: formula(p.y) })), [d])
  const { min: x0, max: x1 } = d.x, { min: y0, max: y1 } = d.y
  const px = (x: number) => L + ((x - x0) / (x1 - x0)) * (W - L - R)
  const py = (y: number) => H - B - ((y - y0) / (y1 - y0)) * (H - T - B)
  const line = (f: (v: Values) => number) => {
    let out = '', on = false
    for (let i = 0; i <= 300; i++) {
      const x = x0 + ((x1 - x0) * i) / 300, y = f({ ...v, x })
      if (!Number.isFinite(y) || Math.abs(y - (y0 + y1) / 2) > 20 * (y1 - y0)) { on = false; continue }
      out += `${on ? 'L' : 'M'}${px(x).toFixed(1)} ${py(y).toFixed(1)}`
      on = true
    }
    return out
  }
  const clip = `c${d.title.length}-${d.curves.length}-${Math.round(x1 * 7 + y1 * 3)}`
  const shown = points.map((p) => ({ name: p.name, x: p.x(v), y: p.y(v) })).filter((p) => p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1)
  return (
    <div className="plot">
      <svg
        viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${d.title}. ${d.caption}`}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect(), x = x0 + (((e.clientX - box.left) / box.width) * W - L) / (W - L - R) * (x1 - x0)
          setLook(x >= x0 && x <= x1 ? x : null)
        }}
        onPointerLeave={() => setLook(null)}
      >
        <clipPath id={clip}><rect x={L} y={T - 2} width={W - L - R} height={H - T - B + 4} /></clipPath>
        {nice(y0, y1).map((t) => <g key={t}><line x1={L} x2={W - R} y1={py(t)} y2={py(t)} className={t === 0 ? 'zero' : 'level'} /><text x={L - 9} y={py(t) + 5} textAnchor="end">{said(t)}</text></g>)}
        {nice(x0, x1, 7).map((t) => <text key={t} x={px(t)} y={H - B + 20} textAnchor="middle">{said(t)}</text>)}
        <text x={4} y={18}>{d.y.label}</text>
        <text x={W - R} y={H - 8} textAnchor="end">{d.x.label}</text>
        <g clipPath={`url(#${clip})`}>
          {curves.map((f, i) => <path key={i} d={line(f)} fill="none" stroke={INKS[i]} strokeWidth="3" strokeLinejoin="round" strokeDasharray={DASHES[i]} />)}
        </g>
        {look !== null && <>
          <line x1={px(look)} x2={px(look)} y1={T} y2={H - B} className="look" />
          {curves.map((f, i) => { const y = f({ ...v, x: look }); return y >= y0 && y <= y1 && <circle key={i} cx={px(look)} cy={py(y)} r="6" fill={INKS[i]} stroke="#fff" strokeWidth="2.5" /> })}
        </>}
        {shown.map((p) => {
          const right = px(p.x) < W * 0.66
          return <g key={p.name}><circle cx={px(p.x)} cy={py(p.y)} r="7" className="mark" /><text className="named" x={px(p.x) + (right ? 13 : -13)} y={py(p.y) - 10} textAnchor={right ? 'start' : 'end'}>{p.name} ({said(p.x)}, {said(p.y)})</text></g>
        })}
      </svg>
      <ul className="fig-key num">
        {d.curves.map((c, i) => (
          <li key={i}><svg width="30" height="8" aria-hidden="true"><line x1="1" x2="29" y1="4" y2="4" stroke={INKS[i]} strokeWidth="3" strokeDasharray={DASHES[i]} /></svg>{c.name}{look !== null && <b>{((y) => (Number.isFinite(y) ? said(y) : '–'))(curves[i]({ ...v, x: look }))}</b>}</li>
        ))}
        {look !== null && <li className="muted">at {said(look)}</li>}
      </ul>
      {d.sliders.length > 0 && (
        <div className="fig-sliders">
          {d.sliders.map((s) => (
            <label key={s.name}><span>{s.label}<b className="num">{s.name} = {said(v[s.name])}</b></span>
              <input type="range" min={s.min} max={s.max} step={(s.max - s.min) / 100} value={v[s.name]} onChange={(e) => setV({ ...v, [s.name]: Number(Number(e.target.value).toPrecision(4)) })} style={{ '--at': `${((v[s.name] - s.min) / (s.max - s.min)) * 100}%` } as React.CSSProperties} />
            </label>
          ))}
          <button type="button" className="btn plain" disabled={d.sliders.every((s) => v[s.name] === s.value)} onClick={() => setV(first)}>Reset</button>
        </div>
      )}
    </div>
  )
}
