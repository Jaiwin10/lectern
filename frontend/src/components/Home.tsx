import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { ApiError, api, errorText } from '../api'
import { useGo } from '../fx/go'
import { isCalm } from '../fx/motion'
import { TOPICS } from '../sample'
import type { LessonSummary, ServerStatus } from '../types'
import { Blank } from './Blank'
import { Drum } from './Drum'
import { FindIt } from './FindIt'
import { Halftone, type HalftoneHandle } from './Halftone'
import { LessonIndex } from './Library'

const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1).replace(/\.$/, '')
const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

/** The home page is the tool: say what you teach, and it prints as you type. */
export function Home({ lessons, status, onCreated }: { lessons: LessonSummary[] | null; status: ServerStatus | null; onCreated: () => void }) {
  const go = useGo()
  const fresh = useLocation().pathname === '/new'
  const print = useRef<HalftoneHandle>(null)
  const [pick, setPick] = useState(0)
  const [title, setTitle] = useState(TOPICS[0].title)
  const [objective, setObjective] = useState(lower(TOPICS[0].objective))
  const [audience, setAudience] = useState('')
  const [fields, setFields] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const noKey = status?.llm.configured === false

  useEffect(() => { document.title = title.trim() ? `${title.trim()} | Lectern` : 'Lectern'; return () => { document.title = 'Lectern' } }, [title])

  const roll = (i: number) => {
    setPick(i)
    setTitle(TOPICS[i].title)
    setObjective(lower(TOPICS[i].objective))
    setFields({})
  }
  const retitle = (t: string) => {
    setTitle(t)
    // A ready-made objective only fits its own topic.
    if (objective === lower(TOPICS[pick].objective)) setObjective('')
  }
  const submit = async () => {
    if (sending || noKey) return
    const local: Record<string, string> = {}
    if (title.trim().length < 3) local.title = 'Say what you are teaching.'
    if (objective.trim().split(/\s+/).length < 4) local.objective = 'Say what students will be able to do, in at least four words.'
    setFields(local)
    setError(null)
    if (Object.keys(local).length) return
    setSending(true)
    try {
      const lesson = await api.create(title.trim(), upper(objective.trim()).replace(/[^.!?]$/, '$&.'), audience.trim())
      onCreated()
      if (!isCalm()) {
        window.scrollTo({ top: 0 })
        print.current?.fill()
        await new Promise((r) => window.setTimeout(r, 520))
      }
      go(`/lessons/${lesson.id}`)
    } catch (err) {
      if (err instanceof ApiError && err.fields) setFields(err.fields)
      setError(errorText(err))
      setSending(false)
    }
  }
  const problem = fields.title ?? fields.objective ?? error

  return (
    <>
      <section className="press">
        <Halftone ref={print} text={title} className="press-word" />
        <form className="grid press-form" onSubmit={(e) => { e.preventDefault(); submit() }}>
          <h1 className="say">
            Teach{' '}
            <Blank label="Topic" value={title} onChange={retitle} placeholder="any topic" invalid={fields.title} onEnter={submit} max={150} autoFocus={fresh} />{' '}
            to{' '}
            <Blank label="Who it is for (optional)" value={audience} onChange={setAudience} placeholder="anyone" onEnter={submit} max={200} />{' '}
            so they can{' '}
            <Blank label="What students will be able to do" value={objective} onChange={setObjective} placeholder="explain, compare or build something" invalid={fields.objective} onEnter={submit} />
            .
          </h1>
          <div className="press-side">
            <p id="drum-l">Type over any underlined words, or roll to a ready-made topic.</p>
            <Drum items={TOPICS.map((t) => t.title)} index={pick} onPick={roll} label="Ready-made topics" />
          </div>
          <div className="press-go">
            <button className="btn primary huge" type="submit" disabled={sending || noKey}>
              {sending ? 'Starting…' : 'Write this lesson'}
            </button>
            {problem ? (
              <p className="error" id="say-error" role="alert">{problem}</p>
            ) : noKey ? (
              <p className="error" role="alert">
                Add an API key for {status.llm.provider} to the <code>.env</code> file, then restart Lectern.
              </p>
            ) : (
              <p>45 minutes, with sources cited and two reviews. Ready in about two minutes.</p>
            )}
          </div>
        </form>
      </section>
      <FindIt />
      {!!lessons?.length && (
        <section className="recent">
          <h2 className="grid"><span>Your latest lessons</span></h2>
          <LessonIndex lessons={lessons.slice(0, 4)} />
        </section>
      )}
    </>
  )
}
