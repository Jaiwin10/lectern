import { useRef, useState } from 'react'
import { api, errorText } from '../api'
import type { Lesson, LessonPlan, SectionKind } from '../types'
import { Menu } from './Menu'

const KINDS: Record<Exclude<SectionKind, 'watch'>, string> = {
  hook: 'Opening', refresher: 'Refresher', explain: 'Explain', example: 'Worked example', practice: 'Practice',
  activity: 'Activity', discussion: 'Discussion', check: 'Check', recap: 'Recap',
}
const DOING = new Set<string>(['practice', 'activity', 'discussion', 'check'])
type Row = LessonPlan['sections'][number] & { key: number }
let serial = 0
const rowsOf = (p: LessonPlan): Row[] => p.sections.filter((s) => s.kind !== 'watch').map((s) => ({ ...s, key: ++serial }))

/** Give a section `by` more minutes and take them from the longest others, so the total never moves. */
export function shift(rows: Row[], key: number, by: number): Row[] {
  const next = rows.map((r) => ({ ...r }))
  const own = next.find((r) => r.key === key)
  for (let n = Math.abs(by); own && n > 0; n--) {
    const others = next.filter((r) => r.key !== key)
    const other = by > 0
      ? others.filter((r) => r.minutes > 1).sort((a, b) => b.minutes - a.minutes)[0]
      : others.sort((a, b) => a.minutes - b.minutes)[0]
    if (!other || (by < 0 && own.minutes <= 1)) break
    own.minutes += Math.sign(by)
    other.minutes -= Math.sign(by)
  }
  return next
}

