import { useEffect, useRef, useState } from 'react'
import type { OptionKey, QuestionCounts, Quiz, QuizResults, ScanOutcome } from '../../types'
import { Icon } from '../Icon'
import { Roll } from '../Roll'
import { Guess } from './Guess'
import { Settle } from './Settle'

const COLS = ['A', 'B', 'C', 'D', 'blank'] as const
const SAID = { read: 'Read', check: 'Needs your eye', duplicate: 'Seen before', failed: 'Not read' }

export function Collect({ quiz, results, locked, scanning, outcomes, onPrint, onFreeze, onScan, onSettle, onDuplicate, onTotals, onNext, phones, onGuessed }: {
  /** The phone panel, which looks after itself. */
  phones: React.ReactNode
  onGuessed: () => void
  quiz: Quiz
  results: QuizResults | null
  locked: boolean
  scanning: number
  outcomes: ScanOutcome[]
  onPrint: (count: number) => Promise<unknown>
  onFreeze: () => void
  onScan: (files: File[]) => void
  onSettle: (i: QuizResults['to_settle'][number], a: OptionKey | null) => Promise<boolean>
  onDuplicate: (responseId: string, keep: boolean) => void
  onTotals: (t: Record<string, QuestionCounts>) => Promise<boolean>
  onNext: () => void
}) {
  const [count, setCount] = useState(30)
  const [over, setOver] = useState(false)
  const [typing, setTyping] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const frozen = !!quiz.frozen_at
  const take = (list: FileList | null) => { if (list?.length) onScan([...list]) }
  const clean = outcomes.filter((o) => o.status === 'read').length
  const safe = Math.max(1, Math.min(200, Math.round(count) || 1))

  return (
    <>
      {!!results?.to_settle.length && <Settle key={quiz.id} items={results.to_settle} quiz={quiz} onSettle={onSettle} />}
      <div className="grid stage collect">
        {!results?.respondents && <Guess key={`guess-${quiz.id}`} quiz={quiz} onSaved={onGuessed} />}
        {phones}
        <section className="print">
          <h2 className="big">{frozen ? 'Print more sheets' : 'Or print answer sheets'}</h2>
          <p>One page per student, numbered, with no names. {!frozen && 'Printing locks the questions, so the paper always matches.'}</p>
          <div className="stepper">
            <label htmlFor="sheets">Sheets</label>
            <button className="btn" aria-label="One fewer" onClick={() => setCount(Math.max(1, safe - 1))}>−</button>
            <input id="sheets" inputMode="numeric" value={count || ''} onChange={(e) => setCount(Number(e.target.value.replace(/\D/g, '')))} onBlur={() => setCount(safe)} />
            <button className="btn" aria-label="One more" onClick={() => setCount(Math.min(200, safe + 1))}>+</button>
          </div>
          <div className="actions">
            <button className="btn primary large" disabled={locked} onClick={() => onPrint(safe)}>Get {safe} {safe === 1 ? 'sheet' : 'sheets'} as a PDF</button>
          </div>
          {!frozen && <button className="btn plain" disabled={locked} onClick={onFreeze}>Start without either, and type totals instead</button>}
        </section>

        <section className={`drop ${over ? 'over' : ''} ${frozen ? '' : 'off'}`}
          onDragOver={(e) => { if (frozen) { e.preventDefault(); setOver(true) } }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); if (frozen && !locked) take(e.dataTransfer.files) }}
        >
          <h2 className="big">{scanning ? `Reading ${scanning} ${scanning === 1 ? 'file' : 'files'}` : 'Drop in photos of the filled sheets'}</h2>
          <p>{frozen ? 'Photos or a scanned PDF, any order. They are read on this server, never sent to an AI, and deleted straight after.' : 'This opens once the quiz is printed or started.'}</p>
          <input ref={file} type="file" multiple hidden accept="image/*,.heic,.heif,application/pdf" onChange={(e) => { take(e.target.files); e.target.value = '' }} />
          <button className="btn" disabled={!frozen || locked} onClick={() => file.current?.click()}>Choose files</button>
          {results && results.respondents > 0 && (
            <p className="tally"><b><Roll value={results.respondents} /></b> {results.respondents === 1 ? 'student' : 'students'} counted so far</p>
          )}
          {scanning > 0 && <i className="waiting-bar" aria-hidden="true" />}
        </section>

        {outcomes.length > 0 && (
          <section className="outcomes" aria-live="polite">
            <h3>Last upload</h3>
            {clean > 0 && <p>{clean === outcomes.length ? 'Every file was read cleanly.' : `${clean} of ${outcomes.length} files were read cleanly.`}</p>}
            <ul>{outcomes.filter((o) => o.status !== 'read').map((o, i) => (
              <li key={i} className={o.status}><b>{SAID[o.status]}</b><span>{o.file}</span><span className="muted">{o.message}</span></li>
            ))}</ul>
          </section>
        )}

        {!!results?.duplicates.length && (
          <section className="outcomes">
            <h3>Same sheet number twice</h3>
            <p className="muted">A second photo of one sheet, or a photocopy another student filled in? These aren’t counted until you say.</p>
            <ul>{results.duplicates.map((d) => (
              <li key={d.response_id} className="dup">
                <b>Sheet {d.sheet_no}</b>
                <span className="num">{quiz.questions.map((q) => d.answers[q.id] ?? '–').join('  ')}</span>
                <span className="actions">
                  <button className="btn" disabled={locked} onClick={() => onDuplicate(d.response_id, false)}>Same sheet, ignore it</button>
                  <button className="btn" disabled={locked} onClick={() => onDuplicate(d.response_id, true)}>Another student, count it</button>
                </span>
              </li>
            ))}</ul>
          </section>
        )}

        {frozen && results && (
          <section className="outcomes">
            <button className="btn plain" aria-expanded={typing} onClick={() => setTyping(!typing)}><Icon name="down" size={14} /> {typing ? 'Hide typed totals' : 'Type totals by hand'}</button>
            {typing && <Totals quiz={quiz} saved={results.totals} locked={locked} onSave={onTotals} />}
          </section>
        )}
        {!!results?.respondents && (
          <div className="stage-go wide-go">
            <button className="btn primary large" onClick={onNext}>See what didn’t land</button>
            {results.to_settle.length > 0 && <p className="muted">{results.to_settle.length} unclear {results.to_settle.length === 1 ? 'mark is' : 'marks are'} still waiting above.</p>}
          </div>
        )}
      </div>
    </>
  )
}

