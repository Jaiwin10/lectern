import { Suspense, lazy, useEffect, useState } from 'react'
import { nice, said } from './formula'
import { Plot } from './Plot'
import { DASHES, INKS, type Branch, type ChartData, type FigureData, type FlowData, type ItemsData, type TraceData } from './types'
import './figure.css'

const Diagram = lazy(() => import('../Diagram'))

export function readFigure(source: string): FigureData | null {
  try {
    const d = JSON.parse(source)
    return d && typeof d === 'object' && typeof d.title === 'string' && String(d.type) in KINDS ? d : null
  } catch { return null }
}

/** A figure students can work with. The same data is drawn on paper by figure_art.py. */
export default function Figure({ source }: { source: string }) {
  const d = readFigure(source)
  if (!d) return <p className="muted">This figure can’t be drawn. Its text was changed by hand.</p>
  return (
    <figure className={`figure fig-${d.type}`}>
      {draw(d)}
      <figcaption><b>{d.label ? `${d.label}. ${d.title}` : d.title}.</b> {d.caption}{d.try && <span className="fig-try"><b>Try it.</b> {d.try}</span>}</figcaption>
    </figure>
  )
}

const KINDS = { plot: 1, chart: 1, steps: 1, timeline: 1, layers: 1, tree: 1, trace: 1, flow: 1 }

function draw(d: FigureData) {
  switch (d.type) {
    case 'plot': return <Plot d={d} />
    case 'chart': return <Chart d={d} />
    case 'tree': return d.nodes ? <Nodes root={d.root} label={d.title} /> : <ul className="tree"><Limb b={d.root} top /></ul>
    case 'trace': return <Trace d={d} />
    case 'flow': return <Suspense fallback={null}><Diagram source={mermaid(d)} /></Suspense>
    default: return d.loop ? <Ring d={d} /> : <Walk d={d} />
  }
}

function mermaid(d: FlowData): string {
  const q = (t: string) => `"${t.replace(/"/g, "'")}"`
  return ['flowchart TD', ...d.nodes.map((n) => `n${n.id}[${q(n.name)}]`), ...d.links.map((e) => `n${e.from} -->${e.name ? `|${q(e.name)}|` : ''} n${e.to}`)].join('\n')
}

/** Back and next, for figures that are walked through. */
function Pager({ at, of, go, word, round = false }: { at: number; of: number; go: (n: number) => void; word: string; round?: boolean }) {
  return (
    <div className="pager">
      <button type="button" className="btn" disabled={!round && at === 0} onClick={() => go((at + of - 1) % of)}>Back</button>
      <span className="num" aria-live="polite">{word} {at + 1} of {of}</span>
      <button type="button" className="btn primary" disabled={!round && at === of - 1} onClick={() => go((at + 1) % of)}>Next</button>
    </div>
  )
}

/** Steps, dated events and layers: every name is visible, and the chosen one is explained. */
function Walk({ d }: { d: ItemsData }) {
  const [at, setAt] = useState(0)
  return (
    <>
      <ol className="walk">
        {d.items.map((i, n) => (
          <li key={n} className={n === at ? 'now' : n < at ? 'past' : ''}>
            <button type="button" aria-expanded={n === at} onClick={() => setAt(n)}>{d.type === 'timeline' ? <time>{i.when}</time> : d.type === 'steps' && <i className="num">{n + 1}</i>}<span>{i.name}</span></button>
            {i.detail && <div className="more"><p>{i.detail}</p></div>}
          </li>
        ))}
      </ol>
      <Pager at={at} of={d.items.length} go={setAt} word={{ steps: 'Step', timeline: 'Event', layers: 'Layer' }[d.type]} />
    </>
  )
}

