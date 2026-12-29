import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { ApiError, api, errorText } from '../api'
import { useGo } from '../fx/go'
import { TOPICS } from '../sample'
import type { LessonSummary, ServerStatus } from '../types'
import { clockTime } from '../util'
import { Blank } from './Blank'
import { Check } from './Check'
import { Features } from './Features'
import { Glass, type GlassHandle } from './Glass'
import { LessonIndex } from './Library'
import { SetupRow, useSetup } from './Setup'
import { TopicBubbles } from './TopicBubbles'

const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1).replace(/\.$/, '')
const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

/** The home page is the tool: say what you teach, and it prints as you type. */
export function Home({ lessons, status, onCreated }: { lessons: LessonSummary[] | null; status: ServerStatus | null; onCreated: () => void }) {
  const go = useGo()
  const fresh = useLocation().pathname === '/new'
  const foot = useRef<HTMLFormElement>(null)
  const glass = useRef<GlassHandle>(null)
  const [pick, setPick] = useState(0)
  const [title, setTitle] = useState(TOPICS[0].title)
  const [objective, setObjective] = useState(lower(TOPICS[0].objective))
  const [audience, setAudience] = useState('')
  const [setup, setSetup] = useSetup()
  const [first, setFirst] = useState(false)
  const press = useRef<HTMLElement>(null)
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
    if (t !== TOPICS[pick]?.title) setPick(-1)
    // A ready-made objective only fits its own topic.
    if (TOPICS[pick] && objective === lower(TOPICS[pick].objective)) setObjective('')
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
      const lesson = await api.create(title.trim(), upper(objective.trim()).replace(/[^.!?]$/, '$&.'), { ...setup, audience: audience.trim(), review_plan: first })
      onCreated()
      go(`/lessons/${lesson.id}`)
    } catch (err) {
      if (err instanceof ApiError && err.fields) setFields(err.fields)
      setError(errorText(err))
      setSending(false)
    }
  }
  const later = status?.llm.waiting_until
  const problem = fields.title ?? fields.objective ?? error

  return (
    <>
      <section className="press" data-ground="red" ref={press}>
        <Glass ref={glass} text={title} foot={foot} top={84} span={0.62} />
        <TopicBubbles glass={glass} form={foot} picked={pick} onPick={roll} />
        <form ref={foot} className="grid press-form" onSubmit={(e) => { e.preventDefault(); submit() }}>
          <h1 className="say">
            Teach{' '}
            <Blank label="Topic" value={title} onChange={retitle} placeholder="any topic" invalid={fields.title} onEnter={submit} max={150} autoFocus={fresh} />{' '}
            to{' '}
            <Blank label="Who it is for (optional)" value={audience} onChange={setAudience} placeholder="anyone" onEnter={submit} max={200} />{' '}
            so they can{' '}
            <Blank label="What students will be able to do" value={objective} onChange={setObjective} placeholder="explain, compare or build something" invalid={fields.objective} onEnter={submit} />
            .
          </h1>
          <SetupRow status={status} setup={setup} onChange={setSetup} drop={press} />
          <div className="press-go">
            <button className="btn huge" type="submit" disabled={sending || noKey}>
              {sending ? 'Starting…' : first ? 'Plan this lesson' : 'Write this lesson'}
            </button>
            {problem ? (
              <p className="error" id="say-error" role="alert">{problem}</p>
            ) : noKey ? (
              <p className="error" role="alert">
                Add an API key for {status.llm.provider} to the <code>.env</code> file, then restart Lectern.
              </p>
            ) : later ? (
              <p><b>Today’s free AI allowance is used up.</b> You can still start: Lectern will write this lesson by itself, from {clockTime(later)}.</p>
            ) : (
              <p>Type over any underlined words, or press a bubble. It reads its sources first, so a lesson takes a few minutes.</p>
            )}
            <label className="switch plan-first"><input type="checkbox" checked={first} onChange={(e) => setFirst(e.target.checked)} /><span aria-hidden="true" />Show me the plan first</label>
          </div>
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
