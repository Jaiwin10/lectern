import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { ApiError, api, errorText } from '../api'
import { GoLink, useGo } from '../fx/go'
import type { DerivedKind, LessonSummary, ServerStatus } from '../types'
import { clockTime, readStorage, writeStorage } from '../util'
import { Check } from './Check'
import { Features } from './Features'
import { Glass } from './Glass'
import { Icon } from './Icon'
import { LessonIndex } from './Library'
import { SetupRow, useSetup } from './Setup'

const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const plain = (s: string) => s.toLowerCase().replace(/\s+/g, ' ').trim()

const ALSO: { key: DerivedKind; name: string }[] = [
  { key: 'slides', name: 'Slides' },
  { key: 'worksheet', name: 'Worksheet' },
  { key: 'notes', name: 'Study notes' },
  { key: 'support', name: 'Easier version' },
  { key: 'stretch', name: 'Harder version' },
]
const KEY = 'lectern:also'
function useAlso() {
  const [also, setAlso] = useState<DerivedKind[]>(() => {
    try {
      const kept = JSON.parse(readStorage(KEY) ?? 'null')
      if (Array.isArray(kept)) return ALSO.map((a) => a.key).filter((k) => kept.includes(k))
    } catch { /* start fresh */ }
    return ['slides', 'worksheet', 'notes']
  })
  const toggle = (k: DerivedKind) => setAlso((now) => {
    const next = now.includes(k) ? now.filter((x) => x !== k) : [...now, k]
    writeStorage(KEY, JSON.stringify(next))
    return next
  })
  return [also, toggle] as const
}

/** The home page is a search bar: type any topic and get everything needed to teach it. */
export function Home({ lessons, status, onCreated }: { lessons: LessonSummary[] | null; status: ServerStatus | null; onCreated: () => void }) {
  const go = useGo()
  const fresh = useLocation().pathname === '/new'
  const foot = useRef<HTMLFormElement>(null)
  const press = useRef<HTMLElement>(null)
  const box = useRef<HTMLInputElement>(null)
  const [topic, setTopic] = useState('')
  const [objective, setObjective] = useState('')
  const [audience, setAudience] = useState('')
  const [setup, setSetup] = useSetup()
  const [also, toggle] = useAlso()
  const [first, setFirst] = useState(false)
  const [fields, setFields] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [asked, setAsked] = useState('') // the topic Lectern has already asked about
  const noKey = status?.llm.configured === false

  useEffect(() => { document.title = topic.trim() ? `${topic.trim()} | Lectern` : 'Lectern'; return () => { document.title = 'Lectern' } }, [topic])
  useEffect(() => { if (fresh) box.current?.focus() }, [fresh])

  const submit = async () => {
    if (sending || noKey) return
    const local: Record<string, string> = {}
    if (!topic.trim()) local.title = 'Type a topic first.'
    setFields(local)
    setError(null)
    if (local.title) { box.current?.focus(); return }
    setSending(true)
    try {
      const goal = upper(objective.trim())
      const lesson = await api.create(topic.trim(), goal && goal.replace(/[^.!?。।؟]$/, '$&.'), { ...setup, audience: audience.trim(), also, review_plan: first, any_subject: asked === topic.trim() })
      onCreated()
      go(`/lessons/${lesson.id}`)
    } catch (err) {
      if (err instanceof ApiError && err.fields) setFields(err.fields)
      if (err instanceof ApiError && err.fields?.subject) setAsked(topic.trim())
      setError(errorText(err))
      setSending(false)
    }
  }
  const later = status?.llm.waiting_until
  const problem = fields.title ?? fields.objective ?? error
  const typed = plain(topic)
  const had = typed.length > 2 ? (lessons ?? []).filter((l) => plain(l.title).includes(typed)).slice(0, 3) : []

  return (
    <>
      <section className="press" data-ground="red" ref={press}>
        <Glass text={topic.trim() || 'Welcome to Lectern'} foot={foot} top={84} />
        <form ref={foot} className="grid press-form" role="search" onSubmit={(e) => { e.preventDefault(); submit() }}>
          <div className="ask-topic">
            {/* The glass draws the welcome, so the heading repeats it only for screen readers. */}
            <h1><span className="sr">Welcome to Lectern. </span>Your go-to study and teaching material generator</h1>
            <label htmlFor="topic">What are you teaching?</label>
          </div>
          <div className={`topic-bar ${fields.title ? 'invalid' : ''}`}>
            <Icon name="search" size={26} />
            <input
              id="topic" ref={box} type="text" enterKeyHint="search" autoComplete="off" maxLength={150} value={topic} placeholder="Topic and subject, like entropy in physics"
              aria-invalid={!!fields.title} aria-describedby="topic-help" onChange={(e) => { setTopic(e.target.value); setFields({}); setError(null) }}
            />
            <button className="btn primary" type="submit" disabled={sending || noKey}>{sending ? 'Starting…' : first ? 'Plan it' : 'Make it'}</button>
          </div>
          <div className="topic-help" id="topic-help">
            {fields.subject ? (
              <p role="alert"><b>{fields.subject}</b></p>
            ) : problem ? (
              <p className="error" role="alert">{problem}</p>
            ) : noKey ? (
              <p className="error" role="alert">Add an API key for {status.llm.provider} to the <code>.env</code> file, then restart Lectern.</p>
            ) : later ? (
              <p><b>Today’s free AI allowance is used up.</b> You can still start: Lectern will make this by itself, from {clockTime(later)}.</p>
            ) : had.length ? (
              <p>You already have {had.map((l, i) => <span key={l.id}>{i > 0 && ', '}<GoLink to={`/lessons/${l.id}`}>{l.title}</GoLink></span>)}.</p>
            ) : (
              <p>Lectern finds sources, writes the lesson and checks each claim against them. It takes a few minutes.</p>
            )}
          </div>
          <fieldset className="also">
            <legend>You get a full lesson and</legend>
            {ALSO.map((a) => (
              <label key={a.key}><input type="checkbox" checked={also.includes(a.key)} onChange={() => toggle(a.key)} /><span><Icon name="check" size={16} />{a.name}</span></label>
            ))}
          </fieldset>
          <SetupRow status={status} setup={setup} onChange={setSetup} drop={press} />
          <details className="topic-more" open={!!fields.objective || undefined}>
            <summary>More choices<Icon name="down" size={16} /></summary>
            <div>
              <label>What students should be able to do<input type="text" maxLength={600} value={objective} placeholder="Leave empty and Lectern decides" aria-invalid={!!fields.objective} onChange={(e) => setObjective(e.target.value)} /></label>
              <label>Who they are<input type="text" maxLength={200} value={audience} placeholder="For example, evening class, mixed ages" onChange={(e) => setAudience(e.target.value)} /></label>
              <label className="switch"><input type="checkbox" checked={first} onChange={(e) => setFirst(e.target.checked)} /><span aria-hidden="true" />Show me the plan before writing</label>
            </div>
          </details>
        </form>
      </section>
      <Check />
      <Features />
      {!!lessons?.length && (
        <section className="recent">
          <div className="grid"><h2 className="big">Your latest lessons</h2></div>
          <LessonIndex lessons={lessons.slice(0, 4)} />
        </section>
      )}
    </>
  )
}