/** A cycle drawn as one. The step in the middle is the one being explained. */
function Ring({ d }: { d: ItemsData }) {
  const [at, setAt] = useState(0)
  const n = d.items.length
  const spot = (i: number, r: number) => { const a = (i / n) * 2 * Math.PI - Math.PI / 2; return [50 + r * Math.cos(a), 50 + r * Math.sin(a)] }
  return (
    <>
      <div className="ring">
        <svg viewBox="0 0 100 100" aria-hidden="true">
          {d.items.map((_, i) => {
            const gap = 0.2 * (n / 5), end = i + 1 - gap * (spot(i + 1, 41)[0] < 45 ? 1.7 : 1), /* clear of the name under a step reached from below */ [x, y] = spot(i + gap, 41), [u, w] = spot(end, 41), [p, q] = spot(end - 0.05, 41), turn = (Math.atan2(w - q, u - p) * 180) / Math.PI
            return <g key={i} className={i === at ? 'now' : ''}><path d={`M${x} ${y}A41 41 0 0 1 ${u} ${w}`} /><path className="tip" d="M0 -1.9L3.6 0L0 1.9Z" transform={`translate(${u} ${w}) rotate(${turn})`} /></g>
          })}
        </svg>
        {d.items.map((i, k) => { const [x, y] = spot(k, 41); return <button type="button" key={k} className={k === at ? 'now' : ''} aria-pressed={k === at} style={{ left: `${x}%`, top: `${y}%` }} onClick={() => setAt(k)}><i className="num">{k + 1}</i><span>{i.name}</span></button> })}
        <div className="heart" aria-live="polite" key={at}><b>{d.items[at].name}</b><p>{d.items[at].detail}</p></div>
      </div>
      <ol className="ring-list">{d.items.map((i, k) => <li key={k}><b>{i.name}.</b> {i.detail}</li>)}</ol>
      <Pager at={at} of={n} go={setAt} word="Step" round />
    </>
  )
}

function Limb({ b, top = false }: { b: Branch; top?: boolean }) {
  const [open, setOpen] = useState(true)
  return (
    <li className={top ? 'top' : ''}>
      {b.kids.length ? <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}><b>{b.name}</b></button> : <b>{b.name}</b>}
      {b.detail && <span> {b.detail}</span>}
      {b.kids.length > 0 && open && <ul>{b.kids.map((k, i) => <Limb key={i} b={k} />)}</ul>}
    </li>
  )
}

interface Spot { b: Branch; x: number; y: number; up: Spot | null }

/** Circles joined by lines. Choosing one shows the way to it from the top. */
function Nodes({ root, label }: { root: Branch; label: string }) {
  const [on, setOn] = useState<Branch | null>(null)
  const spots: Spot[] = []
  let columns = 0, deep = 0
  const place = (b: Branch, y: number): Spot => {
    const below = b.kids.map((k) => place(k, y + 1))
    const me: Spot = { b, y, up: null, x: below.length ? (below[0].x + below[below.length - 1].x) / 2 : columns++ }
    below.forEach((k) => { k.up = me })
    deep = Math.max(deep, y)
    spots.push(me)
    return me
  }
  place(root, 0)
  const step = Math.min(110, 720 / columns), left = (720 - step * columns) / 2 + step / 2
  const at = (s: Spot) => [left + s.x * step, 30 + s.y * 84]
  const way = new Set<Branch>()
  for (let s = spots.find((p) => p.b === on) ?? null; s; s = s.up) way.add(s.b)
  const named = spots.filter((s) => s.b.name)
  return (
    <div className="plot nodes">
      <svg viewBox={`0 0 720 ${deep * 84 + 60}`} role="group" aria-label={label}>
        {named.map((s, i) => { if (!s.up) return null; const [x, y] = at(s), [u, w] = at(s.up); return <line key={i} x1={u} y1={w} x2={x} y2={y} className={way.has(s.b) ? 'way' : ''} /> })}
        {named.map((s, i) => {
          const [x, y] = at(s), wide = Math.max(46, Math.min(s.b.name.length * 10 + 26, step - 6))
          return (
            <g key={i} className={`${s.up ? '' : 'root '}${way.has(s.b) ? 'way' : ''}`} tabIndex={0} role="button" aria-pressed={on === s.b}
              onClick={() => setOn(on === s.b ? null : s.b)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOn(on === s.b ? null : s.b) } }}>
              <rect x={x - wide / 2} y={y - 23} width={wide} height="46" rx="23" /><text x={x} y={y + 6} textAnchor="middle">{s.b.name}</text>
            </g>
          )
        })}
      </svg>
      <p className="muted small" aria-live="polite">{on ? [...way].reverse().map((b) => b.name).join(' → ') : 'Choose a node to see the way to it from the top.'}</p>
    </div>
  )
}

