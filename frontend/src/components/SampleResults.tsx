import { useRef, useState } from 'react'
import { disintegrate } from '../fx/dust'
import { SAMPLE_RESULTS as R } from '../sample'

const OFF = { inert: '' } as object // React 18 has no typed `inert`
type Count = { wrong: number; answers: number }

function Row({ idea, note, c, big }: { idea: string; note: string; c: Count; big?: boolean }) {
  return (
    <section className={`grid idea ${big ? 'big' : ''}`} {...(big ? { 'data-ground': 'red' } : {})}>
      <h2>“{idea}”</h2>
      <p className="idea-n">
        <b key={c.wrong}>{c.wrong}</b> of {c.answers} answers
        <span>{note}</span>
      </p>
      <div className="answers" aria-hidden="true">
        {Array.from({ length: 64 }, (_, i) => (
          <i key={i} className={i >= c.answers ? 'none' : i < c.wrong ? 'on' : ''} style={{ transitionDelay: `${(i % 16) * 9}ms` }} />
        ))}
      </div>
    </section>
  )
}

/** The planned Results screen on made-up data. One dot is one answer. */
export function SampleResults() {
  const f = R.flagged
  const [second, setSecond] = useState(true)
  const [fixed, setFixed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [back, setBack] = useState(false)
  const old = useRef<HTMLElement>(null)
  const quiz = second ? 'second' : 'first'

  const apply = async () => {
    if (!old.current) return
    setBusy(true)
    const done = disintegrate([old.current], 520)
    old.current.style.color = 'transparent'
    await done
    setFixed(true)
    setBusy(false)
  }

  return (
    <div className="results">
      <header className="grid page-top">
        <h1 className="mega">{second ? 'One idea still isn’t landing' : 'Two ideas didn’t land'}</h1>
        <p className="sample-note">Made-up numbers. This screen shows where Lectern is going; quizzes are not connected yet.</p>
      </header>
      <div className="grid"><div className="quiz-pick" role="group" aria-label="Which quiz to show">
        <button aria-pressed={!second} onClick={() => setSecond(false)}>First quiz <span>{R.sheets.first} sheets</span></button>
        <button aria-pressed={second} onClick={() => setSecond(true)}>After the repair <span>{R.sheets.second} sheets</span></button>
      </div></div>
      <Row big idea={f.idea} c={f[quiz]} note={second ? f.questions : 'Flagged. Not repaired yet.'} />
      {R.others.map((o) => (
        <Row key={o.idea} idea={o.idea} c={o[quiz]} note={second ? o.note : o.first.wrong / o.first.answers >= 0.25 ? 'Flagged and then repaired.' : 'Below the level that gets flagged.'} />
      ))}

      <section className="grid fix">
        <h2>The passage behind “{f.idea.toLowerCase()}”</h2>
        <div className={`sheet ${back ? 'turned' : ''}`}>
          <div className="sheet-side" {...(back ? OFF : {})}>
            <p className="passage-text" aria-live="polite">
              {f.before}{' '}
              {fixed ? <ins>{f.repair}</ins> : <mark ref={old}>{f.passage}</mark>}
            </p>
            {!fixed && <p className="fix-try"><b>Suggested repair</b>{f.repair}</p>}
            <div className="actions">
              {fixed ? (
                <button className="btn" onClick={() => setFixed(false)}>Undo repair</button>
              ) : (
                <button className="btn primary" disabled={busy} onClick={apply}>Apply repair</button>
              )}
              <button className="btn" onClick={() => setBack(true)}>Turn over for the 5-minute starter</button>
            </div>
          </div>
          <div className="sheet-side sheet-back" data-ground="red" {...(back ? {} : OFF)}>
            <h3>Start the next class with this</h3>
            <ol>
              {f.starter.map(([m, t]) => (
                <li key={t}><b>{m}</b><span>{t}</span></li>
              ))}
            </ol>
            <button className="btn" onClick={() => setBack(false)}>Turn back to the passage</button>
          </div>
        </div>
      </section>
    </div>
  )
}
