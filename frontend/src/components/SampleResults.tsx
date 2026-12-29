import { useRef, useState } from 'react'
import { disintegrate } from '../fx/dust'
import { GoLink } from '../fx/go'
import { SAMPLE_RESULTS as R } from '../sample'

type Count = { wrong: number; answers: number }

function Dots({ label, c }: { label: string; c: Count }) {
  return (
    <div className="dots-box">
      <p>
        {label} <b>{c.wrong} of {c.answers}</b>
      </p>
      <div className="dots" aria-hidden="true">
        {Array.from({ length: c.answers }, (_, i) => (
          <i key={i} className={i < c.wrong ? 'on' : ''} style={{ '--n': i } as React.CSSProperties} />
        ))}
      </div>
    </div>
  )
}

/** The planned Results screen, on made-up data. */
export function SampleResults() {
  const f = R.flagged
  const [fixed, setFixed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [starter, setStarter] = useState(false)
  const old = useRef<HTMLSpanElement>(null)

  const apply = async () => {
    if (!old.current) return
    setBusy(true)
    const done = disintegrate([old.current])
    old.current.style.color = 'transparent'
    await done
    setFixed(true)
    setBusy(false)
  }

  return (
    <div className="page results">
      <p className="sample-note">
        This is a preview with made-up numbers. Quizzes and results are not connected yet.
      </p>
      <h1 className="title big">One idea still isn’t landing</h1>
      <p className="objective">
        {R.lesson}, {R.level}. Second exit quiz, {R.sheets.second} answer sheets.
      </p>

      <section className="miss cloth" data-ground="red">
        <h2>“{f.idea}”</h2>
        <p>{f.questions}</p>
        <div className="dots-pair">
          <Dots label="First quiz" c={f.first} />
          <Dots label="Second quiz" c={f.second} />
        </div>
      </section>

      <section className="passage">
        <div>
          <h2 className="section">Linked passage: {f.section}</h2>
          <p className="passage-text" aria-live="polite">
            {f.before}{' '}
            {fixed ? (
              <ins className="written">{f.repair}</ins>
            ) : (
              <mark ref={old}>{f.passage}</mark>
            )}
          </p>
          {!fixed && (
            <div className="suggest">
              <h3>Suggested repair</h3>
              <p>{f.repair}</p>
            </div>
          )}
        </div>
        <div className="passage-actions">
          {fixed ? (
            <button className="btn" onClick={() => setFixed(false)}>
              Undo repair
            </button>
          ) : (
            <button className="btn primary" disabled={busy} onClick={apply}>
              Apply repair
            </button>
          )}
          <button className="btn" aria-expanded={starter} onClick={() => setStarter(!starter)}>
            {starter ? 'Hide 5-minute starter' : 'Show 5-minute starter'}
          </button>
        </div>
      </section>

      {starter && (
        <section className="starter">
          <h2 className="section">Start the next class with this</h2>
          <ol>
            {f.starter.map(([m, t]) => (
              <li key={t}>
                <b>{m}</b>
                <span>{t}</span>
              </li>
            ))}
          </ol>
        </section>
      )}

      <h2 className="section">The other ideas</h2>
      <div className="others">
        {R.others.map((o) => (
          <section key={o.idea}>
            <h3>“{o.idea}”</h3>
            <p className="muted">{o.note}</p>
            <div className="dots-pair">
              <Dots label="First quiz" c={o.first} />
              <Dots label="Second quiz" c={o.second} />
            </div>
          </section>
        ))}
      </div>
      <div className="after">
        <GoLink to="/new" className="btn primary">
          Write a lesson
        </GoLink>
      </div>
    </div>
  )
}