/** Plays the frames one after another, or lets students step through them. */
function Trace({ d }: { d: TraceData }) {
  const [at, setAt] = useState(0)
  const [playing, setPlaying] = useState(false)
  const last = d.frames.length - 1, f = d.frames[at]
  useEffect(() => {
    if (!playing) return
    if (at === last) { setPlaying(false); return }
    const t = setTimeout(() => setAt(at + 1), 2600)
    return () => clearTimeout(t)
  }, [playing, at, last])
  return (
    <>
      <ol className="cells" style={{ '--n': f.cells.length } as React.CSSProperties}>
        {f.cells.map((c, i) => <li key={i} className={f.on.includes(i) ? 'on' : f.off.includes(i) ? 'off' : ''}><small>{f.tags[i] ?? ' '}</small><b>{c}</b></li>)}
      </ol>
      <p className="said" aria-live="polite">{f.note}</p>
      <ol className="ring-list">{d.frames.map((r, i) => <li key={i}>[{r.cells.join(', ')}] {r.note}</li>)}</ol>
      <div className="pager-row">
        <button type="button" className="btn plain" onClick={() => { if (at === last) setAt(0); setPlaying(!playing) }}>{playing ? 'Pause' : at === last ? 'Play again' : 'Play'}</button>
        <Pager at={at} of={d.frames.length} go={(n) => { setPlaying(false); setAt(n) }} word="Step" />
      </div>
    </>
  )
}

const W = 720, H = 340, L = 62, B = 34, T = 34

function Chart({ d }: { d: ChartData }) {
  const [on, setOn] = useState<number | null>(null)
  const all = d.series.flatMap((s) => s.values), many = d.series.length > 1
  let low = Math.min(0, ...all), high = Math.max(0, ...all)
  if (d.kind === 'line' && low === 0 && Math.min(...all) > high / 2) low = Math.min(...all) - (high - Math.min(...all)) * 0.3 // a line may start above zero; bars may not
  high += (high - low) * 0.08 || 1
  const slot = (W - L) / d.labels.length, x = (i: number) => L + slot * (i + 0.5), y = (v: number) => H - B - ((v - low) / (high - low)) * (H - B - T)
  const bar = Math.min(44, (slot * 0.72) / d.series.length)
  return (
    <div className="plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${d.title}. ${d.caption}`} onPointerLeave={() => setOn(null)}>
        {nice(low, high).map((t) => <g key={t}><line x1={L} x2={W} y1={y(t)} y2={y(t)} className={t === 0 ? 'zero' : 'level'} /><text x={L - 9} y={y(t) + 5} textAnchor="end">{said(t)}</text></g>)}
        <text x={4} y={18}>{d.unit}</text>
        {d.series.map((s, n) => (
          <g key={n} fill={INKS[n]}>
            {d.kind === 'line'
              ? <><path d={s.values.map((v, i) => `${i ? 'L' : 'M'}${x(i)} ${y(v)}`).join('')} fill="none" stroke={INKS[n]} strokeWidth="3" strokeLinejoin="round" strokeDasharray={DASHES[n]} />{s.values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={on === i ? 8 : 5.5} stroke="#fff" strokeWidth="2" />)}</>
              : s.values.map((v, i) => <rect key={i} className="bar" x={x(i) + (n - d.series.length / 2) * (bar + 2)} y={Math.min(y(0), y(v))} width={bar} height={Math.max(1, Math.abs(y(v) - y(0)))} rx="4" opacity={on === null || on === i ? 1 : 0.45} />)}
          </g>
        ))}
        {d.labels.map((l, i) => <text key={i} x={x(i)} y={H - B + 20} textAnchor="middle" textLength={l.length * 8 > slot - 6 ? slot - 6 : undefined} lengthAdjust="spacingAndGlyphs">{l}</text>)}
        {d.labels.map((_, i) => <rect key={i} x={L + slot * i} y={T} width={slot} height={H - T - B} fill="transparent" onPointerEnter={() => setOn(i)} />)}
        {!many && d.kind === 'bar' && d.series[0].values.map((v, i) => <text key={i} className="named" x={x(i)} y={Math.min(y(0), y(v)) - 8} textAnchor="middle">{said(v)}</text>)}
      </svg>
      {(many || d.kind === 'line') && (
        <ul className="fig-key num">
          {d.series.map((s, n) => <li key={n}><svg width="30" height="8" aria-hidden="true"><line x1="1" x2="29" y1="4" y2="4" stroke={INKS[n]} strokeWidth="4" strokeDasharray={d.kind === 'line' ? DASHES[n] : undefined} /></svg>{s.name || d.unit}{on !== null && <b>{said(s.values[on])}</b>}</li>)}
          {on !== null && <li className="muted">{d.labels[on]}</li>}
        </ul>
      )}
      <details className="fig-table"><summary>Show the numbers</summary>
        <table><thead><tr><th />{d.series.map((s, n) => <th key={n}>{s.name || d.unit}</th>)}</tr></thead><tbody>{d.labels.map((l, i) => <tr key={i}><th>{l}</th>{d.series.map((s, n) => <td key={n} className="num">{said(s.values[i])}</td>)}</tr>)}</tbody></table>
      </details>
    </div>
  )
}
