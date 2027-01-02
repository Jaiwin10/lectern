import { useCallback, useEffect, useState } from 'react'
import { dirOf } from '../join/words'
import { derived as api, errorText } from '../api'
import type { Derived, DerivedKind, Lesson, Slide } from '../types'
import { ago } from '../util'
import { Icon } from './Icon'
import { Markdown, sourceIndex } from './Markdown'
import { Pill } from './Pill'
import { Waiting } from './class/Waiting'
import { useWork } from './class/useWork'

export const KINDS: { key: DerivedKind; name: string; text: string; doing: string }[] = [
  { key: 'support', name: 'Easier version', text: 'Shorter sentences, key words and hints. Same objective and timings.', doing: 'Writing the easier version' },
  { key: 'stretch', name: 'Harder version', text: 'A real challenge for each section, with a hint. Answers stay in your notes.', doing: 'Writing the harder version' },
  { key: 'notes', name: 'Study notes', text: 'What a student rereads the week before a test.', doing: 'Writing the study notes' },
  { key: 'worksheet', name: 'Worksheet', text: 'Eight to ten tasks, with the answers kept separate.', doing: 'Writing the worksheet' },
  { key: 'slides', name: 'Slides', text: 'Ideas, questions with answers, and activities, with speaker notes.', doing: 'Planning the slides' },
]

/** A question alone fills the slide with glass, as in the PowerPoint file. */
const asks = (s: Slide) => s.kind !== 'question' && /[?？؟]\s*$/.test(s.title) && s.bullets.length < 2 && !s.equation && !s.diagram

/** Five things made only from the checked lesson. */
export function Material({ lesson, dirty, onLesson }: { lesson: Lesson; dirty: boolean; onLesson: () => Promise<unknown> }) {
  const [list, setList] = useState<Derived[] | null>(null)
  const [open, setOpen] = useState<DerivedKind | null>(() => KINDS.find((k) => `#${k.key}` === window.location.hash)?.key ?? null)
  const { work, error, setError, run, job } = useWork()
  const load = useCallback(() => api.list(lesson.id).then(setList, (e) => setError(errorText(e))), [lesson.id, setError])
  useEffect(() => { if (!lesson.busy) load() }, [load, lesson.busy])

  const make = async (k: DerivedKind) => {
    const name = KINDS.find((x) => x.key === k)!
    if (list?.some((d) => d.kind === k) && !window.confirm(`Make the ${name.name.toLowerCase()} again? This replaces the one you have, including your edits.`)) return
    const ok = await job(name.doing, () => api.make(lesson.id, k))
    onLesson()
    if (ok) { await load(); setOpen(k) }
  }
  if (work) return <div className="material-wait"><Waiting label={work.label} since={work.since} /></div>
  if (lesson.busy) return <div className="material-wait"><Waiting label="Lectern is still working on this lesson" /></div>
  if (!list) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>
  const shown = list.find((d) => d.kind === open)
  const kind = KINDS.find((k) => k.key === open)

  return (
    <div className="material">
      {error && <p className="doubt-note" role="alert">{error}</p>}
      {shown && kind ? (
        <Opened key={`${shown.kind}${shown.created_at}`} lesson={lesson} d={shown} name={kind.name} dirty={dirty} onBack={() => setOpen(null)} onAgain={() => make(shown.kind)}
          onSave={async (text) => { const s = await run(null, () => api.save(lesson.id, shown.kind, text)); if (s) setList(list.map((x) => (x.kind === s.kind ? s : x))); return !!s }}
          onRemove={async () => { if (!window.confirm(`Delete the ${kind.name.toLowerCase()}?`)) return; await run(null, () => api.remove(lesson.id, shown.kind)); setOpen(null); load() }} />
      ) : (
        <>
          <h2 className="big">Make more from this lesson</h2>
          <p className="lead">Everything here uses only what the lesson says, then is compared with it.</p>
          {dirty && <p className="recs-note">You have unsaved edits. New material uses the last saved version.</p>}
          <ul className="makes">
            {KINDS.map((k) => {
              const d = list.find((x) => x.kind === k.key)
              return (
                <li key={k.key} className={d ? 'made' : ''}>
                  <h3>{k.name}</h3><p>{k.text}</p>
                  {d && <p className="makes-state">{d.stale ? <b className="bad-text">The lesson has changed since</b> : `Made ${ago(d.created_at)}`}{d.notes.length > 0 && `. ${d.notes.length} ${d.notes.length === 1 ? 'thing' : 'things'} to look at`}</p>}
                  <div className="actions">{d ? <button className="btn primary" onClick={() => setOpen(k.key)}>Open</button> : <button className="btn" onClick={() => make(k.key)}>Make {k.key === 'slides' || k.key === 'notes' ? 'them' : 'it'}</button>}</div>
                </li>
              )
            })}
            <li><h3>The lesson in Word</h3><p>The full text, to edit your own way.</p><div className="actions"><a className="btn" href={api.lessonWordUrl(lesson.id)} download>Teacher</a><a className="btn" href={api.lessonWordUrl(lesson.id, true)} download>Student</a></div></li>
          </ul>
        </>
      )}
    </div>
  )
}

