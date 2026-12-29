import { useEffect, useRef, useState } from 'react'
import type { OptionKey, Quiz, QuizResults } from '../../types'

type Item = QuizResults['to_settle'][number]
const KEYS: OptionKey[] = ['A', 'B', 'C', 'D']

/** Unclear marks, one at a time, like a stack of slips. Click a letter or press its key. */
export function Settle({ items, quiz, onSettle }: { items: Item[]; quiz: Quiz; onSettle: (i: Item, a: OptionKey | null) => Promise<boolean> }) {
  const [busy, setBusy] = useState(false)
  const [total] = useState(items.length)
  const item = items[0]
  const n = quiz.questions.findIndex((q) => q.id === item.question_id)
  const choose = async (a: OptionKey | null) => {
    if (busy) return
    setBusy(true)
    await onSettle(item, a)
    setBusy(false)
  }
  const live = useRef(choose)
  live.current = choose
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement).tagName)) return
      const k = e.key.toUpperCase()
      if (KEYS.includes(k as OptionKey)) live.current(k as OptionKey)
      else if (e.key === '0') live.current(null)
    }
    addEventListener('keydown', on)
    return () => removeEventListener('keydown', on)
  }, [])

  return (
    <section className="settle" data-ground="red" aria-labelledby="settle-h">
      <div className="settle-say">
        <h2 id="settle-h" className="big">What did they mean here?</h2>
        <p>{items.length === 1 ? 'Last unclear mark.' : `${items.length} unclear marks left.`} Until you decide, each counts as unanswered.</p>
        <p className="settle-q">Question {n + 1}. {quiz.questions[n]?.text}</p>
      </div>
      <div className="slips" style={{ '--left': Math.min(items.length - 1, 3) } as React.CSSProperties}>
        <div className="slip" key={item.response_id + item.question_id}>
          {item.crop ? <img src={item.crop} alt={`Marks for question ${n + 1} on sheet ${item.sheet_no}`} /> : <p>The picture was deleted after 24 hours. Check paper sheet {item.sheet_no}.</p>}
          <small>Sheet {item.sheet_no}{item.marks.length > 0 && `. Something is marked at ${item.marks.join(' and ')}`}</small>
        </div>
      </div>
      <div className="settle-keys" role="group" aria-label="Choose the answer">
        {KEYS.map((k) => (
          <button key={k} disabled={busy} className={`key ${item.marks.includes(k) ? 'maybe' : ''}`} onClick={() => choose(k)}>{k}</button>
        ))}
        <button disabled={busy} className="key wide-key" onClick={() => choose(null)}>Left blank</button>
      </div>
      <p className="settle-hint">Keys <kbd>A</kbd> to <kbd>D</kbd>, or <kbd>0</kbd> for blank.</p>
      <i className="settle-bar" aria-hidden="true" style={{ transform: `scaleX(${total ? Math.max(0, 1 - items.length / total) : 0})` }} />
    </section>
  )
}
