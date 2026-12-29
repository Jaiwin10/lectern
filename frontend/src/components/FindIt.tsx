import { useState } from 'react'
import { PASSAGES } from '../sample'
import { Icon } from './Icon'

/** The product in ten seconds: find the wrong sentence before the fact check shows it. */
export function FindIt() {
  const [n, setN] = useState(0)
  const [tried, setTried] = useState<number[]>([])
  const p = PASSAGES[n]
  const wrong = p.lines.findIndex((l) => l.fix)
  const found = tried.includes(wrong)
  const last = tried[tried.length - 1]
  return (
    <section className="find" data-ground="red" aria-labelledby="find-h">
      <div className="grid">
        <h2 id="find-h">One of these sentences is wrong. Can you spot it?</h2>
        <p className="find-text">
          {p.lines.map((l, i) => {
            const open = tried.includes(i)
            return (
              <span key={p.topic + i}>
                <button
                  type="button"
                  className={`line ${open ? (l.fix ? 'false' : 'true') : ''}`}
                  disabled={found || open}
                  data-cursor={found || open ? undefined : 'This one?'}
                  onClick={() => setTried([...tried, i])}
                >
                  {l.text}
                </button>
                {open && l.fix && <ins>{l.fix}</ins>}{' '}
              </span>
            )
          })}
        </p>
        <div className="find-side" aria-live="polite">
          {last === undefined ? (
            <p>Lectern runs a check like this on every lesson it writes, before you teach it.</p>
          ) : (
            <p>
              <b>{found ? (tried.length === 1 ? 'Found it first time.' : `Found it in ${tried.length} tries.`) : 'That one is true.'}</b>{' '}
              {p.lines[last].why}
            </p>
          )}
          {found ? (
            <button className="btn" onClick={() => { setN((n + 1) % PASSAGES.length); setTried([]) }}>
              Try {PASSAGES[(n + 1) % PASSAGES.length].topic}
            </button>
          ) : (
            tried.length > 0 && (
              <button className="btn ghost" onClick={() => setTried([...tried, wrong])}>
                <Icon name="alert" /> Show me
              </button>
            )
          )}
        </div>
      </div>
    </section>
  )
}