function Opened({ lesson, d, name, dirty, onBack, onAgain, onSave, onRemove }: { lesson: Lesson; d: Derived; name: string; dirty: boolean; onBack: () => void; onAgain: () => void; onSave: (t: string) => Promise<boolean>; onRemove: () => void }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(d.content)
  const changed = text !== d.content
  return (
    <>
      <div className="made-bar">
        <button className="btn plain" onClick={() => { if (!changed || window.confirm('Leave without saving your changes?')) onBack() }}>All material</button>
        {!d.slides && <Pill aria-label="View"><button aria-pressed={!editing} onClick={() => setEditing(false)}>Read</button><button aria-pressed={editing} onClick={() => setEditing(true)}>Edit</button></Pill>}
        <span className="spacer" />
        {changed ? <button className="btn primary" onClick={() => onSave(text)}>Save changes</button>
          : d.slides ? <a className="btn primary" href={api.slidesUrl(lesson.id)} download>Download for PowerPoint</a>
          : <><a className="btn" href={api.wordUrl(lesson.id, d.kind, true)} download>Word, for students</a><a className="btn primary" href={api.wordUrl(lesson.id, d.kind)} download>Word, for you</a></>}
      </div>
      <h2 className="big">{name}</h2>
      {d.stale && <div className="notice warn"><p><b>The lesson has changed since this was made.</b> Make it again so both say the same.</p><button className="btn" disabled={dirty} onClick={onAgain}>Make it again</button></div>}
      {d.notes.length > 0 && (
        <section className="made-notes"><h3><Icon name="alert" /> Look at {d.notes.length === 1 ? 'this' : 'these'} before you use it</h3>
          <ul>{d.notes.map((n, i) => <li key={i}>{n.excerpt && <q>{n.excerpt}</q>}<span>{n.note}</span></li>)}</ul>
        </section>
      )}
      {d.slides ? (
        <ol className="deck">
          {d.slides.map((s, i) => (
            <li key={i}><div className={`slide ${asks(s) ? 'asks' : ''}`} dir={dirOf(lesson.language)} data-ground={asks(s) ? 'red' : undefined}><h3>{s.title}</h3>{s.equation && <Markdown text={`$$${s.equation}$$`} sources={{}} />}{!!s.minutes && <b className="slide-time">{s.minutes} min</b>}{s.bullets.length > 0 && <ul className={s.kind ?? 'idea'}>{s.bullets.map((b, n) => <li key={n} className={s.answer === n + 1 ? 'right' : ''}>{s.kind === 'question' ? <b>{'ABCD'[n]}</b> : s.kind === 'activity' ? <b>{n + 1}</b> : null}<Markdown text={b} sources={{}} /></li>)}</ul>}{s.diagram && <Markdown text={`\`\`\`${s.diagram.startsWith('{') ? 'figure' : 'mermaid'}\n${s.diagram}\n\`\`\``} sources={{}} />}<small>{i + 1}</small></div>{s.notes && <p className="muted">{s.notes}</p>}</li>
          ))}
        </ol>
      ) : editing ? <div className="split one"><textarea aria-label={`${name} text`} value={text} onChange={(e) => setText(e.target.value)} /></div>
        : <article className="prose made-text" lang={lesson.language || "en"} dir={dirOf(lesson.language)}><Markdown text={text} sources={sourceIndex(lesson.research)} /></article>}
      <div className="actions made-foot"><button className="btn plain" disabled={dirty} onClick={onAgain}>Make it again</button><button className="btn plain far" onClick={onRemove}>Delete</button></div>
    </>
  )
}
