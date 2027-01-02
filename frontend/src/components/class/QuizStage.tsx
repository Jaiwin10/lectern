import { useEffect, useState } from 'react'
import type { Quiz, QuizQuestion } from '../../types'
import { Icon } from '../Icon'

/** The quiz as students will see it. Until it is used, every word can be changed in place. */
export function QuizStage({ quiz, locked, onSave, onRemove, onNext }: {
  quiz: Quiz
  locked: boolean
  onSave: (q: Omit<QuizQuestion, 'id'>[]) => Promise<boolean>
  onRemove: () => void
  onNext: () => void
}) {
  const [draft, setDraft] = useState(quiz.questions)
  useEffect(() => setDraft(quiz.questions), [quiz])
  const frozen = !!quiz.frozen_at
  const dirty = draft !== quiz.questions
  const change = (n: number, d: Partial<QuizQuestion>) => setDraft(draft.map((q, i) => (i === n ? { ...q, ...d } : q)))
  const option = (n: number, k: string, d: Partial<QuizQuestion['options'][number]>) =>
    change(n, { options: draft[n].options.map((o) => (o.key === k ? { ...o, ...d } : o)) })
  const doubts = quiz.warnings.length

  return (
    <div className="grid stage">
      <div className="stage-side">
        <h2 className="big">{frozen ? 'This quiz is locked' : 'Read it before your class does'}</h2>
        <p>
          {frozen
            ? 'It has been printed or started, so the questions can’t change. Make a new quiz if you need different ones.'
            : 'Change any wording, move the right answer, or relabel what a wrong answer means.'}
        </p>
        {doubts > 0 && (
          <div className="doubt" role="note">
            <b><Icon name="alert" /> {doubts === 1 ? '1 doubt' : `${doubts} doubts`} about the answer key</b>
            <p>A second check disagreed. Each one is marked beside its question.</p>
          </div>
        )}
        <div className="actions">
          {dirty ? (
            <>
              <button className="btn primary" disabled={locked} onClick={() => onSave(draft.map(({ id: _, ...q }) => q))}>Save quiz</button>
              <button className="btn plain" onClick={() => setDraft(quiz.questions)}>Discard changes</button>
            </>
          ) : (
            <button className="btn primary" disabled={locked} onClick={onNext}>{frozen ? 'Go to answers' : 'Print or start it'}</button>
          )}
        </div>
        <button className="btn plain far" disabled={locked} onClick={onRemove}>Delete this quiz</button>
      </div>
      <ol className="stage-main questions">
        {draft.map((q, n) => {
          const notes = quiz.warnings.filter((w) => w.question_id === q.id)
          return (
            <li key={q.id}>
              {frozen ? <h3>{q.text}</h3> : (
                <>
                  <label className="sr" htmlFor={`q-${n}`}>Question {n + 1}</label>
                  <textarea id={`q-${n}`} rows={1} className="q-text" value={q.text} onChange={(e) => change(n, { text: e.target.value })} />
                </>
              )}
              {notes.map((w) => <p className="doubt-note" key={w.note}><Icon name="alert" /> {w.note}</p>)}
              <ul className="opts">
                {q.options.map((o) => (
                  <li key={o.key} className={o.correct ? 'right' : ''}>
                    <button
                      type="button"
                      className="bubble"
                      disabled={frozen}
                      aria-pressed={o.correct}
                      aria-label={`${o.key} is the right answer`}
                      title={frozen || o.correct ? undefined : 'Make this the right answer'}
                      onClick={() => change(n, { options: q.options.map((x) => ({ ...x, correct: x.key === o.key, misconception_id: x.key === o.key ? null : x.misconception_id })) })}
                    >{o.key}</button>
                    {frozen ? <span className="o-text">{o.text}</span> : (
                      <input className="o-text" aria-label={`Question ${n + 1}, option ${o.key}`} value={o.text} onChange={(e) => option(n, o.key, { text: e.target.value })} />
                    )}
                    {o.correct ? <span className="o-tag">Right answer</span> : frozen ? (
                      <span className="o-tag">{quiz.misconceptions.find((m) => m.id === o.misconception_id)?.text ?? 'Other mistake'}</span>
                    ) : (
                      <select className="o-tag" aria-label={`What choosing ${o.key} shows`} value={o.misconception_id ?? ''} onChange={(e) => option(n, o.key, { misconception_id: e.target.value || null })}>
                        <option value="">Other mistake</option>
                        {quiz.misconceptions.map((m) => <option key={m.id} value={m.id}>{m.text}</option>)}
                      </select>
                    )}
                  </li>
                ))}
              </ul>
              {q.explanation && <p className="muted small">{q.explanation}</p>}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