/** The lesson before it is written: one bubble per section, as big as its minutes. */
export function Plan({ lesson, onLesson }: { lesson: Lesson; onLesson: (l: Lesson) => void }) {
  const plan = lesson.plan
  const [rows, setRows] = useState<Row[]>(() => (plan ? rowsOf(plan) : []))
  const [needs, setNeeds] = useState(() => plan?.needs ?? [])
  const [country, setCountry] = useState(lesson.country)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const list = useRef<HTMLOListElement>(null)
  if (!plan) return <p className="lead">This lesson was made before plans existed. Writing it again makes one.</p>

  const written = !!lesson.content
  const longest = Math.max(...rows.map((r) => r.minutes), 1)
  const edit = (key: number, change: Partial<Row>) => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...change } : r)))
  const move = (i: number, by: number) => setRows((all) => {
    const next = [...all]
    const [row] = next.splice(i, 1)
    next.splice(i + by, 0, row)
    return next
  })
  const remove = (key: number) => setRows((all) => {
    const gone = all.find((r) => r.key === key)!
    const rest = all.filter((r) => r.key !== key).map((r) => ({ ...r }))
    for (let n = gone.minutes; n > 0; n--) [...rest].sort((a, b) => a.minutes - b.minutes)[0].minutes++
    return rest
  })
  const add = () => {
    const key = ++serial
    setRows((all) => shift([...all.slice(0, -1), { key, title: '', kind: 'activity', minutes: 0, covers: '' }, ...all.slice(-1)], key, 5))
    requestAnimationFrame(() => list.current?.querySelector<HTMLElement>(`[data-key='${key}'] textarea`)?.focus())
  }
  const go = async () => {
    setSending(true)
    setError(null)
    try {
      await api.savePlan(lesson.id, {
        sections: rows.map(({ key: _, ...s }) => s),
        // The searches belong to the question they came with; a reworded question searches for itself.
        needs: needs.filter((n) => n.question.trim()).map((n) => {
          const was = plan.needs.find((x) => x.id === n.id)
          return was?.question === n.question ? n : { ...n, queries: [n.question.slice(0, 120)] }
        }),
        country: country.trim(),
      })
      onLesson(await api.run(lesson.id, written && country.trim() === lesson.country && JSON.stringify(needs) === JSON.stringify(plan.needs) ? 'draft' : 'research'))
    } catch (e) {
      setError(errorText(e))
      setSending(false)
    }
  }

  return (
    <div className="plan">
      <div className="plan-head">
        <h2 className="big">{written ? 'The plan behind this lesson' : 'Shape it before it’s written'}</h2>
        <p>{lesson.minutes} minutes. Solid bubbles are for doing, clear ones for listening and reading. Give one section time and it comes from the longest other one.</p>
      </div>
      <ol className="plan-rows" ref={list}>
        {rows.map((r, i) => (
          <li key={r.key} data-key={r.key}>
            <span className="plan-time">
              <button type="button" aria-label={`Less time for ${r.title || 'this section'}`} disabled={r.minutes <= 1} onClick={() => setRows(shift(rows, r.key, -1))}>−</button>
              <span className={`plan-ball ${DOING.has(r.kind) ? 'on' : ''}`} style={{ '--d': `${46 + 58 * Math.sqrt(r.minutes / longest)}px` } as React.CSSProperties}><b>{r.minutes}</b><small>min</small></span>
              <button type="button" aria-label={`More time for ${r.title || 'this section'}`} onClick={() => setRows(shift(rows, r.key, 1))}>+</button>
            </span>
            <span className="plan-text">
              <textarea className="plan-title" rows={1} value={r.title} maxLength={120} placeholder="Name this section" aria-label={`Section ${i + 1} title`} onChange={(e) => edit(r.key, { title: e.target.value.replace(/\n/g, ' ') })} />
              <textarea value={r.covers} maxLength={400} rows={1} placeholder="What happens here" aria-label={`What happens in section ${i + 1}`} onChange={(e) => edit(r.key, { covers: e.target.value })} />
            </span>
            <span className="plan-tools">
              <Menu label={KINDS[r.kind as keyof typeof KINDS] ?? r.kind}>
                {Object.entries(KINDS).map(([k, label]) => <button type="button" key={k} aria-current={k === r.kind || undefined} onClick={() => edit(r.key, { kind: k as SectionKind })}>{label}</button>)}
              </Menu>
              <button type="button" aria-label={`Move ${r.title || 'section'} up`} disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
              <button type="button" aria-label={`Move ${r.title || 'section'} down`} disabled={i === rows.length - 1} onClick={() => move(i, 1)}>↓</button>
              <button type="button" className="far" aria-label={`Remove ${r.title || 'section'}`} disabled={rows.length <= 4} onClick={() => remove(r.key)}>×</button>
            </span>
          </li>
        ))}
      </ol>
      {rows.length < 12 && <button type="button" className="btn plain" onClick={add}>Add a section</button>}

      {(plan.country_note || country) && (
        <label className="plan-country">
          <b>Which country or curriculum?</b>
          <span>{plan.country_note}</span>
          <input value={country} maxLength={80} placeholder="For example, India, CBSE Class 9" onChange={(e) => setCountry(e.target.value)} />
        </label>
      )}

      <div className="plan-needs">
        <h3>What the research has to answer</h3>
        <p className="muted">The lesson is only written from sources that answer these.</p>
        <ul>
          {needs.map((n, i) => (
            <li key={n.id}>
              <textarea rows={1} maxLength={300} value={n.question} aria-label={`Question ${i + 1}`} onChange={(e) => setNeeds(needs.map((x) => (x === n ? { ...n, question: e.target.value } : x)))} />
              {needs.length > 1 && <button type="button" aria-label={`Remove question ${i + 1}`} onClick={() => setNeeds(needs.filter((x) => x !== n))}>×</button>}
            </li>
          ))}
        </ul>
        {needs.length < 8 && <button type="button" className="btn plain" onClick={() => setNeeds([...needs, { id: `new-${++serial}`, question: '', queries: [] }])}>Add a question</button>}
      </div>

      <div className="actions plan-go">
        <button type="button" className="btn primary large" disabled={sending || lesson.busy} onClick={go}>{sending ? 'Starting…' : written ? 'Write it again from this plan' : 'Research and write this'}</button>
        {written && <p className="muted">The current text stays in History.</p>}
      </div>
      {error && <p className="doubt-note" role="alert">{error}</p>}
    </div>
  )
}
