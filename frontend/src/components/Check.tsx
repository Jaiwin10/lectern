import { useState } from 'react'
import { PASSAGES } from '../sample'

/** Find the wrong sentence. Each line is a bubble of speech; the wrong one bursts into its correction. */
export function Check() {
  const [n, setN] = useState(0)
  const [tried, setTried] = useState<number[]>([])
  const p = PASSAGES[n]
  const next = PASSAGES[(n + 1) % PASSAGES.length]
  const wrong = p.lines.findIndex((l) => l.fix)
  const found = tried.includes(wrong)
  const last = tried[tried.length - 1]
  return (
    <section className="check grid" aria-labelledby="check-h">
      <div className="check-say">
        <h2 id="check-h" className="big">One of these is wrong. Which?</h2>
        <p aria-live="polite">
          {last === undefined ? 'Lectern checks facts like this on every lesson, before you teach it.' : (
            <><b>{found ? (tried.length === 1 ? 'Found it first time.' : `Found it in ${tried.length} tries.`) : 'That one is true.'}</b> {p.lines[last].why}</>
          )}
        </p>
        <div className="actions">
          {found
            ? <button className="btn primary" onClick={() => { setN((n + 1) % PASSAGES.length); setTried([]) }}>Try {next.topic}</button>
            : tried.length > 0 && <button className="btn" onClick={() => setTried([...tried, wrong])}>Show me</button>}
        </div>
      </div>
      <ul className="says" key={n}>
        {p.lines.map((l, i) => {
          const open = tried.includes(i)
          return (
            <li key={i} className={open ? (l.fix ? 'false' : 'true') : ''} style={{ '--i': i } as React.CSSProperties}>
              <button type="button" className="says-b" disabled={found || open} data-cursor={found || open ? undefined : 'This one?'} onClick={() => setTried([...tried, i])}>
                <span>{l.text}</span>
              </button>
              {open && l.fix && <ins className="says-b">{l.fix}</ins>}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
