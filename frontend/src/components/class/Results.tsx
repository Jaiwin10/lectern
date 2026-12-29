import { useState } from 'react'
import type { Finding, Quiz, QuizResults, Rate, TeachingClass } from '../../types'
import type { LastSeen, ResultExtras } from '../../phones'
import { Pill } from '../Pill'
import { Pit } from '../Pit'
import { Roll } from '../Roll'

function Dots({ r }: { r: Rate }) {
  // One dot per answer while that is readable, then one dot per 1% of answers.
  const each = r.answers <= 128
  const n = each ? Math.max(r.answers, 1) : 100
  const on = each ? r.choices : Math.round((r.choices / r.answers) * 100)
  return (
    <div className="answers" role="img" aria-label={`${r.choices} of ${r.answers} answers`}>
      {Array.from({ length: n }, (_, i) => <i key={i} className={i < on ? 'on' : ''} style={{ transitionDelay: `${(i % 16) * 9}ms` }} />)}
      {!each && <small>Each dot is 1% of answers</small>}
    </div>
  )
}

/** The same ideas in each class. A small group shows its counts, not a percentage. */
function SideBySide({ r, names }: { r: QuizResults; names: TeachingClass[] }) {
  const all = r.classes!
  return (
    <div className="grid"><section className="side">
      <h2 className="big">Class by class</h2>
      <div className="table-box"><table>
        <thead><tr><th scope="col"><span className="sr">Wrong idea</span></th>{all.map((c) => <th scope="col" key={c.class_id}>{names.find((n) => n.id === c.class_id)?.name ?? 'No class'}<small>{c.respondents} {c.respondents === 1 ? 'student' : 'students'}</small></th>)}</tr></thead>
        <tbody>{r.findings.map((f: Finding) => (
          <tr key={f.misconception_id}><th scope="row">“{f.text}”</th>{all.map((c) => {
            const x = c.findings.find((y) => y.misconception_id === f.misconception_id)
            return <td key={c.class_id}>{x?.rate == null ? '–' : <span className="side-c"><i className={x.flagged ? 'on' : ''} style={{ width: `${12 + Math.sqrt(x.rate) * 44}px` }} /><b>{c.small_group ? `${x.choices} of ${x.answers}` : `${Math.round(x.rate * 100)}%`}</b></span>}</td>
          })}</tr>
        ))}</tbody>
      </table></div>
    </section></div>
  )
}

