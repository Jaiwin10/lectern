import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { classes as api, errorText, loop } from '../api'
import { GoLink, useGo } from '../fx/go'
import type { Memory, RememberedIdea } from '../types'
import { NewClass, useClasses } from './ClassMenu'
import { Waiting } from './class/Waiting'
import { useWork } from './class/useWork'

const day = (ts: number) => new Date(ts * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
const GROUPS = [
  { key: 'came_back', title: 'Came back', text: 'Gone in one check, common again in the last one.' },
  { key: 'still_common', title: 'Still common', text: 'Seen in the last check.' },
  { key: 'holding', title: 'Not common last time', text: 'Worth another look on the date shown.' },
] as const

/** Every class, and what each one has shown over time. */
export function ClassesPage() {
  const { id } = useParams()
  const c = useClasses()
  const go = useGo()
  const here = c.list.find((x) => x.id === id)
  const [name, setName] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [due, setDue] = useState<Record<string, number>>({})
  useEffect(() => {
    if (id) return
    c.list.forEach((x) => api.memory(x.id).then((m) => setDue((d) => ({ ...d, [x.id]: m.due })), () => undefined))
  }, [id, c.list])
  if (!c.ready) return <p className="grid"><span className="muted">Loading your classes…</span></p>
  if (id && id !== 'all' && !here)
    return <div className="grid"><div className="empty"><h1>This class isn’t here</h1><p>It may have been deleted. Its answers are kept without a class.</p><GoLink to="/classes" className="btn primary">See your classes</GoLink></div></div>

  if (!id)
    return (
      <>
        <header className="grid page-top"><h1 className="mega">Classes</h1></header>
        <div className="grid"><p className="lead">A class is only a name, so its results stay together. No students are listed.</p></div>
        <ul className="class-balls">
          {c.list.map((x) => <li key={x.id}><GoLink to={`/classes/${x.id}`} data-cursor="Open"><span>{x.name}{due[x.id] > 0 && <small>{due[x.id]} to check again</small>}</span></GoLink></li>)}
          <li><GoLink to="/classes/all" className="clear" data-cursor="Open"><span>All classes</span></GoLink></li>
        </ul>
        <div className="grid"><div className="light-form"><NewClass onMade={(made) => { c.refresh(); go(`/classes/${made.id}`) }} /></div></div>
      </>
    )

  const rename = async () => {
    if (!here || name === null || !name.trim() || name === here.name) return setName(null)
    try { await api.rename(here.id, name); await c.refresh(); setName(null); setError(null) } catch (e) { setError(errorText(e)) }
  }
  const remove = async () => {
    if (!here || !window.confirm(`Delete “${here.name}”? Its answers are kept, without a class.`)) return
    try { await api.remove(here.id); await c.refresh(); go('/classes') } catch (e) { setError(errorText(e)) }
  }
  return (
    <>
      <header className="grid page-top class-top">
        {name === null ? <h1 className="mega">{here?.name ?? 'All classes'}</h1> : (
          <input className="mega" aria-label="Class name" autoFocus maxLength={60} value={name} onChange={(e) => setName(e.target.value)} onBlur={rename} onKeyDown={(e) => { if (e.key === 'Enter') rename(); if (e.key === 'Escape') setName(null) }} />
        )}
        {here && name === null && <p className="class-tools"><button className="btn plain" onClick={() => setName(here.name)}>Rename</button><button className="btn plain far" onClick={remove}>Delete class</button></p>}
      </header>
      {error && <div className="grid"><p className="doubt-note" role="alert">{error}</p></div>}
      <MemoryView key={id} classId={here?.id ?? null} onReview={(lessonId) => { c.choose(here?.id ?? null); go(`/lessons/${lessonId}/class`) }} />
    </>
  )
}

function MemoryView({ classId, onReview }: { classId: string | null; onReview: (lessonId: string) => void }) {
  const [m, setM] = useState<Memory | null>(null)
  const { work, error, setError, job } = useWork()
  const load = useCallback(() => api.memory(classId).then(setM, (e) => setError(errorText(e))), [classId, setError])
  useEffect(() => { load() }, [load])
  const review = async () => {
    const made = await job('Writing a quiz on what this class should be asked again', () => api.review(classId))
    if (made) { const q = await loop.quiz(made.quiz_id); onReview(q.lesson_id) }
  }
  if (work) return <div className="class"><Waiting label={work.label} since={work.since} /></div>
  if (!m) return <p className="grid">{error ? <span className="error" role="alert">{error}</span> : <span className="muted">Looking back…</span>}</p>
  if (!m.ideas.length)
    return <div className="grid"><div className="empty"><h2>Nothing to remember yet</h2><p>After this class takes a quiz, its wrong ideas appear here, with a date to check each one again.</p><GoLink to="/lessons" className="btn primary">Choose a lesson to quiz</GoLink></div></div>
  return (
    <div className="grid memory">
      <section className="memory-go" data-ground="red">
        <h2 className="big">{m.due ? `${m.due} ${m.due === 1 ? 'idea is' : 'ideas are'} due another check` : `Next check on ${day(Math.min(...m.ideas.map((i) => i.next_check)))}`}</h2>
        <p>{m.can_review ? 'One short quiz asks about the three that have waited longest, with new questions.' : 'A mixed quiz needs three ideas this class has been asked about.'}</p>
        {m.can_review && <div className="actions"><button className="btn large" onClick={review}>{m.due ? 'Write the review quiz' : 'Write one early'}</button></div>}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
      {GROUPS.map((g) => {
        const ideas = m.ideas.filter((i) => i.status === g.key)
        return ideas.length > 0 && (
          <section key={g.key} className="memory-group">
            <h2>{g.title}</h2><p className="muted">{g.text}</p>
            <ul>{ideas.map((i) => <Idea key={i.misconception_id} idea={i} />)}</ul>
          </section>
        )
      })}
    </div>
  )
}

/** One bubble per check, as big as the share of answers that showed the idea. */
function Idea({ idea }: { idea: RememberedIdea }) {
  return (
    <li>
      <div><h3>“{idea.text}”</h3><p><GoLink to={`/lessons/${idea.lesson_id}`}>{idea.lesson_title}</GoLink></p></div>
      <ol className="seen-at" aria-label="Checks so far">
        {idea.history.slice(-8).map((h) => (
          <li key={h.quiz_id}><span className="check-ball"><i className={h.flagged ? 'on' : ''} style={{ width: `${14 + Math.sqrt(h.rate) * 50}px` }} /></span><b>{Math.round(h.rate * 100)}%</b><small>{day(h.at)}</small></li>
        ))}
      </ol>
      <p className={idea.due ? 'due' : 'muted'}>{idea.due ? 'Check now' : `Check on ${day(idea.next_check)}`}</p>
    </li>
  )
}