function Totals({ quiz, saved, locked, onSave }: { quiz: Quiz; saved: Record<string, QuestionCounts>; locked: boolean; onSave: (t: Record<string, QuestionCounts>) => Promise<boolean> }) {
  const [t, setT] = useState(saved)
  useEffect(() => setT(saved), [saved])
  return (
    <form className="totals" onSubmit={(e) => { e.preventDefault(); onSave(t) }}>
      <p className="muted">How many students chose each answer. These add to answers from phones and photographed sheets, so only type what Lectern hasn’t counted.</p>
      <div className="table-box">
        <table className="table">
          <thead><tr><th scope="col">Question</th>{COLS.map((c) => <th scope="col" className="n" key={c}>{c === 'blank' ? 'Blank' : c}</th>)}</tr></thead>
          <tbody>{quiz.questions.map((q, n) => (
            <tr key={q.id}>
              <th scope="row">{n + 1}. {q.text}</th>
              {COLS.map((c) => (
                <td className="n" key={c}>
                  <input inputMode="numeric" aria-label={`Question ${n + 1}, ${c}`} placeholder="0" value={t[q.id]?.[c] || ''}
                    onChange={(e) => setT({ ...t, [q.id]: { ...t[q.id], [c]: Math.min(5000, Number(e.target.value.replace(/\D/g, '')) || 0) } })} />
                </td>
              ))}
            </tr>
          ))}</tbody>
        </table>
      </div>
      <button className="btn primary" disabled={locked}>Save totals</button>
    </form>
  )
}
