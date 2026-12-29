import { useState } from 'react'
import { errorText } from '../../api'
import { saveGuess } from '../../phones'
import type { Quiz } from '../../types'

/** Before the class answers: how common will each wrong idea be? Seen again beside the results. */
export function Guess({ quiz, onSaved }: { quiz: Quiz & { guess?: Record<string, number> | null }; onSaved: () => void }) {
  const [g, setG] = useState<Record<string, number>>(quiz.guess ?? {})
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const ready = quiz.misconceptions.every((m) => g[m.id] !== undefined)
  if (!open)
    return (
      <section className="guess shut">
        <p><b>{quiz.guess ? 'Your guess is saved.' : 'Know your class? Guess first.'}</b> {quiz.guess ? 'You’ll see it beside the results.' : 'Say how common each wrong idea will be, then see how close you were.'}</p>
        <button type="button" className="btn" onClick={() => setOpen(true)}>{quiz.guess ? 'Change it' : 'Make a guess'}</button>
      </section>
    )
  return (
    <section className="guess">
      <h2 className="big">Out of 10 answers, how many will show this?</h2>
      <ul>
        {quiz.misconceptions.map((m) => {
          const n = g[m.id] === undefined ? null : g[m.id] / 10
          return (
            <li key={m.id}>
              <span id={`g-${m.id}`}>“{m.text}”</span>
              <span className="ten">
                <input type="range" min={0} max={10} step={1} value={n ?? 0} aria-labelledby={`g-${m.id}`} aria-valuetext={n === null ? 'No guess yet' : `${n} out of 10`}
                  onChange={(e) => setG({ ...g, [m.id]: Number(e.target.value) * 10 })} onPointerUp={(e) => setG({ ...g, [m.id]: Number(e.currentTarget.value) * 10 })} />
                {Array.from({ length: 10 }, (_, i) => <i key={i} className={n !== null && i < n ? 'on' : ''} aria-hidden="true" />)}
              </span>
              <b className="num">{n ?? '–'}</b>
            </li>
          )
        })}
      </ul>
      <div className="actions">
        <button type="button" className="btn primary" disabled={!ready} onClick={async () => { setError(null); try { await saveGuess(quiz.id, g); setOpen(false); onSaved() } catch (e) { setError(errorText(e)) } }}>Save my guess</button>
        <button type="button" className="btn plain" onClick={() => setOpen(false)}>Not now</button>
      </div>
      {error && <p className="doubt-note" role="alert">{error}</p>}
    </section>
  )
}