/** What didn't land. Counts only; the wording never claims more than they show. */
export function Results({ quiz, r, onExclude, onSameGroup, onRepair, repairLabel, sample, reportUrl, onRepairLesson, names = [] }: {
  /** For a review quiz, which covers several lessons. */
  onRepairLesson?: (lessonId: string) => void
  names?: TeachingClass[]
  quiz: Quiz
  r: QuizResults
  onExclude?: (ids: string[]) => void
  onSameGroup?: (same: boolean) => void
  onRepair?: () => void
  repairLabel?: string
  sample?: boolean
  reportUrl?: string
}) {
  const [before, setBefore] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const flagged = r.findings.filter((f) => f.flagged)
  const cmp = r.comparison
  const { guess, swap } = r as QuizResults & ResultExtras
  const pct = (x: number) => Math.round(x * 100)
  const lastOf = (f: Finding) => (f as Finding & LastSeen).last
  // A review quiz answers one question: did the ideas stay away?
  const checked = r.findings.filter((f) => lastOf(f) && f.rate !== null)
  const fewer = checked.filter((f) => f.rate! < lastOf(f)!.rate - 0.05).length
  // The idea the teacher misjudged most, if by enough to matter.
  const surprise = guess && !r.small_group
    ? r.findings.filter((f) => f.rate !== null && guess[f.misconception_id] !== undefined).map((f) => ({ f, was: pct(f.rate!), said: guess[f.misconception_id] })).sort((a, b) => Math.abs(b.was - b.said) - Math.abs(a.was - a.said))[0]
    : undefined
  const nums = ['No', 'One', 'Two', 'Three']
  const title = r.small_group
    ? 'Too few answers to be sure'
    : flagged.length === 0 ? 'No wrong idea stood out' : `${nums[flagged.length] ?? flagged.length} ${flagged.length === 1 ? 'idea' : 'ideas'} didn’t land`
  const number = (id: string) => quiz.questions.findIndex((q) => q.id === id) + 1

  return (
    <div className="results">
      <div className="grid results-top">
        <h2 className="mega">{title}</h2>
        <div className="results-say">
          <p>{r.respondents} {r.respondents === 1 ? 'student' : 'students'}, {quiz.questions.length} questions.{r.small_group && ' With fewer than 10, read these as raw counts, not a pattern.'}</p>
          {checked.length > 0 && !r.small_group && <p>{fewer === checked.length ? 'Every idea is less common than last time.' : fewer ? `${fewer} of ${checked.length} ideas are less common than last time.` : 'No idea is clearly less common than last time.'}</p>}
          {surprise && (Math.abs(surprise.was - surprise.said) >= 15
            ? <p>The surprise: you expected “{surprise.f.text}” in {surprise.said}% of answers. It was {surprise.was}%.</p>
            : <p>You know this class. Every guess was within {Math.max(1, Math.abs(surprise.was - surprise.said))} points.</p>)}
          {sample && <p className="sample-note">Made-up numbers, to show what a real class looks like here.</p>}
          {r.to_settle.length > 0 && <p className="sample-note">{r.to_settle.length} unclear {r.to_settle.length === 1 ? 'mark counts' : 'marks count'} as unanswered until you settle {r.to_settle.length === 1 ? 'it' : 'them'}.</p>}
        </div>
      </div>
      {cmp && (
        <div className="grid cmp">
          <div className="quiz-pick"><Pill aria-label="Which quiz to show">
            <button aria-pressed={before} onClick={() => setBefore(true)}>First quiz</button>
            <button aria-pressed={!before} onClick={() => setBefore(false)}>Second quiz</button>
          </Pill></div>
          <div className="cmp-notes">
            {cmp.notes.map((n) => <p key={n}>{n}</p>)}
            {onSameGroup && (
              <label className="tick"><input type="checkbox" checked={cmp.same_group} onChange={(e) => onSameGroup(e.target.checked)} /> The same students took both</label>
            )}
          </div>
        </div>
      )}
      {r.findings.map((f) => {
        const row = cmp?.rows.find((x) => x.misconception_id === f.misconception_id)
        const show: Rate = before && row ? row.before : f
        const hot = f.flagged && !r.small_group
        return (
          <section key={f.misconception_id} className={`grid idea ${hot ? 'hot' : ''}`} {...(hot ? { 'data-ground': 'red' } : {})}>
            <h3>“{f.text}”</h3>
            <p className="idea-n">
              {show.rate === null ? <b className="none">–</b> : <b><Roll value={show.choices} /></b>} {show.rate === null ? 'No answers to count' : `of ${show.answers} answers`}
              <span>{row?.repaired && !before ? 'Changed after the repair.' : f.questions.filter((q) => !q.excluded).map((q) => `Question ${number(q.question_id)}: ${q.choices} of ${q.answers}`).join('. ') + '.'}</span>
              {lastOf(f) && f.rate !== null && <span className="then-now"><i className="check-ball"><i className={lastOf(f)!.rate >= 0.25 ? 'on' : ''} style={{ width: `${14 + Math.sqrt(lastOf(f)!.rate) * 50}px` }} /></i><i className="check-ball"><i className={f.flagged ? 'on' : ''} style={{ width: `${14 + Math.sqrt(f.rate) * 50}px` }} /></i><span>Last time {pct(lastOf(f)!.rate)}%, on {new Date(lastOf(f)!.at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}. Now {pct(f.rate)}%.</span></span>}
              {!before && guess?.[f.misconception_id] !== undefined && f.rate !== null && <span className="guessed">You guessed {guess[f.misconception_id]}%. It was {pct(f.rate)}%.</span>}
              {!before && !!swap?.ideas[f.misconception_id] && <span className="guessed">After a partner explained it, {swap.ideas[f.misconception_id].still} of {swap.ideas[f.misconception_id].asked} still chose it.</span>}
            </p>
            {show.rate !== null && (hot ? <Pit dark wrong={show.choices} answers={show.answers} label={`${show.choices} of ${show.answers} answers`} /> : <Dots r={show} />)}
            <p className="idea-pass">{f.excerpt ? <><b>{row?.repaired ? 'Linked passage before the repair' : f.linked ? 'Linked passage' : 'Linked passage, changed since'}{f.heading && `, ${f.heading.replace(/\s*\(.*?\)\s*$/, '')}`}</b>{f.excerpt}</> : <b>No passage is linked to this idea</b>}</p>
          </section>
        )
      })}
      {!!r.classes && r.classes.length > 1 && !r.class_id && <SideBySide r={r} names={names} />}
      {onRepairLesson && [...new Map(flagged.filter((f) => f.lesson_id).map((f) => [f.lesson_id!, f])).values()].map((f) => (
        <div className="grid" key={f.lesson_id}><div className="stage-go wide-go"><button className="btn primary large" onClick={() => onRepairLesson(f.lesson_id!)}>Repair “{f.lesson_title}”</button></div></div>
      ))}
      {onRepair && !onRepairLesson && flagged.length > 0 && (
        <div className="grid"><div className="stage-go wide-go">
          <button className="btn primary large" onClick={onRepair}>{repairLabel}</button>
          <p className="muted">You see every change before it reaches the lesson.</p>
        </div></div>
      )}
      {reportUrl && (
        <div className="grid"><div className="stage-go wide-go">
          <a className={`btn large ${flagged.length ? '' : 'primary'}`} href={reportUrl} download>Download the class report</a>
          <p className="muted">A PDF with these counts and no names.</p>
        </div></div>
      )}
      <div className="grid by-q">
        <h2 className="big">Question by question</h2>
        <ol>
          {quiz.questions.map((q, n) => {
            const c = r.counts[q.id] ?? {}
            const most = Math.max(1, ...q.options.map((o) => c[o.key] ?? 0))
            const out = r.excluded.includes(q.id)
            const isOpen = open === q.id
            return (
              <li key={q.id} className={out ? 'out' : ''}>
                <button className="q-line" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : q.id)}>
                  <span>{n + 1}. {q.text}</span>
                  <span className="mini" aria-hidden="true">{q.options.map((o) => <i key={o.key} className={o.correct ? 'right' : ''} style={{ height: `${10 + ((c[o.key] ?? 0) / most) * 90}%` }} />)}</span>
                </button>
                {isOpen && (
                  <div className="q-more">
                    {q.options.map((o) => (
                      <p key={o.key} className={o.correct ? 'right' : ''}>
                        <b>{o.key}</b><span>{o.text}</span><i style={{ transform: `scaleX(${(c[o.key] ?? 0) / most})` }} /><em>{c[o.key] ?? 0}</em>
                      </p>
                    ))}
                    {!!c.blank && <p className="muted small">{c.blank} left it blank</p>}
                    {onExclude && (
                      <label className="tick"><input type="checkbox" checked={out} onChange={() => onExclude(out ? r.excluded.filter((x) => x !== q.id) : [...r.excluded, q.id])} /> This question was confusing, leave it out</label>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ol>
      </div>
    </div>
  )
}
